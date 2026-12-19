"""Courses, risk ranking, and weak-topic endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Course, User
from app.services.analytics import (
    compute_course_risk,
    compute_weak_topics,
    list_ranked_courses,
)
from app.services.audit import record_audit
from app.services.auth import require_staff

router = APIRouter(prefix="/courses", tags=["courses"])


def get_owned_course(db: Session, course_id: int, staff_user: User) -> Course:
    """Fetch a course by ID and enforce staff ownership."""
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if course.staff_id != staff_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this course.",
        )
    return course


@router.get("")
def get_courses(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Return the authenticated staff member's courses ranked by risk."""
    ranked = list_ranked_courses(db, current_user.id)
    record_audit(
        db,
        user_id=current_user.id,
        action="view_courses_risk_ranking",
        resource="courses",
        details={"course_count": len(ranked)},
    )
    db.commit()
    return {"courses": ranked}


@router.get("/{course_id}/risk")
def get_course_risk(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Return detailed risk metrics and semester trend for a course."""
    course = get_owned_course(db, course_id, current_user)
    result = compute_course_risk(db, course)
    record_audit(
        db,
        user_id=current_user.id,
        action="view_course_risk",
        resource=f"course:{course.id}",
        details={"code": course.code, "small_data_mode": result["small_data_mode"]},
    )
    db.commit()
    return result


@router.get("/{course_id}/topics/weak")
def get_course_weak_topics(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Return topic-level failure rates or subject-level summary when topics are absent."""
    course = get_owned_course(db, course_id, current_user)
    result = compute_weak_topics(db, course)
    record_audit(
        db,
        user_id=current_user.id,
        action="view_weak_topics",
        resource=f"course:{course.id}",
        details={"code": course.code, "has_topic_data": result["has_topic_data"]},
    )
    db.commit()
    return result
