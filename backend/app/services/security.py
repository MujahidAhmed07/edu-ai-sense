"""Security utilities: password hashing, student ID anonymisation, URL hashing."""

from __future__ import annotations

import hashlib
import hmac

import bcrypt

from app.config import settings


def hash_student_id(raw_student_id: str) -> str:
    """Return a deterministic salted HMAC-SHA256 digest of a student ID.

    The raw student ID is normalised (stripped) and never persisted or forwarded.
    """
    cleaned = str(raw_student_id).strip()
    if not cleaned:
        raise ValueError("Student ID cannot be empty.")
    return hmac.new(
        settings.ID_HASH_SALT.encode("utf-8"),
        cleaned.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def hash_url(url: str) -> str:
    """Return a deterministic SHA-256 hex digest for caching lesson URLs."""
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
