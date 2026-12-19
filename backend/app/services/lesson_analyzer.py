"""Lesson page analysis, topic matching, live research, and URL-hash caching."""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Course, Lesson, Topic
from app.services.analytics import compute_weak_topics
from app.services.nebius_client import (
    call_nebius_chat,
    extract_json_object,
    get_active_provider_name,
    has_active_ai_key,
    load_prompt,
)
from app.services.research import search_reference_sources
from app.services.security import hash_url

CONFIDENCE_THRESHOLD = 0.6

_STOP_WORDS = set(
    "a an the and or of to in on for with is are was were be been as by at it its this that "
    "from into than then these those you your we our their can will not no but if so such "
    "also may more most other some any all each which who what when how about over under "
    "use used using one two have has had do does did".split()
)


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _tokenize(text: str) -> list[str]:
    return [
        _stem(w)
        for w in re.findall(r"[a-z0-9]+", text.lower())
        if w not in _STOP_WORDS and len(w) > 1
    ]


def _keyword_match_topic(title: str, text: str, topic_names: list[str]) -> tuple[str, float]:
    """Match visible lesson title/text against existing course topics."""
    if not topic_names:
        return "none", 0.0

    doc = Counter(_tokenize(text))
    for tok in _tokenize(title):
        doc[tok] += 3

    best_score = 0.0
    best_topic = "none"
    for name in topic_names:
        toks = list(dict.fromkeys(_tokenize(name)))
        if not toks:
            continue
        coverage = sum(1 for t in toks if doc[t] > 0) / len(toks)
        freq = sum(min(1.0, doc[t] / 4.0) for t in toks) / len(toks)
        score = round(0.6 * coverage + 0.4 * freq, 2)
        if score > best_score:
            best_score = score
            best_topic = name

    if best_score < CONFIDENCE_THRESHOLD:
        return "none", best_score
    return best_topic, best_score


def _extractive_summary(text: str, max_points: int = 4) -> list[str]:
    """Extract concise key sentences from visible text as fallback summary."""
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", text)
        if 35 <= len(s.strip()) <= 360
    ]
    if not sentences:
        cleaned = " ".join(text.split())
        return [cleaned[:240]] if cleaned else []

    freq = Counter(_tokenize(text))

    def _score(sentence: str) -> float:
        toks = _tokenize(sentence)
        return sum(freq[t] for t in toks) / ((len(toks) ** 0.5) or 1.0)

    top = set(sorted(sentences, key=_score, reverse=True)[:max_points])
    return [s for s in sentences if s in top][:max_points]


def _build_research_queries(
    title: str,
    text: str,
    matched_hint: str,
    course_name: str,
) -> list[str]:
    """Choose clean search queries from visible content and course context."""
    queries: list[str] = []
    cleaned_title = re.sub(r"\s+", " ", title).strip()
    if cleaned_title and len(cleaned_title) >= 4:
        queries.append(cleaned_title[:80])
    if matched_hint and matched_hint != "none" and matched_hint not in queries:
        queries.append(matched_hint)

    # Extract top domain keywords from visible text if title is generic
    if len(queries) < 2:
        top_terms = [k for k, _ in Counter(_tokenize(text)).most_common(4)]
        if top_terms:
            queries.append(f"{course_name} {' '.join(top_terms[:3])}")
    return queries[:3]


def _build_weak_topic_note(
    db: Session,
    course: Course,
    confirmed_topic_name: str | None,
) -> str | None:
    """Return a weak-topic alert note if the matched topic or course has weak areas."""
    weak_data = compute_weak_topics(db, course)
    weak_list = weak_data.get("weak_topics", [])
    if not weak_list:
        return None

    if confirmed_topic_name:
        for wt in weak_list:
            if wt["name"].lower() == confirmed_topic_name.lower():
                return (
                    f"Weak-topic alert: '{wt['name']}' has a {wt['failure_rate']}% failure rate "
                    f"(avg {wt['average_mark']}%) in {course.code}."
                )

    top_weak = weak_list[0]
    return (
        f"Course weak-topic note: {course.code} has {len(weak_list)} weak topic(s); "
        f"highest failure rate is '{top_weak['name']}' ({top_weak['failure_rate']}%)."
    )


