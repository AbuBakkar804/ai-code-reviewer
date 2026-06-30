"""Static-analysis reviewers for Python code.

Wraps four well-known tools:

* **pylint**  — broad linting, errors, code smells.
* **flake8**  — PEP8 style checks.
* **radon**   — cyclomatic complexity & maintainability.
* **bandit**  — security vulnerability scanning.

Each reviewer parses its tool's JSON output into our common :class:`Issue`
model. If a tool is not installed the reviewer simply returns nothing.
"""

from __future__ import annotations

import json

from models.schemas import Category, ComplexityMetric, Issue, Severity
from reviewers.base_reviewer import BaseReviewer
from utils.logger import get_logger

logger = get_logger(__name__)


class PylintReviewer(BaseReviewer):
    """Runs pylint and converts its messages into issues."""

    name = "pylint"
    executable = "pylint"
    suffix = ".py"

    # pylint message-type letter -> our severity.
    _SEVERITY_MAP = {
        "error": Severity.CRITICAL,
        "fatal": Severity.CRITICAL,
        "warning": Severity.WARNING,
        "refactor": Severity.SUGGESTION,
        "convention": Severity.STYLE,
    }

    def analyze(self, code: str) -> list[Issue]:
        path = self._write_temp(code)
        try:
            stdout, _, _ = self._run(
                ["pylint", path, "--output-format=json", "--score=n"]
            )
            if not stdout.strip():
                return []
            messages = json.loads(stdout)
        finally:
            self._cleanup(path)

        issues: list[Issue] = []
        for msg in messages:
            severity = self._SEVERITY_MAP.get(msg.get("type", "warning"), Severity.WARNING)
            issues.append(
                Issue(
                    title=msg.get("symbol", "pylint issue"),
                    severity=severity,
                    category=Category.CODE_SMELL,
                    line=str(msg.get("line", "")),
                    why=msg.get("message", ""),
                    how_to_fix="Address the pylint message above.",
                    source="pylint",
                )
            )
        return issues


class Flake8Reviewer(BaseReviewer):
    """Runs flake8 for PEP8 style violations."""

    name = "flake8"
    executable = "flake8"
    suffix = ".py"

    def analyze(self, code: str) -> list[Issue]:
        path = self._write_temp(code)
        try:
            # Custom format: line:col:code:message — easy to parse.
            stdout, _, _ = self._run(
                ["flake8", path, "--format=%(row)d:%(col)d:%(code)s:%(text)s"]
            )
        finally:
            self._cleanup(path)

        issues: list[Issue] = []
        for raw in stdout.splitlines():
            parts = raw.split(":", 3)
            if len(parts) < 4:
                continue
            row, _col, code_id, text = parts
            issues.append(
                Issue(
                    title=f"{code_id.strip()} style issue",
                    severity=Severity.STYLE,
                    category=Category.BEST_PRACTICE,
                    line=row.strip(),
                    why=text.strip(),
                    how_to_fix="Adjust formatting to follow PEP8.",
                    source="flake8",
                )
            )
        return issues


class BanditReviewer(BaseReviewer):
    """Runs bandit to detect common security problems."""

    name = "bandit"
    executable = "bandit"
    suffix = ".py"

    _SEVERITY_MAP = {
        "HIGH": Severity.CRITICAL,
        "MEDIUM": Severity.WARNING,
        "LOW": Severity.SUGGESTION,
    }

    def analyze(self, code: str) -> list[Issue]:
        path = self._write_temp(code)
        try:
            stdout, _, _ = self._run(["bandit", "-f", "json", "-q", path])
            if not stdout.strip():
                return []
            data = json.loads(stdout)
        finally:
            self._cleanup(path)

        issues: list[Issue] = []
        for result in data.get("results", []):
            sev = self._SEVERITY_MAP.get(
                result.get("issue_severity", "LOW"), Severity.SUGGESTION
            )
            issues.append(
                Issue(
                    title=result.get("test_name", "security issue"),
                    severity=sev,
                    category=Category.SECURITY,
                    line=str(result.get("line_number", "")),
                    why=result.get("issue_text", ""),
                    how_to_fix="Follow secure-coding guidance for this finding.",
                    source="bandit",
                )
            )
        return issues


class RadonReviewer(BaseReviewer):
    """Runs radon to measure cyclomatic complexity.

    Unlike the others this primarily produces *metrics* rather than issues,
    but it also raises a warning for any block with high complexity.
    """

    name = "radon"
    executable = "radon"
    suffix = ".py"

    def analyze(self, code: str) -> list[Issue]:
        # analyze() returns issues; complexity metrics come from metrics().
        path = self._write_temp(code)
        try:
            stdout, _, _ = self._run(["radon", "cc", path, "-j"])
            if not stdout.strip():
                return []
            data = json.loads(stdout)
        finally:
            self._cleanup(path)

        issues: list[Issue] = []
        for _file, blocks in data.items():
            for block in blocks:
                if block.get("complexity", 0) >= 10:  # 10+ is considered complex
                    issues.append(
                        Issue(
                            title=f"High complexity in '{block.get('name')}'",
                            severity=Severity.WARNING,
                            category=Category.COMPLEXITY,
                            line=str(block.get("lineno", "")),
                            why=(
                                f"Cyclomatic complexity is "
                                f"{block.get('complexity')}, which is hard to test."
                            ),
                            how_to_fix="Break this into smaller functions.",
                            source="radon",
                        )
                    )
        return issues

    def metrics(self, code: str) -> list[ComplexityMetric]:
        """Return per-block complexity metrics for the dashboard/report."""
        if not self.is_available():
            return []
        path = self._write_temp(code)
        try:
            stdout, _, _ = self._run(["radon", "cc", path, "-j"])
            if not stdout.strip():
                return []
            data = json.loads(stdout)
        except Exception:  # noqa: BLE001
            return []
        finally:
            self._cleanup(path)

        metrics: list[ComplexityMetric] = []
        for _file, blocks in data.items():
            for block in blocks:
                metrics.append(
                    ComplexityMetric(
                        name=block.get("name", "block"),
                        complexity=block.get("complexity", 0),
                        rank=block.get("rank", ""),
                    )
                )
        return metrics
