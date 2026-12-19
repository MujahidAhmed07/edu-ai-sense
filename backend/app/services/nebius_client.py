"""OpenAI-compatible LLM client supporting both Nebius Token Factory and OpenRouter."""

from __future__ import annotations

import json
import re
from typing import Any

from openai import OpenAI

from app.config import BACKEND_DIR, settings

PROMPTS_DIR = BACKEND_DIR / "app" / "prompts"


def load_prompt(filename: str) -> str:
    """Load a prompt template from backend/app/prompts/."""
    path = PROMPTS_DIR / filename
    return path.read_text(encoding="utf-8")


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw LLM text, stripping markdown fences if present."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object from AI response.")
    return parsed


def get_active_provider_name() -> str:
    """Return active AI provider name ('nebius' or 'openrouter')."""
    provider, _key, _url, _model = settings.active_ai_config()
    return provider


def has_active_ai_key() -> bool:
    """Return True if the active AI provider has an API key configured."""
    _provider, api_key, _url, _model = settings.active_ai_config()
    return bool(api_key)


def call_nebius_chat(system_prompt: str, user_prompt: str) -> str:
    """Invoke the active OpenAI-compatible AI provider (Nebius or OpenRouter)."""
    provider, api_key, base_url, model = settings.active_ai_config()
    if not api_key:
        raise RuntimeError(f"{provider.upper()} API key is not configured.")

    default_headers: dict[str, str] = {}
    if provider == "openrouter":
        default_headers = {
            "HTTP-Referer": "https://edu-ai-sense.onrender.com",
            "X-Title": "EduInsight AI",
        }

    client = OpenAI(
        base_url=base_url,
        api_key=api_key,
        default_headers=default_headers or None,
        timeout=30.0,
    )
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
    )
    content = response.choices[0].message.content if response.choices else ""
    if not content:
        raise RuntimeError(f"{provider} returned an empty completion.")
    return content
