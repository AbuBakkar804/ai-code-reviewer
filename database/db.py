"""SQLite persistence for review history.

Stores each completed review so the dashboard can show statistics and the
user can revisit past reviews. We use Python's built-in ``sqlite3`` (no
external database server needed) which keeps the project lightweight.

The full review is stored as JSON in one column; the most-queried fields
(language, score) are also stored as proper columns for fast aggregation.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone

from config import settings
from models.schemas import DashboardStats, HistoryItem, ReviewResult
from utils.logger import get_logger

logger = get_logger(__name__)


class ReviewDatabase:
    """Lightweight data-access object for review history."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or settings.database_path
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        """Open a connection with row access by column name."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        """Create the reviews table if it does not exist yet."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at    TEXT    NOT NULL,
                    filename      TEXT    NOT NULL DEFAULT '',
                    language      TEXT    NOT NULL,
                    overall_score INTEGER NOT NULL,
                    issue_count   INTEGER NOT NULL,
                    payload       TEXT    NOT NULL
                )
                """
            )
        logger.info("Database ready at %s", self.db_path)

    def save(self, result: ReviewResult, filename: str = "") -> int:
        """Persist a review and return its new row id."""
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO reviews
                    (created_at, filename, language, overall_score, issue_count, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    filename,
                    result.language,
                    result.scores.overall,
                    len(result.issues),
                    result.model_dump_json(),
                ),
            )
            return int(cursor.lastrowid)

    def get(self, review_id: int) -> ReviewResult | None:
        """Return a single stored review by id, or None."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload FROM reviews WHERE id = ?", (review_id,)
            ).fetchone()
        if row is None:
            return None
        return ReviewResult.model_validate(json.loads(row["payload"]))

    def list_recent(self, limit: int = 10) -> list[HistoryItem]:
        """Return the most recent reviews as lightweight history items."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, filename, language, overall_score, issue_count
                FROM reviews
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            HistoryItem(
                id=row["id"],
                created_at=datetime.fromisoformat(row["created_at"]),
                filename=row["filename"],
                language=row["language"],
                overall_score=row["overall_score"],
                issue_count=row["issue_count"],
            )
            for row in rows
        ]

    def dashboard_stats(self) -> DashboardStats:
        """Compute aggregated statistics for the dashboard."""
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) AS c FROM reviews").fetchone()["c"]

            if total == 0:
                return DashboardStats()

            avg = conn.execute(
                "SELECT AVG(overall_score) AS a FROM reviews"
            ).fetchone()["a"]

            lang_rows = conn.execute(
                """
                SELECT language, COUNT(*) AS c
                FROM reviews
                GROUP BY language
                ORDER BY c DESC
                """
            ).fetchall()

        breakdown = {row["language"]: row["c"] for row in lang_rows}
        most_common = lang_rows[0]["language"] if lang_rows else "—"

        return DashboardStats(
            total_reviews=total,
            average_score=round(avg or 0.0, 1),
            most_reviewed_language=most_common,
            recent=self.list_recent(5),
            language_breakdown=breakdown,
        )
