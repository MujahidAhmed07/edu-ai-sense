"""Staff settings router for configuring Nebius AI credentials safely."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.config import BACKEND_DIR, settings
from app.models import User
from app.services.auth import require_staff

router = APIRouter(prefix="/settings", tags=["settings"])

ENV_PATH = BACKEND_DIR / ".env"


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "••••"
    return f"{key[:4]}••••{key[-4:]}"


def _persist_env_updates(updates: dict[str, str]) -> None:
    """Persist updated key=value entries in backend/.env without deleting other vars."""
    existing_lines: list[str] = []
    if ENV_PATH.is_file():
        existing_lines = ENV_PATH.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    new_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            new_lines.append(line)
            continue
        k, _, _v = stripped.partition("=")
        k = k.strip()
        if k in remaining:
            new_lines.append(f"{k}={remaining.pop(k)}")
        else:
            new_lines.append(line)

    for k, v in remaining.items():
        new_lines.append(f"{k}={v}")

    ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


class NebiusSettingsUpdate(BaseModel):
    nebius_api_key: str | None = None
    nebius_base_url: str | None = None
    nebius_model: str | None = None
    clear_api_key: bool = False


@router.get("/nebius")
def get_nebius_settings(_current_user: User = Depends(require_staff)) -> dict[str, Any]:
    """Return Nebius configuration status (API key is never returned in plaintext)."""
    key = settings.NEBIUS_API_KEY
    return {
        "configured": bool(key),
        "api_key_masked": _mask_key(key),
        "base_url": settings.NEBIUS_BASE_URL,
        "model": settings.NEBIUS_MODEL,
        "fallback_active": not bool(key),
    }


@router.put("/nebius")
def update_nebius_settings(
    payload: NebiusSettingsUpdate,
    _current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Save Nebius API key, base URL, and model into runtime config and .env."""
    env_updates: dict[str, str] = {}

    if payload.clear_api_key:
        settings.NEBIUS_API_KEY = ""
        os.environ["NEBIUS_API_KEY"] = ""
        env_updates["NEBIUS_API_KEY"] = ""
    elif payload.nebius_api_key is not None and payload.nebius_api_key.strip() != "":
        cleaned_key = payload.nebius_api_key.strip()
        settings.NEBIUS_API_KEY = cleaned_key
        os.environ["NEBIUS_API_KEY"] = cleaned_key
        env_updates["NEBIUS_API_KEY"] = cleaned_key

    if payload.nebius_base_url is not None and payload.nebius_base_url.strip() != "":
        cleaned_url = payload.nebius_base_url.strip()
        if not (cleaned_url.startswith("https://") or cleaned_url.startswith("http://")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Base URL must start with http:// or https://",
            )
        settings.NEBIUS_BASE_URL = cleaned_url
        os.environ["NEBIUS_BASE_URL"] = cleaned_url
        env_updates["NEBIUS_BASE_URL"] = cleaned_url

    if payload.nebius_model is not None and payload.nebius_model.strip() != "":
        cleaned_model = payload.nebius_model.strip()
        settings.NEBIUS_MODEL = cleaned_model
        os.environ["NEBIUS_MODEL"] = cleaned_model
        env_updates["NEBIUS_MODEL"] = cleaned_model

    if env_updates:
        _persist_env_updates(env_updates)

    return {
        "status": "saved",
        "configured": bool(settings.NEBIUS_API_KEY),
        "api_key_masked": _mask_key(settings.NEBIUS_API_KEY),
        "base_url": settings.NEBIUS_BASE_URL,
        "model": settings.NEBIUS_MODEL,
        "fallback_active": not bool(settings.NEBIUS_API_KEY),
    }
