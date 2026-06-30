"""Review orchestration: combine the LLM review with static analysis.

This is the heart of the application's logic. Given some code it:

1. Detects the language.
2. Runs the LLM review.
3. Runs the relevant static-analysis tools.
4. Merges the results (de-duplicating where sensible).
5. Blends the static findings into the final scores.

Keeping this in its own service means both the API and any tests can call
one well-defined function: :meth:`ReviewOrchestrator.review`.
"""

from __future__ import annotations

from models.schemas import ReviewResult, Severity
from reviewers.runner import StaticAnalysisRunner
from services.llm_service import LLMService
from utils.language_detector import detect_language
from utils.logger import get_logger

logger = get_logger(__name__)

# How many points to subtract from the overall score per static issue,
# capped so a noisy linter cannot drive the score to zero on its own.
_PENALTY_PER_ISSUE = 2
_MAX_STATIC_PENALTY = 25


class ReviewOrchestrator:
    """Runs and merges AI + static analysis into one ReviewResult."""

    def __init__(self) -> None:
        self._llm = LLMService()
        self._static = StaticAnalysisRunner()

    def review(self, code: str, filename: str = "", language: str = "auto") -> ReviewResult:
        """Produce a complete, merged review for the given code.

        Args:
            code: Source code to review.
            filename: Optional filename (improves language detection).
            language: ``"auto"`` to detect, or an explicit language name.

        Returns:
            A populated :class:`ReviewResult`.
        """
        detected = (
            detect_language(code, filename) if language == "auto" else language
        )
        logger.info("Reviewing %s code (%d chars).", detected, len(code))

        # 1) AI review (the main source of explanations and fixed code).
        result = self._llm.review(code, detected)
        result.language = detected

        # 2) Static analysis (objective, tool-based findings).
        static_issues, complexity, tools_used = self._static.run(code, detected)

        # 3) Merge.
        result.issues.extend(static_issues)
        result.complexity = complexity
        result.static_tools_used = tools_used

        # 4) Adjust scores using the static findings so the number reflects
        #    real, tool-verified problems — not just the model's opinion.
        self._apply_static_penalty(result, len(static_issues))

        logger.info(
            "Review complete: %d total issue(s), tools=%s.",
            len(result.issues),
            tools_used,
        )
        return result

    @staticmethod
    def _apply_static_penalty(result: ReviewResult, static_issue_count: int) -> None:
        """Lower the overall score based on the number of static issues."""
        if static_issue_count == 0:
            return
        penalty = min(static_issue_count * _PENALTY_PER_ISSUE, _MAX_STATIC_PENALTY)
        result.scores.overall = max(0, result.scores.overall - penalty)

        # Security findings additionally reduce the security sub-score.
        security_hits = sum(
            1
            for issue in result.issues
            if issue.source != "ai" and issue.severity == Severity.CRITICAL
        )
        if security_hits:
            result.scores.security = max(
                0, result.scores.security - security_hits * 5
            )
