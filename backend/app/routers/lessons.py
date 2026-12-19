"""Lesson analysis router for EDU AI Sense extension (POST /lesson/analyze)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Course
from app.services.lesson_analyzer import (
    analyze_lesson_auto,
    analyze_lesson_content,
    get_lesson_analytics_summary,
    list_analyzed_lessons,
    record_lesson_analysis_event,
)

router = APIRouter(prefix="/lesson", tags=["lesson"])


class LessonAnalyzeRequest(BaseModel):
    course_id: int | None = None
    url: str = Field(default="", max_length=2000)
    title: str = Field(default="", max_length=500)
    text: str = Field(min_length=30, max_length=60000)
    force_refresh: bool = False
    source: str = Field(default="extension", max_length=32)


@router.get("/courses")
def list_extension_courses(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return non-personal course catalog for extension course selection."""
    courses = db.query(Course).order_by(Course.id.asc()).all()
    return {
        "courses": [
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "semester": c.semester,
            }
            for c in courses
        ]
    }


@router.get("/list")
def get_analyzed_lessons(
    course_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return analyzed lessons captured by the extension or web UI."""
    return {"lessons": list_analyzed_lessons(db, course_id=course_id)}


@router.get("/analytics")
def get_lesson_analytics(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return analysis counts and fake/abandoned/useless content tracking metrics."""
    return get_lesson_analytics_summary(db)


@router.post("/analyze")
def analyze_lesson(
    payload: LessonAnalyzeRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Analyze visible lesson text (auto-detecting course if course_id is omitted)."""
    src = payload.source.strip().lower() if payload.source else "extension"
    if src not in {"extension", "web"}:
        src = "extension"

    if payload.course_id is None:
        try:
            result = analyze_lesson_auto(
                db,
                url=payload.url,
                title=payload.title,
                text=payload.text,
                force_refresh=payload.force_refresh,
            )
            record_lesson_analysis_event(db, result, source=src)
            return result
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

    course = db.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    result = analyze_lesson_content(
        db,
        course=course,
        url=payload.url,
        title=payload.title,
        text=payload.text,
        force_refresh=payload.force_refresh,
    )
    record_lesson_analysis_event(db, result, source=src)
    return result
