"""Unit tests for the AI Code Reviewer core logic.

These tests cover the parts that do NOT need a live LLM API key:
language detection, static analysis, the database layer, and exporters.
Run them with:

    pytest -v
"""

from __future__ import annotations

import os
import tempfile

from database.db import ReviewDatabase
from models.schemas import (
    Category,
    Issue,
    ReviewResult,
    Scores,
    Severity,
)
from reviewers.runner import StaticAnalysisRunner
from services.exporter import to_markdown, to_pdf
from utils.language_detector import detect_language, pygments_alias


# ---- Language detection --------------------------------------------


def test_detect_by_extension() -> None:
    assert detect_language("print('hi')", "main.py") == "Python"
    assert detect_language("int main(){}", "main.cpp") == "C++"
    assert detect_language("body{}", "style.css") == "CSS"


def test_detect_by_content() -> None:
    # No filename -> must rely on content guessing.
    assert detect_language("def foo():\n    return 1") == "Python"


def test_pygments_alias() -> None:
    assert pygments_alias("C++") == "cpp"
    assert pygments_alias("Unknown") == "text"


# ---- Static analysis ------------------------------------------------


def test_static_runner_python() -> None:
    runner = StaticAnalysisRunner()
    code = "import os\ndef f(a,b):\n    return eval(a)+b\n"
    issues, _complexity, tools = runner.run(code, "Python")
    # If at least one Python tool is installed we expect findings.
    if tools:
        assert len(issues) >= 1
        assert all(isinstance(i, Issue) for i in issues)


def test_static_runner_unknown_language_is_empty() -> None:
    runner = StaticAnalysisRunner()
    issues, complexity, tools = runner.run("SELECT 1;", "SQL")
    assert issues == [] and complexity == [] and tools == []


# ---- Database -------------------------------------------------------


def _sample_result() -> ReviewResult:
    return ReviewResult(
        language="Python",
        summary="Test summary.",
        scores=Scores(overall=80, readability=85, maintainability=82, security=75, performance=78),
        positives=["Readable"],
        issues=[
            Issue(
                title="Unused import",
                severity=Severity.STYLE,
                category=Category.BEST_PRACTICE,
                line="1",
                why="Imported but unused.",
                how_to_fix="Remove it.",
                source="flake8",
            )
        ],
        fixed_code="x = 1\n",
    )


def test_database_save_and_get() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = ReviewDatabase(os.path.join(tmp, "t.db"))
        rid = db.save(_sample_result(), filename="demo.py")
        fetched = db.get(rid)
        assert fetched is not None
        assert fetched.language == "Python"
        assert fetched.scores.overall == 80


def test_dashboard_stats() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = ReviewDatabase(os.path.join(tmp, "t.db"))
        db.save(_sample_result(), filename="a.py")
        db.save(_sample_result(), filename="b.py")
        stats = db.dashboard_stats()
        assert stats.total_reviews == 2
        assert stats.average_score == 80.0
        assert stats.most_reviewed_language == "Python"


# ---- Exporters ------------------------------------------------------


def test_markdown_export() -> None:
    md = to_markdown(_sample_result(), "demo")
    assert "# AI Code Review" in md
    assert "Unused import" in md


def test_pdf_export() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "out.pdf")
        to_pdf(_sample_result(), path, "demo")
        assert os.path.exists(path) and os.path.getsize(path) > 0
