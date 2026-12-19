"""Marks CSV upload router (POST /upload/marks)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.services.auth import require_staff
from app.services.csv_upload import (
    CourseOwnershipError,
    CSVValidationError,
    process_marks_csv,
)

router = APIRouter(prefix="/upload", tags=["upload"])


@router.post("/marks")
async def upload_marks(
    file: UploadFile = File(...),
    mapping: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Upload a CSV of student marks with optional JSON column mapping."""
    parsed_mapping: dict[str, str] | None = None
    if mapping is not None and mapping.strip() != "":
        try:
            loaded = json.loads(mapping)
            if not isinstance(loaded, dict):
                raise ValueError("Mapping must be a JSON object.")
            parsed_mapping = {str(k): str(v) for k, v in loaded.items()}
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Invalid column mapping JSON.",
                    "errors": [str(exc)],
                },
            ) from exc

    file_bytes = await file.read()
    try:
        return process_marks_csv(
            db,
            file_bytes=file_bytes,
            filename=file.filename or "upload.csv",
            current_user=current_user,
            mapping=parsed_mapping,
        )
    except CSVValidationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "CSV validation failed.",
                "errors": exc.errors,
            },
        ) from exc
    except CourseOwnershipError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
