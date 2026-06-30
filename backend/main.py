"""FastAPI backend for the AI Code Reviewer.

Exposes a small REST API the Streamlit frontend calls:

* ``GET  /health``            — liveness check + whether an API key is set.
* ``POST /review``            — review a code snippet.
* ``GET  /history``           — recent reviews.
* ``GET  /review/{id}``       — fetch one stored review.
* ``GET  /dashboard``         — aggregated statistics.

Run with:
    uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database.db import ReviewDatabase
from models.schemas import (
    DashboardStats,
    HistoryItem,
    ReviewRequest,
    ReviewResult,
)
from services.orchestrator import ReviewOrchestrator
from utils.logger import get_logger

logger = get_logger(__name__)

app = FastAPI(
    title="AI Code Reviewer API",
    description="Reviews source code using an LLM combined with static analysis.",
    version="1.0.0",
)

# Allow the Streamlit frontend (different port) to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Fine for local development.
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared singletons created once at startup.
orchestrator = ReviewOrchestrator()
database = ReviewDatabase()


@app.get("/health")
def health() -> dict[str, object]:
    """Simple health check used by the frontend on startup."""
    return {
        "status": "ok",
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "api_key_set": settings.is_api_key_set,
    }


@app.post("/review", response_model=ReviewResult)
def review_code(request: ReviewRequest) -> ReviewResult:
    """Review a single piece of code and store the result."""
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="Code must not be empty.")

    try:
        result = orchestrator.review(
            code=request.code,
            filename=request.filename,
            language=request.language,
        )
    except RuntimeError as exc:
        # Configuration / LLM errors become clean 400s for the frontend.
        logger.error("Review failed: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    database.save(result, filename=request.filename)
    return result


@app.get("/history", response_model=list[HistoryItem])
def history(limit: int = 10) -> list[HistoryItem]:
    """Return the most recent reviews."""
    return database.list_recent(limit=limit)


@app.get("/review/{review_id}", response_model=ReviewResult)
def get_review(review_id: int) -> ReviewResult:
    """Fetch a single stored review by id."""
    result = database.get(review_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Review not found.")
    return result


@app.get("/dashboard", response_model=DashboardStats)
def dashboard() -> DashboardStats:
    """Return aggregated statistics for the dashboard page."""
    return database.dashboard_stats()
