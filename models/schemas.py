"""Pydantic data models (schemas) for the AI Code Reviewer.

These classes define the *shape* of the data that flows through the whole
application: what the API accepts, what the LLM must return, and what gets
stored in the database. Centralising them here means the frontend, backend
and services all agree on one contract.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Severity(str, Enum):
    """How serious an individual issue is."""

    CRITICAL = "critical"
    WARNING = "warning"
    SUGGESTION = "suggestion"
    STYLE = "style"


class Category(str, Enum):
    """What kind of problem an issue represents."""

    BUG = "bug"
    SECURITY = "security"
    PERFORMANCE = "performance"
    CODE_SMELL = "code_smell"
    LOGIC = "logic"
    NAMING = "naming"
    DOCUMENTATION = "documentation"
    BEST_PRACTICE = "best_practice"
    COMPLEXITY = "complexity"
    REFACTOR = "refactor"


class Issue(BaseModel):
    """A single problem found in the code, with an explanation and a fix."""

    title: str = Field(..., description="Short, human-readable issue title.")
    severity: Severity = Field(default=Severity.SUGGESTION)
    category: Category = Field(default=Category.BEST_PRACTICE)
    line: str = Field(default="", description="Line number or range, e.g. '12' or '12-15'.")
    why: str = Field(default="", description="WHY this is a problem.")
    how_to_fix: str = Field(default="", description="HOW to fix it.")
    snippet: str = Field(default="", description="Corrected code snippet for this issue.")
    source: str = Field(default="ai", description="Origin: 'ai', 'pylint', 'flake8', etc.")


class Scores(BaseModel):
    """Numeric quality scores, each from 0 (worst) to 100 (best)."""

    overall: int = Field(default=0, ge=0, le=100)
    readability: int = Field(default=0, ge=0, le=100)
    maintainability: int = Field(default=0, ge=0, le=100)
    security: int = Field(default=0, ge=0, le=100)
    performance: int = Field(default=0, ge=0, le=100)


class ComplexityMetric(BaseModel):
    """Complexity information for one function/block (from radon, if Python)."""

    name: str
    complexity: int = Field(default=0, description="Cyclomatic complexity.")
    rank: str = Field(default="", description="radon letter rank A (best) to F (worst).")


class ReviewResult(BaseModel):
    """The complete result of reviewing one piece of code.

    This is the central object: the LLM populates most of it, static
    analysers add to ``issues``, and the database stores it.
    """

    language: str = Field(default="unknown")
    summary: str = Field(default="")
    scores: Scores = Field(default_factory=Scores)
    positives: list[str] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    complexity: list[ComplexityMetric] = Field(default_factory=list)
    fixed_code: str = Field(default="")
    static_tools_used: list[str] = Field(default_factory=list)

    def issue_count_by_severity(self) -> dict[str, int]:
        """Return a count of issues grouped by severity label."""
        counts: dict[str, int] = {}
        for issue in self.issues:
            key = issue.severity.value
            counts[key] = counts.get(key, 0) + 1
        return counts


# ---- API request / response models ----------------------------------


class ReviewRequest(BaseModel):
    """Body of a POST /review request."""

    code: str = Field(..., min_length=1)
    filename: str = Field(default="", description="Original filename, helps detect language.")
    language: str = Field(default="auto", description="'auto' or an explicit language name.")


class HistoryItem(BaseModel):
    """A single saved review as returned by the history endpoint."""

    id: int
    created_at: datetime
    filename: str
    language: str
    overall_score: int
    issue_count: int


class DashboardStats(BaseModel):
    """Aggregated numbers shown on the dashboard."""

    total_reviews: int = 0
    average_score: float = 0.0
    most_reviewed_language: str = "—"
    recent: list[HistoryItem] = Field(default_factory=list)
    language_breakdown: dict[str, int] = Field(default_factory=dict)