def serialize_lesson(
    lesson: Lesson,
    course: Course,
    topics_by_id: dict[int, Topic],
) -> dict[str, Any]:
    """Serialize a stored Lesson ORM object for list/API responses."""
    topic_obj = topics_by_id.get(lesson.topic_id) if lesson.topic_id else None
    topic_confirmed = topic_obj is not None and lesson.confidence >= CONFIDENCE_THRESHOLD

    research_payload: dict[str, Any] = {}
    if lesson.research_json:
        try:
            research_payload = json.loads(lesson.research_json)
        except ValueError:
            research_payload = {}

    try:
        summary_list = json.loads(lesson.summary)
        if not isinstance(summary_list, list):
            summary_list = [lesson.summary]
    except ValueError:
        summary_list = [lesson.summary]

    return {
        "id": lesson.id,
        "course_id": course.id,
        "course_code": course.code,
        "course_name": course.name,
        "url_hash": lesson.url_hash,
        "title": lesson.title,
        "summary": summary_list,
        "matched_topic": topic_obj.name if topic_confirmed and topic_obj else "Topic not confirmed",
        "topic_id": topic_obj.id if topic_confirmed and topic_obj else None,
        "topic_confirmed": topic_confirmed,
        "confidence": round(float(lesson.confidence), 2),
        "mode": research_payload.get("mode", "cached"),
        "research_notes": research_payload.get("research_notes", []),
        "sources": research_payload.get("sources", []),
    }


def list_analyzed_lessons(db: Session, course_id: int | None = None) -> list[dict[str, Any]]:
    """Return stored analyzed lessons newest-first, optionally filtered by course_id."""
    query = db.query(Lesson)
    if course_id is not None:
        query = query.filter(Lesson.course_id == course_id)
    lessons = query.order_by(Lesson.id.desc()).all()
    if not lessons:
        return []

    course_ids = {l.course_id for l in lessons}
    courses_by_id = {
        c.id: c for c in db.query(Course).filter(Course.id.in_(course_ids)).all()
    }
    topics = db.query(Topic).filter(Topic.course_id.in_(course_ids)).all()
    topics_by_id = {t.id: t for t in topics}

    items: list[dict[str, Any]] = []
    for l in lessons:
        course = courses_by_id.get(l.course_id)
        if course is not None:
            items.append(serialize_lesson(l, course, topics_by_id))
    return items


