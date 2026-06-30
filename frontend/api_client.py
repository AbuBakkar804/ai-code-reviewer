"""Thin HTTP client the Streamlit frontend uses to talk to the backend.

Centralising all ``requests`` calls here keeps ``app.py`` focused on UI and
makes it trivial to change the backend URL or add error handling in one place.
"""

from __future__ import annotations

from typing import Any

import requests

from config import settings

# A generous timeout: a full AI review can take a while.
_TIMEOUT = 120


def _url(path: str) -> str:
    return f"{settings.backend_url.rstrip('/')}{path}"


def check_health() -> dict[str, Any] | None:
    """Return the backend health dict, or None if it is unreachable."""
    try:
        resp = requests.get(_url("/health"), timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return None


def request_review(code: str, filename: str = "", language: str = "auto") -> dict[str, Any]:
    """Ask the backend to review code. Raises on HTTP errors.

    Returns the parsed JSON review on success.
    """
    resp = requests.post(
        _url("/review"),
        json={"code": code, "filename": filename, "language": language},
        timeout=_TIMEOUT,
    )
    if resp.status_code != 200:
        # Surface the backend's detail message to the UI.
        detail = resp.json().get("detail", resp.text)
        raise RuntimeError(detail)
    return resp.json()


def get_dashboard() -> dict[str, Any]:
    """Return dashboard statistics (empty defaults on failure)."""
    try:
        resp = requests.get(_url("/dashboard"), timeout=15)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return {
            "total_reviews": 0,
            "average_score": 0.0,
            "most_reviewed_language": "—",
            "recent": [],
            "language_breakdown": {},
        }


def get_history(limit: int = 10) -> list[dict[str, Any]]:
    """Return recent review history (empty list on failure)."""
    try:
        resp = requests.get(_url("/history"), params={"limit": limit}, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException:
        return []
