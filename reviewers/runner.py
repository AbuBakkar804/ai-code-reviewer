"""Orchestrates which static-analysis reviewers run for a given language.

The :class:`StaticAnalysisRunner` is the single entry point the rest of the
app uses. It chooses the right set of reviewers based on the detected
language, runs each one safely, and returns combined issues plus complexity
metrics and a list of which tools actually ran.
"""

from __future__ import annotations

from models.schemas import ComplexityMetric, Issue
from reviewers.native_reviewers import CppcheckReviewer, ESLintReviewer
from reviewers.python_reviewer import (
    BanditReviewer,
    Flake8Reviewer,
    PylintReviewer,
    RadonReviewer,
)
from utils.logger import get_logger

logger = get_logger(__name__)


class StaticAnalysisRunner:
    """Selects and runs the appropriate static analysers for a language."""

    def __init__(self) -> None:
        # Instantiate reviewers once and reuse them.
        self._pylint = PylintReviewer()
        self._flake8 = Flake8Reviewer()
        self._bandit = BanditReviewer()
        self._radon = RadonReviewer()
        self._eslint = ESLintReviewer()
        self._cppcheck = CppcheckReviewer()

        # Which reviewers apply to which language.
        self._by_language = {
            "Python": [self._pylint, self._flake8, self._bandit, self._radon],
            "JavaScript": [self._eslint],
            "C": [self._cppcheck],
            "C++": [self._cppcheck],
        }

    def run(self, code: str, language: str) -> tuple[list[Issue], list[ComplexityMetric], list[str]]:
        """Run all applicable reviewers for ``language``.

        Returns:
            A tuple of (issues, complexity_metrics, tools_used).
        """
        reviewers = self._by_language.get(language, [])
        all_issues: list[Issue] = []
        tools_used: list[str] = []

        for reviewer in reviewers:
            if not reviewer.is_available():
                continue
            found = reviewer.safe_analyze(code)
            tools_used.append(reviewer.name)
            all_issues.extend(found)
            logger.info("%s produced %d issue(s).", reviewer.name, len(found))

        # Complexity metrics are Python-only (radon).
        complexity: list[ComplexityMetric] = []
        if language == "Python" and self._radon.is_available():
            complexity = self._radon.metrics(code)

        return all_issues, complexity, tools_used
