"""Supabase REST integration for syncing lesson analysis events."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings

_last_sync_status: str = "Not configured"


def get_supabase_status() -> dict[str, Any]:
    """Return Supabase connection configuration and latest sync result (never exposing key)."""
    configured = bool(settings.SUPABASE_URL and settings.SUPABASE_KEY)
    return {
        "configured": configured,
        "url": settings.SUPABASE_URL,
        "has_key": bool(settings.SUPABASE_KEY),
        "last_sync_status": _last_sync_status if configured else "Not configured",
    }


def push_event_to_supabase(event_payload: dict[str, Any]) -> bool:
    """Insert a lesson_analysis_events row into Supabase via PostgREST.

    Returns True if synced, False otherwise (never raises into request handlers).
    """
    global _last_sync_status

    if not settings.SUPABASE_URL or not settings.SUPABASE_KEY:
        _last_sync_status = "Not configured"
        return False

    endpoint = f"{settings.SUPABASE_URL.rstrip('/')}/rest/v1/lesson_analysis_events"
    headers = {
        "apikey": settings.SUPABASE_KEY,
        "Authorization": f"Bearer {settings.SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(endpoint, headers=headers, json=event_payload)
        if resp.status_code in (200, 201, 204):
            _last_sync_status = "Synced (201)"
            return True
        _last_sync_status = f"HTTP {resp.status_code}: {resp.text[:140]}"
        return False
    except Exception as exc:
        _last_sync_status = f"Error: {exc}"
        return False
