"""LLM service: talks to any OpenAI-compatible chat completions API.

A single ``openai`` client works with OpenAI, Google Gemini (via its
OpenAI-compatible endpoint) and OpenRouter — only the base URL, model name
and API key change, all of which come from configuration.

The service sends the code plus a strict prompt and parses the JSON the
model returns into a :class:`ReviewResult`.
"""

from __future__ import annotations

import json

from openai import OpenAI

from config import settings
from models.schemas import (
    Category,
    Issue,
    ReviewResult,
    Scores,
    Severity,
)
from utils.logger import get_logger

logger = get_logger(__name__)


# The system prompt defines the reviewer persona and the JSON contract.
SYSTEM_PROMPT = """You are an expert senior software engineer performing a \
thorough code review. You always respond with VALID JSON only — no markdown, \
no code fences, no commentary before or after the JSON object."""


def build_user_prompt(code: str, language: str) -> str:
    """Construct the review instruction sent to the model."""
    return f"""Review the following {language} code in depth.

Return ONLY a JSON object with EXACTLY these keys:

{{
  "summary": "2-4 sentence overall assessment",
  "scores": {{
    "overall": 0-100,
    "readability": 0-100,
    "maintainability": 0-100,
    "security": 0-100,
    "performance": 0-100
  }},
  "positives": ["things the code does well", "..."],
  "issues": [
    {{
      "title": "short title",
      "severity": "critical|warning|suggestion|style",
      "category": "bug|security|performance|code_smell|logic|naming|documentation|best_practice|complexity|refactor",
      "line": "line number or range as a string",
      "why": "WHY this is a problem",
      "how_to_fix": "HOW to fix it",
      "snippet": "small corrected code snippet for this issue"
    }}
  ],
  "fixed_code": "the COMPLETE corrected version of the code with all fixes applied"
}}

Cover bugs, logic mistakes, security, performance, code smells, naming, \
documentation, complexity, best practices and refactoring. Be specific and \
beginner-friendly in your explanations.

Code to review:
```{language}
{code}
```"""


class LLMService:
    """Wraps an OpenAI-compatible client for code review."""

    def __init__(self) -> None:
        self._client: OpenAI | None = None

    @property
    def client(self) -> OpenAI:
        """Lazily create the API client the first time it is needed."""
        if self._client is None:
            self._client = OpenAI(
                api_key=settings.llm_api_key,
                base_url=settings.resolved_base_url,
            )
        return self._client

    def review(self, code: str, language: str) -> ReviewResult:
        """Send code to the LLM and parse the structured review.

        Raises:
            RuntimeError: if the API key is missing or the call fails.
        """
        if not settings.is_api_key_set:
            raise RuntimeError(
                "No LLM API key configured. Set LLM_API_KEY in your .env file."
            )

        logger.info("Requesting LLM review (%s, %s).", settings.llm_model, language)

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(code, language)},
        ]

        try:
            # Ask the provider to return strict JSON. This dramatically
            # improves reliability for Gemini 2.5 / GPT models, which may
            # otherwise wrap the JSON in markdown or extra prose.
            response = self.client.chat.completions.create(
                model=settings.llm_model,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
                messages=messages,
                response_format={"type": "json_object"},
            )
        except Exception as exc:  # noqa: BLE001
            # Some providers/models reject response_format. Retry once
            # without it before giving up.
            logger.warning("JSON mode failed (%s); retrying without it.", exc)
            try:
                response = self.client.chat.completions.create(
                    model=settings.llm_model,
                    temperature=settings.llm_temperature,
                    max_tokens=settings.llm_max_tokens,
                    messages=messages,
                )
            except Exception as exc2:  # noqa: BLE001
                logger.error("LLM request failed: %s", exc2)
                raise RuntimeError(f"LLM request failed: {exc2}") from exc2

        raw = response.choices[0].message.content or ""
        return self._parse(raw, language)

    def _parse(self, raw: str, language: str) -> ReviewResult:
        """Parse the model's JSON text into a ReviewResult.

        Tolerates accidental markdown fences and falls back to a minimal
        result if parsing fails, so the app never crashes on bad output.
        """
        cleaned = raw.strip()
        # Strip ```json ... ``` fences if the model added them anyway.
        if cleaned.startswith("```"):
            cleaned = cleaned.split("```", 2)[1]
            if cleaned.startswith("json"):
                cleaned = cleaned[4:]
            cleaned = cleaned.strip().rstrip("`").strip()

        # As a final safety net, extract the substring from the first '{'
        # to the last '}'. This salvages the JSON even if the model added
        # stray text before or after the object.
        if not cleaned.startswith("{"):
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start : end + 1]

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            logger.error(
                "Could not parse LLM JSON. First 300 chars: %s", raw[:300]
            )
            return ReviewResult(
                language=language,
                summary="The AI response could not be parsed. Please try again.",
            )

        scores_data = data.get("scores", {}) or {}
        scores = Scores(
            overall=int(scores_data.get("overall", 0)),
            readability=int(scores_data.get("readability", 0)),
            maintainability=int(scores_data.get("maintainability", 0)),
            security=int(scores_data.get("security", 0)),
            performance=int(scores_data.get("performance", 0)),
        )

        issues: list[Issue] = []
        for item in data.get("issues", []) or []:
            issues.append(
                Issue(
                    title=str(item.get("title", "Issue")),
                    severity=self._coerce_severity(item.get("severity")),
                    category=self._coerce_category(item.get("category")),
                    line=str(item.get("line", "")),
                    why=str(item.get("why", "")),
                    how_to_fix=str(item.get("how_to_fix", "")),
                    snippet=str(item.get("snippet", "")),
                    source="ai",
                )
            )

        return ReviewResult(
            language=language,
            summary=str(data.get("summary", "")),
            scores=scores,
            positives=[str(p) for p in data.get("positives", []) or []],
            issues=issues,
            fixed_code=str(data.get("fixed_code", "")),
        )

    @staticmethod
    def _coerce_severity(value: object) -> Severity:
        """Convert a raw severity string into a Severity enum safely."""
        try:
            return Severity(str(value).lower())
        except ValueError:
            return Severity.SUGGESTION

    @staticmethod
    def _coerce_category(value: object) -> Category:
        """Convert a raw category string into a Category enum safely."""
        try:
            return Category(str(value).lower())
        except ValueError:
            return Category.BEST_PRACTICE