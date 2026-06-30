"""Static-analysis reviewers for non-Python languages.

* **ESLintReviewer** — JavaScript, via the ``eslint`` CLI (optional).
* **CppcheckReviewer** — C and C++, via ``cppcheck`` (optional).

Both tools are external and may not be installed. The base class handles
that gracefully: if the executable is missing the reviewer is skipped.
"""

from __future__ import annotations

import json

from models.schemas import Category, Issue, Severity
from reviewers.base_reviewer import BaseReviewer
from utils.logger import get_logger

logger = get_logger(__name__)


class ESLintReviewer(BaseReviewer):
    """Runs ESLint on JavaScript code (requires a global eslint install)."""

    name = "eslint"
    executable = "eslint"
    suffix = ".js"

    # ESLint severity: 2 = error, 1 = warning.
    _SEVERITY_MAP = {2: Severity.CRITICAL, 1: Severity.WARNING}

    def analyze(self, code: str) -> list[Issue]:
        path = self._write_temp(code)
        try:
            # --no-eslintrc avoids needing a project config; we enable the
            # built-in recommended rules instead.
            stdout, _, _ = self._run(
                [
                    "eslint",
                    "--no-eslintrc",
                    "--env",
                    "browser,node,es2021",
                    "--parser-options",
                    "ecmaVersion:2021",
                    "-f",
                    "json",
                    path,
                ]
            )
            if not stdout.strip():
                return []
            data = json.loads(stdout)
        finally:
            self._cleanup(path)

        issues: list[Issue] = []
        for file_result in data:
            for msg in file_result.get("messages", []):
                sev = self._SEVERITY_MAP.get(msg.get("severity", 1), Severity.WARNING)
                issues.append(
                    Issue(
                        title=msg.get("ruleId") or "eslint issue",
                        severity=sev,
                        category=Category.BEST_PRACTICE,
                        line=str(msg.get("line", "")),
                        why=msg.get("message", ""),
                        how_to_fix="Follow the ESLint rule guidance.",
                        source="eslint",
                    )
                )
        return issues


class CppcheckReviewer(BaseReviewer):
    """Runs cppcheck on C / C++ code (requires cppcheck installed)."""

    name = "cppcheck"
    executable = "cppcheck"
    suffix = ".cpp"

    _SEVERITY_MAP = {
        "error": Severity.CRITICAL,
        "warning": Severity.WARNING,
        "performance": Severity.SUGGESTION,
        "portability": Severity.SUGGESTION,
        "style": Severity.STYLE,
        "information": Severity.STYLE,
    }

    _CATEGORY_MAP = {
        "error": Category.BUG,
        "warning": Category.BUG,
        "performance": Category.PERFORMANCE,
        "style": Category.BEST_PRACTICE,
    }

    def analyze(self, code: str) -> list[Issue]:
        path = self._write_temp(code)
        try:
            # cppcheck writes its template output to stderr.
            _, stderr, _ = self._run(
                [
                    "cppcheck",
                    "--enable=all",
                    "--inline-suppr",
                    "--template={line}|{severity}|{id}|{message}",
                    path,
                ]
            )
        finally:
            self._cleanup(path)

        issues: list[Issue] = []
        for raw in stderr.splitlines():
            parts = raw.split("|", 3)
            if len(parts) < 4:
                continue
            line, sev_text, rule_id, message = parts
            sev = self._SEVERITY_MAP.get(sev_text.strip(), Severity.SUGGESTION)
            cat = self._CATEGORY_MAP.get(sev_text.strip(), Category.BEST_PRACTICE)
            issues.append(
                Issue(
                    title=rule_id.strip() or "cppcheck issue",
                    severity=sev,
                    category=cat,
                    line=line.strip(),
                    why=message.strip(),
                    how_to_fix="Address the cppcheck finding above.",
                    source="cppcheck",
                )
            )
        return issues
