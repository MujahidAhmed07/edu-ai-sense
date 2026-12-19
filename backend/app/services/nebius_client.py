"""Nebius Token Factory OpenAI-compatible client wrapper and JSON parser."""

from __future__ import annotations

import json
import re
from pathlib import Path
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
        raise ValueError("Expected JSON object from Nebius response.")
    return parsed


def call_nebius_chat(system_prompt: str, user_prompt: str) -> str:
    """Invoke Nebius chat completions API using configured key, base URL, and model."""
    if not settings.NEBIUS_API_KEY:
        raise RuntimeError("NEBIUS_API_KEY is not configured.")

    client = OpenAI(
        base_url=settings.NEBIUS_BASE_URL,
        api_key=settings.NEBIUS_API_KEY,
        timeout=30.0,
    )
    response = client.chat.completions.create(
        model=settings.NEBIUS_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
    )
    content = response.choices[0].message.content if response.choices else ""
    if not content:
        raise RuntimeError("Nebius returned an empty completion.")
    return content
