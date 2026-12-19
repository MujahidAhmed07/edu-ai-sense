"""Evidence-backed AI (Nebius) and rule-based curriculum recommendation generator."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Course, Recommendation, Topic
from app.services.analytics import compute_course_risk, compute_weak_topics
from app.services.nebius_client import (
    call_nebius_chat,
    extract_json_object,
    get_active_provider_name,
    has_active_ai_key,
    load_prompt,
)
from app.services.research import search_reference_sources

VALID_REC_TYPES = {"fix", "add", "update", "retire"}


def serialize_recommendation(
    rec: Recommendation,
    topics_by_id: dict[int, Topic],
) -> dict[str, Any]:
    """Convert Recommendation ORM object to API dict."""
    topic = topics_by_id.get(rec.topic_id) if rec.topic_id else None
    return {
        "id": rec.id,
        "course_id": rec.course_id,
        "topic_id": rec.topic_id,
        "topic_name": topic.name if topic else None,
        "type": rec.type,
        "text": rec.text,
        "evidence": rec.evidence,
        "source_url": rec.source_url,
        "status": rec.status,
        "feedback": rec.feedback,
    }


def _match_source_url(query_terms: list[str], sources: list[dict[str, str]]) -> str | None:
    """Find the best verified reference URL matching any query term."""
    lower_terms = [t.lower() for t in query_terms if t]
    for src in sources:
        haystack = f"{src.get('query', '')} {src.get('title', '')}".lower()
        if any(term in haystack for term in lower_terms):
            return src["url"]
    return None


def _rule_based_recommendations(
    risk: dict[str, Any],
    weak: dict[str, Any],
    sources: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """Deterministic fallback recommendations strictly grounded in observed stats and verified sources."""
    items: list[dict[str, Any]] = []
    weak_topics = weak.get("weak_topics", [])
    content_quality = risk.get("content_quality") or {}
    missing_topics = content_quality.get("missing_topics", [])

    # 1. Fix recommendations for weak topics
    for wt in weak_topics[:3]:
        src_url = _match_source_url([wt["name"]], sources)
        items.append(
            {
                "type": "fix",
                "topic_name": wt["name"],
                "text": (
                    f"Redesign worked examples and formative practice exercises for '{wt['name']}', "
                    f"focusing on common assessment pitfalls."
                ),
                "evidence": (
                    f"Topic failure rate is {wt['failure_rate']}% with an average mark of "
                    f"{wt['average_mark']}% across {wt['record_count']} records."
                ),
                "source_url": src_url,
            }
        )

    # 2. Add recommendations for outdated / missing modern syllabus topics
    for gap in missing_topics[:2]:
        src_url = _match_source_url([gap["topic"], "NoSQL"], sources)
        items.append(
            {
                "type": "add",
                "topic_name": None,
                "text": f"Introduce a dedicated module on '{gap['topic']}' to modernize the syllabus.",
                "evidence": (
                    f"Syllabus gap detected for {risk['code']}: {gap['reason']}"
                    + (f" Reference: {src_url}" if src_url else "")
                ),
                "source_url": src_url,
            }
        )

    # 3. Update recommendation if semester trend is declining or overall failure rate is elevated
    if risk["trend_direction"] == "declining" or risk["failure_rate"] >= 20.0:
        first_topic = weak_topics[0]["name"] if weak_topics else None
        items.append(
            {
                "type": "update",
                "topic_name": first_topic,
                "text": (
                    f"Update lecture slides and lab guides in {risk['code']} with scaffolded "
                    f"step-by-step walkthroughs before summative quizzes."
                ),
                "evidence": (
                    f"Course trend is {risk['trend_direction']} (slope {risk['trend_slope']} pts/semester) "
                    f"with {risk['failure_rate']}% overall failure rate and {risk['average_mark']}% average mark."
                ),
                "source_url": None,
            }
        )

    # 4. Subject-level fallback if course has marks but no weak topics or syllabus gaps
    if len(items) < 3 and weak.get("topics"):
        lowest_topic = weak["topics"][0]
        items.append(
            {
                "type": "update",
                "topic_name": lowest_topic["name"],
                "text": f"Refresh formative check-in questions for '{lowest_topic['name']}' to reinforce mastery.",
                "evidence": (
                    f"Lowest-performing topic in {risk['code']} with {lowest_topic['average_mark']}% "
                    f"average mark and {lowest_topic['failure_rate']}% failure rate."
                ),
                "source_url": _match_source_url([lowest_topic["name"]], sources),
            }
        )

    if not items and risk["record_count"] > 0:
        items.append(
            {
                "type": "update",
                "topic_name": None,
                "text": f"Review assessment alignment and provide targeted revision notes for {risk['code']}.",
                "evidence": (
                    f"Observed {risk['record_count']} records with {risk['average_mark']}% average mark "
                    f"and {risk['failure_rate']}% failure rate."
                ),
                "source_url": None,
            }
        )

    # Filter strictly: drop any item without concrete evidence
    return [item for item in items if str(item.get("evidence", "")).strip()]


def _validate_ai_items(
    raw_items: list[Any],
    topic_lookup_lower: dict[str, Topic],
    verified_urls: set[str],
) -> list[dict[str, Any]]:
    """Enforce evidence rule, valid types, existing topic matching, and verified URLs."""
    validated: list[dict[str, Any]] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        rec_type = str(raw.get("type", "")).strip().lower()
        if rec_type not in VALID_REC_TYPES:
            continue

        text = str(raw.get("text", "")).strip()
        evidence = str(raw.get("evidence", "")).strip()
        # Drop any recommendation without text or evidence (Section 7.5 & Section 9)
        if not text or not evidence:
            continue

        raw_topic = raw.get("topic_name")
        matched_topic_name: str | None = None
        if raw_topic is not None and str(raw_topic).strip():
            matched = topic_lookup_lower.get(str(raw_topic).strip().lower())
            if matched is not None:
                matched_topic_name = matched.name

        raw_url = raw.get("source_url")
        cleaned_url: str | None = None
        if isinstance(raw_url, str) and raw_url.strip() in verified_urls:
            cleaned_url = raw_url.strip()

        validated.append(
            {
                "type": rec_type,
                "topic_name": matched_topic_name,
                "text": text,
                "evidence": evidence,
                "source_url": cleaned_url,
            }
        )
    return validated


def generate_course_recommendations(db: Session, course: Course) -> dict[str, Any]:
    """Generate and persist evidence-backed recommendations using Nebius AI or fallback."""
    risk = compute_course_risk(db, course)
    weak = compute_weak_topics(db, course)
    topics = db.query(Topic).filter(Topic.course_id == course.id).order_by(Topic.order).all()
    topics_by_id = {t.id: t for t in topics}
    topic_lookup_lower = {t.name.lower(): t for t in topics}

    # Build research queries from weak topics and detected syllabus gaps
    research_queries: list[str] = [t["name"] for t in weak.get("weak_topics", [])[:3]]
    missing_topics = (risk.get("content_quality") or {}).get("missing_topics", [])
    research_queries.extend(m["topic"] for m in missing_topics[:2])
    if not research_queries and topics:
        research_queries.append(f"{course.name} {topics[0].name}")

    research_sources = search_reference_sources(research_queries, limit_per_query=1)
    verified_urls = {s["url"] for s in research_sources}

    # Include prior rejected feedback so AI avoids repeating rejected suggestions
    rejected = (
        db.query(Recommendation)
        .filter(Recommendation.course_id == course.id, Recommendation.status == "rejected")
        .all()
    )

    mode = "rule_based_fallback"
    ai_error: str | None = None
    candidates: list[dict[str, Any]] = []

    if has_active_ai_key() and risk["record_count"] > 0:
        try:
            system_prompt = load_prompt("recommendations_system.txt")
            user_template = load_prompt("recommendations_user.txt")

            cq = risk.get("content_quality") or {}
            topics_block = (
                "\n".join(f"- {t.order}. {t.name}" for t in topics)
                if topics
                else "- None recorded"
            )
            weak_topics_block = (
                "\n".join(
                    f"- {wt['name']}: failure_rate={wt['failure_rate']}%, average_mark={wt['average_mark']}%, records={wt['record_count']}"
                    for wt in weak.get("weak_topics", [])
                )
                if weak.get("weak_topics")
                else "- None flagged"
            )
            missing_block = (
                "\n".join(f"- {m['topic']}: {m['reason']}" for m in missing_topics)
                if missing_topics
                else "- None detected"
            )
            research_block = (
                "\n".join(f"- {s['title']} ({s['url']}): {s['snippet']}" for s in research_sources)
                if research_sources
                else "- None available"
            )
            rejected_block = (
                "\n".join(
                    f"- [{r.type}] {r.text} (Staff feedback: {r.feedback or 'rejected'})"
                    for r in rejected
                )
                if rejected
                else "- None"
            )

            user_prompt = user_template.format(
                course_code=course.code,
                course_name=course.name,
                semester=course.semester,
                student_count=risk["student_count"],
                record_count=risk["record_count"],
                average_mark=risk["average_mark"],
                failure_rate=risk["failure_rate"],
                trend_direction=risk["trend_direction"],
                trend_slope=risk["trend_slope"],
                content_quality_label=cq.get("label", "Unknown"),
                content_quality_score=cq.get("quality_score", 0),
                content_quality_summary=cq.get("summary", ""),
                topics_block=topics_block,
                weak_topics_block=weak_topics_block,
                missing_topics_block=missing_block,
                research_block=research_block,
                rejected_feedback_block=rejected_block,
            )

            raw_output = call_nebius_chat(system_prompt, user_prompt)
            parsed = extract_json_object(raw_output)
            candidates = _validate_ai_items(
                parsed.get("recommendations", []),
                topic_lookup_lower,
                verified_urls,
            )
            if candidates:
                mode = get_active_provider_name()
        except Exception as exc:
            ai_error = str(exc)
            candidates = []

    if not candidates:
        candidates = _rule_based_recommendations(risk, weak, research_sources)

    # Clear unreviewed suggestions while preserving approved and rejected staff records
    db.query(Recommendation).filter(
        Recommendation.course_id == course.id,
        Recommendation.status == "suggested",
    ).delete()

    for item in candidates:
        topic_obj = (
            topic_lookup_lower.get(item["topic_name"].lower())
            if item.get("topic_name")
            else None
        )
        db.add(
            Recommendation(
                course_id=course.id,
                topic_id=topic_obj.id if topic_obj else None,
                type=item["type"],
                text=item["text"],
                evidence=item["evidence"],
                source_url=item.get("source_url"),
                status="suggested",
                feedback=None,
            )
        )

    db.commit()

    all_recs = (
        db.query(Recommendation)
        .filter(Recommendation.course_id == course.id)
        .order_by(Recommendation.id.asc())
        .all()
    )
    return {
        "course_id": course.id,
        "mode": mode,
        "fallback_reason": ai_error,
        "research_sources_used": len(research_sources),
        "recommendations": [serialize_recommendation(r, topics_by_id) for r in all_recs],
    }
