"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Populate os.environ from a .env file without overriding existing vars."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_dotenv(BACKEND_DIR / ".env")


class Settings:
    """Central settings object backed by environment variables."""

    APP_NAME: str = "EduInsight AI API"
    APP_VERSION: str = "0.1.0"

    DATABASE_URL: str = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{(BACKEND_DIR / 'eduinsight.db').as_posix()}",
    )

    AI_PROVIDER: str = os.environ.get("AI_PROVIDER", "openrouter").lower()

    NEBIUS_API_KEY: str = os.environ.get("NEBIUS_API_KEY", "")
    NEBIUS_BASE_URL: str = os.environ.get(
        "NEBIUS_BASE_URL",
        "https://api.tokenfactory.eu-south1.nebius.com/v1/",
    )
    NEBIUS_MODEL: str = os.environ.get(
        "NEBIUS_MODEL",
        "zai-org/GLM-5.4",
    )

    OPENROUTER_API_KEY: str = os.environ.get("OPENROUTER_API_KEY", "")
    OPENROUTER_BASE_URL: str = os.environ.get(
        "OPENROUTER_BASE_URL",
        "https://openrouter.ai/api/v1",
    )
    OPENROUTER_MODEL: str = os.environ.get(
        "OPENROUTER_MODEL",
        "openrouter/free",
    )

    def active_ai_config(self) -> tuple[str, str, str, str]:
        """Return (provider, api_key, base_url, model) for the active AI backend."""
        provider = (self.AI_PROVIDER or "nebius").strip().lower()
        if provider == "openrouter" or (
            not self.NEBIUS_API_KEY and self.OPENROUTER_API_KEY
        ):
            return (
                "openrouter",
                self.OPENROUTER_API_KEY,
                self.OPENROUTER_BASE_URL,
                self.OPENROUTER_MODEL,
            )
        return (
            "nebius",
            self.NEBIUS_API_KEY,
            self.NEBIUS_BASE_URL,
            self.NEBIUS_MODEL,
        )

    SECRET_KEY: str = os.environ.get(
        "SECRET_KEY",
        "dev-eduinsight-secret-key-change-in-prod-32b",
    )
    ID_HASH_SALT: str = os.environ.get(
        "ID_HASH_SALT",
        "dev-change-this-id-salt",
    )
    SMALL_DATA_THRESHOLD: int = int(os.environ.get("SMALL_DATA_THRESHOLD", "30"))

    SUPABASE_URL: str = os.environ.get("SUPABASE_URL", "")
    SUPABASE_KEY: str = os.environ.get("SUPABASE_KEY", "")


settings = Settings()
