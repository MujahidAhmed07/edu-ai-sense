"""Recommendations router (GET /courses/{id}/recommendations, POST /courses/{id}/recommendations/generate)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Recommendation, Topic, User
from app.routers.courses import get_owned_course
from app.services.audit import record_audit
from app.services.auth import require_staff
from app.services.recommendations import (
    generate_course_recommendations,
    serialize_recommendation,
)

router = APIRouter(tags=["recommendations"])


@router.get("/courses/{course_id}/recommendations")
def list_course_recommendations(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Return all saved recommendations for an owned course."""
    course = get_owned_course(db, course_id, current_user)
    topics_by_id = {
        t.id: t for t in db.query(Topic).filter(Topic.course_id == course.id).all()
    }
    recs = (
        db.query(Recommendation)
        .filter(Recommendation.course_id == course.id)
        .order_by(Recommendation.id.asc())
        .all()
    )
    return {
        "course_id": course.id,
        "recommendations": [serialize_recommendation(r, topics_by_id) for r in recs],
    }


@router.post("/courses/{course_id}/recommendations/generate")
def generate_recommendations(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
) -> dict[str, Any]:
    """Generate evidence-backed recommendations for a course using Nebius AI or fallback."""
    course = get_owned_course(db, course_id, current_user)
    result = generate_course_recommendations(db, course)
    record_audit(
        db,
        user_id=current_user.id,
        action="generate_recommendations",
        resource=f"course:{course.id}",
        details={"mode": result["mode"], "count": len(result["recommendations"])},
    )
    db.commit()
    return result
