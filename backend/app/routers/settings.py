"""Staff settings router for configuring Nebius and OpenRouter AI credentials safely."""

from __future__ import annotations

import os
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


def _validate_url(url: str) -> str:
    cleaned = url.strip()
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Base URL must start with http:// or https://",
        )
    return cleaned


def _ai_settings_snapshot() -> dict[str, Any]:
    active_provider, active_key, _url, _model = settings.active_ai_config()
    return {
        "ai_provider": settings.AI_PROVIDER,
        "active_provider": active_provider,
        "active_configured": bool(active_key),
        "fallback_active": not bool(active_key),
        "nebius": {
            "configured": bool(settings.NEBIUS_API_KEY),
            "api_key_masked": _mask_key(settings.NEBIUS_API_KEY),
            "base_url": settings.NEBIUS_BASE_URL,
            "model": settings.NEBIUS_MODEL,
        },
        "openrouter": {
            "configured": bool(settings.OPENROUTER_API_KEY),
            "api_key_masked": _mask_key(settings.OPENROUTER_API_KEY),
            "base_url": settings.OPENROUTER_BASE_URL,
            "model": settings.OPENROUTER_MODEL,
        },
        "supabase": {
            "configured": bool(settings.SUPABASE_URL and settings.SUPABASE_KEY),
            "url": settings.SUPABASE_URL,
            "key_masked": _mask_key(settings.SUPABASE_KEY),
        },
    }


class SupabaseSettingsUpdate(BaseModel):
    supabase_url: str | None = None
    supabase_key: str | None = None
    clear_supabase_key: bool = False


@router.get("/supabase")
def get_supabase_settings(_current_user: User = Depends(require_staff)) -> dict[str, Any]:
    """Return Supabase connection status (key masked)."""
    from app.services.supabase_sync import get_supabase_status

    status_info = get_supabase_status()
    status_info["key_masked"] = _mask_key(settings.SUPABASE_KEY)
    return status_info


@router.put("/supabase")
def update_supabase_settings(
    payload: SupabaseSettingsUpdate,
    _current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Configure Supabase URL and API key safely in runtime config and .env."""
    from app.services.supabase_sync import get_supabase_status

    env_updates: dict[str, str] = {}
    if payload.supabase_url is not None and payload.supabase_url.strip() != "":
        cleaned_url = _validate_url(payload.supabase_url).rstrip("/")
        settings.SUPABASE_URL = cleaned_url
        os.environ["SUPABASE_URL"] = cleaned_url
        env_updates["SUPABASE_URL"] = cleaned_url

    if payload.clear_supabase_key:
        settings.SUPABASE_KEY = ""
        os.environ["SUPABASE_KEY"] = ""
        env_updates["SUPABASE_KEY"] = ""
    elif payload.supabase_key is not None and payload.supabase_key.strip() != "":
        cleaned_key = payload.supabase_key.strip()
        settings.SUPABASE_KEY = cleaned_key
        os.environ["SUPABASE_KEY"] = cleaned_key
        env_updates["SUPABASE_KEY"] = cleaned_key

    if env_updates:
        _persist_env_updates(env_updates)

    status_info = get_supabase_status()
    status_info["key_masked"] = _mask_key(settings.SUPABASE_KEY)
    return {"status": "saved", **status_info}


class NebiusSettingsUpdate(BaseModel):
    nebius_api_key: str | None = None
    nebius_base_url: str | None = None
    nebius_model: str | None = None
    clear_api_key: bool = False


class AISettingsUpdate(BaseModel):
    ai_provider: str | None = None
    nebius_api_key: str | None = None
    nebius_base_url: str | None = None
    nebius_model: str | None = None
    clear_nebius_key: bool = False
    openrouter_api_key: str | None = None
    openrouter_base_url: str | None = None
    openrouter_model: str | None = None
    clear_openrouter_key: bool = False


@router.get("/ai")
def get_ai_settings(_current_user: User = Depends(require_staff)) -> dict[str, Any]:
    """Return active AI provider, Nebius, and OpenRouter configuration (keys masked)."""
    return _ai_settings_snapshot()


@router.put("/ai")
def update_ai_settings(
    payload: AISettingsUpdate,
    _current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Switch active AI provider (nebius/openrouter) and save API keys/models."""
    env_updates: dict[str, str] = {}

    if payload.ai_provider is not None:
        provider = payload.ai_provider.strip().lower()
        if provider not in {"nebius", "openrouter"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ai_provider must be 'nebius' or 'openrouter'.",
            )
        settings.AI_PROVIDER = provider
        os.environ["AI_PROVIDER"] = provider
        env_updates["AI_PROVIDER"] = provider

    if payload.clear_nebius_key:
        settings.NEBIUS_API_KEY = ""
        os.environ["NEBIUS_API_KEY"] = ""
        env_updates["NEBIUS_API_KEY"] = ""
    elif payload.nebius_api_key is not None and payload.nebius_api_key.strip() != "":
        cleaned = payload.nebius_api_key.strip()
        settings.NEBIUS_API_KEY = cleaned
        os.environ["NEBIUS_API_KEY"] = cleaned
        env_updates["NEBIUS_API_KEY"] = cleaned

    if payload.nebius_base_url is not None and payload.nebius_base_url.strip() != "":
        cleaned_url = _validate_url(payload.nebius_base_url)
        settings.NEBIUS_BASE_URL = cleaned_url
        os.environ["NEBIUS_BASE_URL"] = cleaned_url
        env_updates["NEBIUS_BASE_URL"] = cleaned_url

    if payload.nebius_model is not None and payload.nebius_model.strip() != "":
        cleaned_model = payload.nebius_model.strip()
        settings.NEBIUS_MODEL = cleaned_model
        os.environ["NEBIUS_MODEL"] = cleaned_model
        env_updates["NEBIUS_MODEL"] = cleaned_model

    if payload.clear_openrouter_key:
        settings.OPENROUTER_API_KEY = ""
        os.environ["OPENROUTER_API_KEY"] = ""
        env_updates["OPENROUTER_API_KEY"] = ""
    elif payload.openrouter_api_key is not None and payload.openrouter_api_key.strip() != "":
        cleaned = payload.openrouter_api_key.strip()
        settings.OPENROUTER_API_KEY = cleaned
        os.environ["OPENROUTER_API_KEY"] = cleaned
        env_updates["OPENROUTER_API_KEY"] = cleaned

    if payload.openrouter_base_url is not None and payload.openrouter_base_url.strip() != "":
        cleaned_url = _validate_url(payload.openrouter_base_url)
        settings.OPENROUTER_BASE_URL = cleaned_url
        os.environ["OPENROUTER_BASE_URL"] = cleaned_url
        env_updates["OPENROUTER_BASE_URL"] = cleaned_url

    if payload.openrouter_model is not None and payload.openrouter_model.strip() != "":
        cleaned_model = payload.openrouter_model.strip()
        settings.OPENROUTER_MODEL = cleaned_model
        os.environ["OPENROUTER_MODEL"] = cleaned_model
        env_updates["OPENROUTER_MODEL"] = cleaned_model

    if env_updates:
        _persist_env_updates(env_updates)

    return {"status": "saved", **_ai_settings_snapshot()}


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
        cleaned_url = _validate_url(payload.nebius_base_url)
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