def analyze_lesson_content(
    db: Session,
    *,
    course: Course,
    url: str,
    title: str,
    text: str,
) -> dict[str, Any]:
    """Analyze visible lesson content, research references, match topic, and cache by URL hash."""
    canonical_url = url.strip() or f"local://{course.id}/{title.strip()}"
    url_digest = hash_url(canonical_url)

    topics = db.query(Topic).filter(Topic.course_id == course.id).order_by(Topic.order).all()
    topics_by_id = {t.id: t for t in topics}
    topic_lookup_lower = {t.name.lower(): t for t in topics}
    topic_names = [t.name for t in topics]

    # Check URL-hash cache first so the same lesson is processed once
    cached_lesson = (
        db.query(Lesson)
        .filter(Lesson.course_id == course.id, Lesson.url_hash == url_digest)
        .first()
    )
    if cached_lesson is not None:
        cached_topic = (
            topics_by_id.get(cached_lesson.topic_id)
            if cached_lesson.topic_id
            else None
        )
        topic_confirmed = (
            cached_topic is not None and cached_lesson.confidence >= CONFIDENCE_THRESHOLD
        )
        research_payload: dict[str, Any] = {}
        if cached_lesson.research_json:
            try:
                research_payload = json.loads(cached_lesson.research_json)
            except ValueError:
                research_payload = {}

        try:
            summary_list = json.loads(cached_lesson.summary)
            if not isinstance(summary_list, list):
                summary_list = [cached_lesson.summary]
        except ValueError:
            summary_list = [cached_lesson.summary]

        matched_name = cached_topic.name if topic_confirmed and cached_topic else "Topic not confirmed"
        return {
            "course_id": course.id,
            "course_code": course.code,
            "url_hash": url_digest,
            "title": cached_lesson.title,
            "cached": True,
            "mode": research_payload.get("mode", "cached"),
            "summary": summary_list,
            "matched_topic": matched_name,
            "topic_confirmed": topic_confirmed,
            "confidence": round(float(cached_lesson.confidence), 2),
            "research_notes": research_payload.get("research_notes", []),
            "sources": research_payload.get("sources", []),
            "weak_topic_note": _build_weak_topic_note(
                db, course, cached_topic.name if topic_confirmed and cached_topic else None
            ),
        }

    # Not cached: perform live reference research on visible content
    hint_topic, hint_conf = _keyword_match_topic(title, text, topic_names)
    queries = _build_research_queries(title, text, hint_topic, course.name)
    research_sources = search_reference_sources(queries, limit_per_query=2)
    verified_by_url = {s["url"]: s for s in research_sources}

    mode = "rule_based_fallback"
    summary_points: list[str] = []
    matched_topic_raw = "none"
    confidence = 0.0
    research_notes: list[str] = []
    selected_sources: list[dict[str, str]] = []

    if has_active_ai_key():
        try:
            system_prompt = load_prompt("lesson_analyze_system.txt")
            user_template = load_prompt("lesson_analyze_user.txt")
            topics_block = "\n".join(f"- {name}" for name in topic_names) or "- (none)"
            research_block = (
                "\n".join(
                    f"- {s['title']} ({s['url']}): {s['snippet']}" for s in research_sources
                )
                if research_sources
                else "- None available"
            )
            user_prompt = user_template.format(
                course_code=course.code,
                course_name=course.name,
                topics_block=topics_block,
                title=title or "(Untitled page)",
                text=text[:12000],
                research_block=research_block,
            )
            raw_reply = call_nebius_chat(system_prompt, user_prompt)
            parsed = extract_json_object(raw_reply)

            raw_summary = parsed.get("summary", [])
            if isinstance(raw_summary, list):
                summary_points = [str(item).strip() for item in raw_summary if str(item).strip()][:4]

            raw_topic = str(parsed.get("matched_topic", "none")).strip()
            matched_obj = topic_lookup_lower.get(raw_topic.lower())
            matched_topic_raw = matched_obj.name if matched_obj else "none"

            confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.0))))
            if matched_topic_raw == "none":
                confidence = min(confidence, 0.55)

            raw_notes = parsed.get("research_notes", [])
            if isinstance(raw_notes, list):
                research_notes = [str(n).strip() for n in raw_notes if str(n).strip()][:3]

            raw_urls = parsed.get("verified_source_urls", [])
            if isinstance(raw_urls, list):
                for u in raw_urls:
                    u_str = str(u).strip()
                    if u_str in verified_by_url:
                        src = verified_by_url[u_str]
                        selected_sources.append({"title": src["title"], "url": src["url"]})

            if not selected_sources and research_sources:
                selected_sources = [
                    {"title": s["title"], "url": s["url"]} for s in research_sources[:3]
                ]

            if summary_points:
                mode = get_active_provider_name()
        except Exception:
            mode = "rule_based_fallback"
            summary_points = []

    if mode not in ("nebius", "openrouter"):
        summary_points = _extractive_summary(text)
        matched_topic_raw = hint_topic
        confidence = hint_conf
        selected_sources = [{"title": s["title"], "url": s["url"]} for s in research_sources[:3]]
        research_notes = [
            f"{s['title']}: {s['snippet']}" for s in research_sources[:3] if s.get("snippet")
        ]
        if not research_notes:
            research_notes = [
                f"Analyzed visible content against {len(topic_names)} syllabus topics in {course.code}."
            ]

    topic_obj = (
        topic_lookup_lower.get(matched_topic_raw.lower())
        if matched_topic_raw != "none"
        else None
    )
    topic_confirmed = topic_obj is not None and confidence >= CONFIDENCE_THRESHOLD
    display_topic = topic_obj.name if topic_confirmed and topic_obj else "Topic not confirmed"

    research_json = json.dumps(
        {
            "mode": mode,
            "research_notes": research_notes,
            "sources": selected_sources,
        }
    )

    lesson_row = Lesson(
        course_id=course.id,
        topic_id=topic_obj.id if topic_confirmed and topic_obj else None,
        url_hash=url_digest,
        title=(title or "Untitled lesson")[:500],
        summary=json.dumps(summary_points),
        confidence=round(float(confidence), 2),
        research_json=research_json,
    )
    db.add(lesson_row)
    db.commit()

    return {
        "course_id": course.id,
        "course_code": course.code,
        "url_hash": url_digest,
        "title": lesson_row.title,
        "cached": False,
        "mode": mode,
        "summary": summary_points,
        "matched_topic": display_topic,
        "topic_confirmed": topic_confirmed,
        "confidence": round(float(confidence), 2),
        "research_notes": research_notes,
        "sources": selected_sources,
        "weak_topic_note": _build_weak_topic_note(
            db, course, topic_obj.name if topic_confirmed and topic_obj else None
        ),
    }
