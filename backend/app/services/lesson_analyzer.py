"""Lesson page analysis, topic matching, live research, and URL-hash caching."""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Course, Lesson, LessonAnalysisEvent, Topic
from app.services.analytics import compute_course_risk, compute_weak_topics
from app.services.nebius_client import (
    call_nebius_chat,
    extract_json_object,
    get_active_provider_name,
    has_active_ai_key,
    load_prompt,
)
from app.services.research import search_reference_sources
from app.services.security import hash_url
from app.services.supabase_sync import (
    fetch_events_from_supabase,
    get_supabase_status,
    push_event_to_supabase,
)

CONFIDENCE_THRESHOLD = 0.6

_JUNK_PHRASES: tuple[str, ...] = (
    "lorem ipsum",
    "dolor sit amet",
    "consectetur adipiscing",
    "sed do eiusmod",
    "tempor incididunt",
    "ut enim ad minim",
    "quis nostrud exercitation",
    "duis aute irure",
    "excepteur sint occaecat",
    "mollit anim id est laborum",
    "insert text here",
    "placeholder text",
    "coming soon",
    "asdfgh",
    "qwertyuiop",
)


def detect_junk_content(text: str) -> dict[str, Any] | None:
    """Detect Lorem ipsum, placeholder filler, or repetitive gibberish in visible text."""
    lower = text.lower()
    matched_phrases = [phrase for phrase in _JUNK_PHRASES if phrase in lower]

    words = re.findall(r"[a-zA-Z]{2,}", lower)
    repetitive_gibberish = False
    if len(words) >= 25:
        unique_ratio = len(set(words)) / len(words)
        if unique_ratio < 0.2:
            repetitive_gibberish = True

    # Strip URLs before checking consonant-cluster gibberish, and treat 'y' as a vowel
    text_no_urls = re.sub(r"https?://\S+", " ", lower)
    gibberish_tokens = re.findall(r"\b[a-z]*[bcdfghjklmnpqrstvwxz]{7,}[a-z]*\b", text_no_urls)

    if not matched_phrases and not repetitive_gibberish and not gibberish_tokens:
        return None

    snippets: list[str] = list(matched_phrases[:5])
    for tok in gibberish_tokens[:3]:
        if tok not in snippets:
            snippets.append(tok)

    reasons: list[str] = []
    if matched_phrases:
        reasons.append("placeholder/Lorem ipsum filler text")
    if repetitive_gibberish:
        reasons.append("excessively repetitive text")
    if gibberish_tokens:
        reasons.append("unintelligible keyboard-mash tokens")

    return {
        "detected": True,
        "severity": "critical",
        "title": "Red Alert: Junk or Placeholder Content Detected",
        "message": (
            f"Detected {' and '.join(reasons)} on this page. "
            "Remove or replace filler text with verified instructional material."
        ),
        "snippets": snippets,
    }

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


_GENERIC_TITLES = {
    "home",
    "index",
    "untitled",
    "untitled page",
    "dashboard",
    "lesson",
    "module",
    "page",
    "document",
    "new tab",
}


def _build_research_queries(
    title: str,
    text: str,
    matched_hint: str,
    course_name: str,
) -> list[str]:
    """Choose clean search queries from visible content and course context."""
    queries: list[str] = []
    cleaned_title = re.sub(r"\s+", " ", title).strip()
    if (
        cleaned_title
        and len(cleaned_title) >= 4
        and cleaned_title.lower() not in _GENERIC_TITLES
    ):
        queries.append(cleaned_title[:80])
    if matched_hint and matched_hint != "none" and matched_hint not in queries:
        queries.append(matched_hint)

    # Extract top domain keywords from visible text if title is generic or sparse
    if len(queries) < 2:
        top_terms = [k for k, _ in Counter(_tokenize(text)).most_common(4)]
        if top_terms:
            prefix = f"{course_name} " if course_name and course_name != "general academic" else ""
            queries.append(f"{prefix}{' '.join(top_terms[:3])}".strip())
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


def _build_teacher_audit(
    db: Session,
    *,
    course: Course | None,
    topic_name: str | None,
    topic_confirmed: bool,
    junk_alert: dict[str, Any] | None,
    content_check: dict[str, str] | None,
) -> dict[str, list[str]]:
    """Classify findings into Un-Used Content, Needs Improvement, and Outdated Content."""
    unused: list[str] = []
    improvement: list[str] = []
    outdated: list[str] = []

    if junk_alert and junk_alert.get("detected"):
        snippets = ", ".join(f'"{s}"' for s in (junk_alert.get("snippets") or [])[:3])
        unused.append(
            f"Placeholder / junk text detected ({snippets or 'filler text'}) — remove before publishing."
        )

    if not topic_confirmed:
        unused.append(
            "Content did not confirm against any syllabus topic (< 60% match); review if off-topic or unused."
        )

    if course is not None:
        weak_data = compute_weak_topics(db, course)
        syllabus = weak_data.get("syllabus_topics") or []
        uncovered = [t["name"] for t in syllabus if (t.get("lesson_count") or 0) == 0]
        if uncovered:
            unused.append(
                f"{len(uncovered)} topic(s) in {course.code} have 0 analyzed lessons so far (e.g. {', '.join(uncovered[:2])})."
            )

        weak_list = weak_data.get("weak_topics") or []
        matched_weak = [
            wt
            for wt in weak_list
            if topic_name and wt["name"].lower() == topic_name.lower()
        ]
        target_weak = matched_weak or weak_list[:2]
        for wt in target_weak:
            improvement.append(
                f"'{wt['name']}' shows {wt['failure_rate']}% failure rate (avg {wt['average_mark']}%) — add worked examples and formative practice."
            )

        risk_data = compute_course_risk(db, course)
        cq = risk_data.get("content_quality") or {}
        for m in cq.get("missing_topics") or []:
            outdated.append(f"Missing modern topic '{m['topic']}': {m['reason']}")

    if content_check and content_check.get("verdict"):
        st = content_check.get("status")
        if st == "needs_update" and content_check["verdict"] not in improvement:
            improvement.append(content_check["verdict"])
        elif st == "outdated" and not (junk_alert and junk_alert.get("detected")):
            outdated.append(content_check["verdict"])

    return {
        "unused_content": unused,
        "needs_improvement": improvement,
        "outdated_content": outdated,
    }


def _build_agent_update(
    *,
    teacher_audit: dict[str, list[str]],
    content_check: dict[str, str] | None,
    junk_alert: dict[str, Any] | None,
    research_notes: list[str],
    sources: list[dict[str, str]],
) -> dict[str, Any]:
    """Build structured page-update guidance when the Agent detects fixes are needed."""
    remove_snippets: list[str] = []
    if junk_alert and junk_alert.get("detected"):
        remove_snippets = [str(s) for s in (junk_alert.get("snippets") or []) if str(s).strip()]

    additions: list[str] = []
    for item in teacher_audit.get("outdated_content") or []:
        if item not in additions:
            additions.append(item)
    for item in teacher_audit.get("needs_improvement") or []:
        if item not in additions and len(additions) < 3:
            additions.append(item)
    for note in research_notes or []:
        clean = str(note).strip()
        if clean and clean not in additions and len(additions) < 4:
            additions.append(clean)

    status = (content_check or {}).get("status", "up_to_date")
    has_outdated = bool(teacher_audit.get("outdated_content")) or status == "outdated"
    has_improvement = bool(teacher_audit.get("needs_improvement")) or status == "needs_update"
    needs_update = bool(remove_snippets or has_outdated or has_improvement)

    if remove_snippets or has_outdated:
        priority = "high"
    elif has_improvement:
        priority = "medium"
    else:
        priority = "none"

    if remove_snippets:
        reason = "Agent detected placeholder/junk text and recommends cleaning & updating this lesson."
    elif has_outdated:
        reason = "Agent detected outdated syllabus coverage and added modern context."
    elif has_improvement:
        reason = "Agent identified weak-topic gaps and prepared targeted study reinforcements."
    else:
        reason = "Lesson content is aligned and up to date."

    return {
        "needs_update": needs_update,
        "priority": priority,
        "reason": reason,
        "remove_snippets": remove_snippets[:5],
        "additions": additions[:4] if needs_update else [],
        "reference_links": (sources or [])[:3] if needs_update else [],
    }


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
        "content_check": research_payload.get("content_check"),
        "junk_alert": research_payload.get("junk_alert"),
        "teacher_audit": research_payload.get("teacher_audit"),
        "research_notes": research_payload.get("research_notes", []),
        "sources": research_payload.get("sources", []),
    }


def record_lesson_analysis_event(
    db: Session,
    result: dict[str, Any],
    *,
    source: str = "extension",
) -> LessonAnalysisEvent:
    """Persist an analysis tracking event locally and sync to Supabase when configured."""
    junk = result.get("junk_alert") or {}
    check = result.get("content_check") or {}
    is_fake = bool(junk.get("detected"))
    is_abandoned = (not is_fake) and (check.get("status") == "outdated")
    is_useless = (not is_fake) and (not is_abandoned) and (not bool(result.get("topic_confirmed")))

    if is_fake:
        classification = "fake"
        reason = str(junk.get("message") or "Placeholder / fake content detected.")
    elif is_abandoned:
        classification = "abandoned"
        reason = str(check.get("verdict") or "Content flagged as outdated / abandoned.")
    elif is_useless:
        classification = "useless"
        reason = "Content did not match any course topic with >= 60% confidence."
    else:
        classification = "valid"
        reason = str(
            check.get("verdict")
            or f"Matched {result.get('course_code') or ''} — {result.get('matched_topic')}."
        )

    event_payload = {
        "course_id": result.get("course_id"),
        "course_code": result.get("course_code"),
        "title": str(result.get("title") or "Untitled lesson")[:500],
        "url_hash": str(result.get("url_hash") or ""),
        "source": source,
        "mode": str(result.get("mode") or "rule_based_fallback"),
        "classification": classification,
        "matched_topic": str(result.get("matched_topic") or "Topic not confirmed"),
        "topic_confirmed": bool(result.get("topic_confirmed")),
        "confidence": float(result.get("confidence") or 0.0),
        "is_fake": is_fake,
        "is_abandoned": is_abandoned,
        "is_useless": is_useless,
        "reason": reason,
    }

    synced = push_event_to_supabase(event_payload)
    row = LessonAnalysisEvent(
        course_id=event_payload["course_id"],
        course_code=event_payload["course_code"],
        title=event_payload["title"],
        url_hash=event_payload["url_hash"],
        source=event_payload["source"],
        mode=event_payload["mode"],
        classification=classification,
        matched_topic=event_payload["matched_topic"],
        topic_confirmed=1 if event_payload["topic_confirmed"] else 0,
        confidence=event_payload["confidence"],
        is_fake=1 if is_fake else 0,
        is_abandoned=1 if is_abandoned else 0,
        is_useless=1 if is_useless else 0,
        reason=reason,
        supabase_synced=1 if synced else 0,
    )
    db.add(row)
    db.commit()
    return row


def get_lesson_analytics_summary(db: Session) -> dict[str, Any]:
    """Aggregate staff/extension analysis counts from Supabase (when live) or local DB."""
    supa_rows = fetch_events_from_supabase()
    if supa_rows is not None:
        total = len(supa_rows)
        fake_count = sum(1 for r in supa_rows if r.get("classification") == "fake")
        abandoned_count = sum(1 for r in supa_rows if r.get("classification") == "abandoned")
        useless_count = sum(1 for r in supa_rows if r.get("classification") == "useless")
        valid_count = sum(1 for r in supa_rows if r.get("classification") == "valid")
        ext_count = sum(1 for r in supa_rows if r.get("source") == "extension")
        web_count = sum(1 for r in supa_rows if r.get("source") == "web")
        recent = [
            {
                "id": r.get("id"),
                "course_id": r.get("course_id"),
                "course_code": r.get("course_code"),
                "title": r.get("title", "Untitled"),
                "source": r.get("source", "extension"),
                "mode": r.get("mode", "rule_based_fallback"),
                "classification": r.get("classification", "valid"),
                "matched_topic": r.get("matched_topic", "Topic not confirmed"),
                "confidence": round(float(r.get("confidence") or 0.0), 2),
                "reason": r.get("reason", ""),
                "supabase_synced": True,
                "created_at": r.get("created_at"),
            }
            for r in supa_rows[:25]
        ]
        return {
            "total_analyses": total,
            "valid_count": valid_count,
            "fake_count": fake_count,
            "abandoned_count": abandoned_count,
            "useless_count": useless_count,
            "by_source": {"extension": ext_count, "web": web_count},
            "supabase": get_supabase_status(),
            "recent_events": recent,
        }

    events = (
        db.query(LessonAnalysisEvent)
        .order_by(LessonAnalysisEvent.id.desc())
        .all()
    )
    total = len(events)
    fake_count = sum(1 for e in events if e.classification == "fake")
    abandoned_count = sum(1 for e in events if e.classification == "abandoned")
    useless_count = sum(1 for e in events if e.classification == "useless")
    valid_count = sum(1 for e in events if e.classification == "valid")
    ext_count = sum(1 for e in events if e.source == "extension")
    web_count = sum(1 for e in events if e.source == "web")

    recent = [
        {
            "id": e.id,
            "course_id": e.course_id,
            "course_code": e.course_code,
            "title": e.title,
            "source": e.source,
            "mode": e.mode,
            "classification": e.classification,
            "matched_topic": e.matched_topic,
            "confidence": round(float(e.confidence), 2),
            "reason": e.reason,
            "supabase_synced": bool(e.supabase_synced),
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in events[:25]
    ]

    return {
        "total_analyses": total,
        "valid_count": valid_count,
        "fake_count": fake_count,
        "abandoned_count": abandoned_count,
        "useless_count": useless_count,
        "by_source": {"extension": ext_count, "web": web_count},
        "supabase": get_supabase_status(),
        "recent_events": recent,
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
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Analyze visible lesson content, research references, match topic, and cache by URL hash."""
    canonical_url = url.strip() or f"local://{course.id}/{title.strip()}"
    url_digest = hash_url(canonical_url)

    topics = db.query(Topic).filter(Topic.course_id == course.id).order_by(Topic.order).all()
    topics_by_id = {t.id: t for t in topics}
    topic_lookup_lower = {t.name.lower(): t for t in topics}
    topic_names = [t.name for t in topics]

    # Check URL-hash cache first; refresh automatically if cached as fallback and an AI key is now active
    cached_lesson = (
        db.query(Lesson)
        .filter(Lesson.course_id == course.id, Lesson.url_hash == url_digest)
        .first()
    )
    if cached_lesson is not None and not force_refresh:
        cached_payload: dict[str, Any] = {}
        if cached_lesson.research_json:
            try:
                cached_payload = json.loads(cached_lesson.research_json)
            except ValueError:
                cached_payload = {}

        should_upgrade_with_ai = (
            cached_payload.get("mode") == "rule_based_fallback" and has_active_ai_key()
        )
        if not should_upgrade_with_ai:
            cached_topic = (
                topics_by_id.get(cached_lesson.topic_id)
                if cached_lesson.topic_id
                else None
            )
            topic_confirmed = (
                cached_topic is not None and cached_lesson.confidence >= CONFIDENCE_THRESHOLD
            )
            try:
                summary_list = json.loads(cached_lesson.summary)
                if not isinstance(summary_list, list):
                    summary_list = [cached_lesson.summary]
            except ValueError:
                summary_list = [cached_lesson.summary]

            matched_name = (
                cached_topic.name if topic_confirmed and cached_topic else "Topic not confirmed"
            )
            cached_junk = cached_payload.get("junk_alert") or detect_junk_content(text)
            cached_check = cached_payload.get("content_check")
            cached_audit = cached_payload.get("teacher_audit") or _build_teacher_audit(
                db,
                course=course,
                topic_name=cached_topic.name if topic_confirmed and cached_topic else None,
                topic_confirmed=topic_confirmed,
                junk_alert=cached_junk,
                content_check=cached_check,
            )
            cached_notes = cached_payload.get("research_notes", [])
            cached_sources = cached_payload.get("sources", [])
            cached_agent_update = cached_payload.get("agent_update") or _build_agent_update(
                teacher_audit=cached_audit,
                content_check=cached_check,
                junk_alert=cached_junk,
                research_notes=cached_notes,
                sources=cached_sources,
            )
            return {
                "course_id": course.id,
                "course_code": course.code,
                "course_name": course.name,
                "url_hash": url_digest,
                "title": cached_lesson.title,
                "cached": True,
                "mode": cached_payload.get("mode", "cached"),
                "summary": summary_list,
                "matched_topic": matched_name,
                "topic_confirmed": topic_confirmed,
                "confidence": round(float(cached_lesson.confidence), 2),
                "content_check": cached_check,
                "junk_alert": cached_junk,
                "teacher_audit": cached_audit,
                "agent_update": cached_agent_update,
                "research_notes": cached_notes,
                "sources": cached_sources,
                "weak_topic_note": _build_weak_topic_note(
                    db, course, cached_topic.name if topic_confirmed and cached_topic else None
                ),
            }

    # Not cached (or refreshing): perform live reference research on visible content
    hint_topic, hint_conf = _keyword_match_topic(title, text, topic_names)
    queries = _build_research_queries(title, text, hint_topic, course.name)
    research_sources = search_reference_sources(queries, limit_per_query=2)
    verified_by_url = {s["url"]: s for s in research_sources}

    mode = "rule_based_fallback"
    summary_points: list[str] = []
    matched_topic_raw = "none"
    confidence = 0.0
    content_check: dict[str, str] | None = None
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

            raw_check = parsed.get("content_check")
            if isinstance(raw_check, dict):
                status_val = str(raw_check.get("status", "up_to_date")).strip().lower()
                if status_val not in {"up_to_date", "needs_update", "outdated"}:
                    status_val = "needs_update"
                verdict_val = str(raw_check.get("verdict", "")).strip()
                if verdict_val:
                    content_check = {"status": status_val, "verdict": verdict_val}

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
        content_check = {
            "status": "up_to_date" if hint_conf >= CONFIDENCE_THRESHOLD else "needs_update",
            "verdict": (
                f"Aligned with syllabus topic '{hint_topic}' ({round(hint_conf * 100)}% keyword match)."
                if hint_conf >= CONFIDENCE_THRESHOLD
                else "Visible content could not be firmly mapped to an existing course topic."
            ),
        }

    topic_obj = (
        topic_lookup_lower.get(matched_topic_raw.lower())
        if matched_topic_raw != "none"
        else None
    )
    topic_confirmed = topic_obj is not None and confidence >= CONFIDENCE_THRESHOLD
    display_topic = topic_obj.name if topic_confirmed and topic_obj else "Topic not confirmed"

    junk_alert = detect_junk_content(text)
    if junk_alert is not None:
        content_check = {
            "status": "outdated",
            "verdict": f"Red alert: {junk_alert['message']}",
        }

    teacher_audit = _build_teacher_audit(
        db,
        course=course,
        topic_name=topic_obj.name if topic_confirmed and topic_obj else None,
        topic_confirmed=topic_confirmed,
        junk_alert=junk_alert,
        content_check=content_check,
    )
    agent_update = _build_agent_update(
        teacher_audit=teacher_audit,
        content_check=content_check,
        junk_alert=junk_alert,
        research_notes=research_notes,
        sources=selected_sources,
    )

    research_json = json.dumps(
        {
            "mode": mode,
            "content_check": content_check,
            "junk_alert": junk_alert,
            "teacher_audit": teacher_audit,
            "agent_update": agent_update,
            "research_notes": research_notes,
            "sources": selected_sources,
        }
    )

    if cached_lesson is not None:
        cached_lesson.topic_id = topic_obj.id if topic_confirmed and topic_obj else None
        cached_lesson.title = (title or "Untitled lesson")[:500]
        cached_lesson.summary = json.dumps(summary_points)
        cached_lesson.confidence = round(float(confidence), 2)
        cached_lesson.research_json = research_json
        lesson_row = cached_lesson
    else:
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
        "course_name": course.name,
        "url_hash": url_digest,
        "title": lesson_row.title,
        "cached": False,
        "mode": mode,
        "summary": summary_points,
        "matched_topic": display_topic,
        "topic_confirmed": topic_confirmed,
        "confidence": round(float(confidence), 2),
        "content_check": content_check,
        "junk_alert": junk_alert,
        "teacher_audit": teacher_audit,
        "agent_update": agent_update,
        "research_notes": research_notes,
        "sources": selected_sources,
        "weak_topic_note": _build_weak_topic_note(
            db, course, topic_obj.name if topic_confirmed and topic_obj else None
        ),
    }


def analyze_lesson_auto(
    db: Session,
    *,
    url: str,
    title: str,
    text: str,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Automatically detect which course & topic visible lesson text belongs to."""
    courses = db.query(Course).order_by(Course.id.asc()).all()

    canonical_url = url.strip() or f"local://auto/{title.strip()}"
    url_digest = hash_url(canonical_url)

    topics_all = db.query(Topic).order_by(Topic.course_id.asc(), Topic.order.asc()).all()
    topics_by_course: dict[int, list[Topic]] = {}
    topics_by_id: dict[int, Topic] = {}
    for t in topics_all:
        topics_by_course.setdefault(t.course_id, []).append(t)
        topics_by_id[t.id] = t
    courses_by_id = {c.id: c for c in courses}
    courses_by_code = {c.code.upper(): c for c in courses}

    # Check URL-hash cache across courses when course_id is omitted
    cached_lesson = (
        db.query(Lesson)
        .filter(Lesson.url_hash == url_digest)
        .order_by(Lesson.id.desc())
        .first()
    )
    if cached_lesson is not None and not force_refresh:
        cached_payload: dict[str, Any] = {}
        if cached_lesson.research_json:
            try:
                cached_payload = json.loads(cached_lesson.research_json)
            except ValueError:
                cached_payload = {}

        should_upgrade = (
            cached_payload.get("mode") == "rule_based_fallback" and has_active_ai_key()
        )
        if not should_upgrade:
            course = courses_by_id.get(cached_lesson.course_id)
            cached_topic = (
                topics_by_id.get(cached_lesson.topic_id) if cached_lesson.topic_id else None
            )
            topic_confirmed = (
                course is not None
                and cached_topic is not None
                and cached_lesson.confidence >= CONFIDENCE_THRESHOLD
            )
            try:
                summary_list = json.loads(cached_lesson.summary)
                if not isinstance(summary_list, list):
                    summary_list = [cached_lesson.summary]
            except ValueError:
                summary_list = [cached_lesson.summary]

            cached_junk = cached_payload.get("junk_alert") or detect_junk_content(text)
            cached_check = cached_payload.get("content_check")
            cached_audit = cached_payload.get("teacher_audit") or _build_teacher_audit(
                db,
                course=course,
                topic_name=cached_topic.name if topic_confirmed and cached_topic else None,
                topic_confirmed=topic_confirmed,
                junk_alert=cached_junk,
                content_check=cached_check,
            )
            cached_notes = cached_payload.get("research_notes", [])
            cached_sources = cached_payload.get("sources", [])
            cached_agent_update = cached_payload.get("agent_update") or _build_agent_update(
                teacher_audit=cached_audit,
                content_check=cached_check,
                junk_alert=cached_junk,
                research_notes=cached_notes,
                sources=cached_sources,
            )
            return {
                "course_id": course.id if course else None,
                "course_code": course.code if course else None,
                "course_name": course.name if course else "Course not confirmed",
                "url_hash": url_digest,
                "title": cached_lesson.title,
                "cached": True,
                "mode": cached_payload.get("mode", "cached"),
                "summary": summary_list,
                "matched_topic": (
                    cached_topic.name if topic_confirmed and cached_topic else "Topic not confirmed"
                ),
                "topic_confirmed": topic_confirmed,
                "confidence": round(float(cached_lesson.confidence), 2),
                "content_check": cached_check,
                "junk_alert": cached_junk,
                "teacher_audit": cached_audit,
                "agent_update": cached_agent_update,
                "research_notes": cached_notes,
                "sources": cached_sources,
                "weak_topic_note": (
                    _build_weak_topic_note(
                        db,
                        course,
                        cached_topic.name if topic_confirmed and cached_topic else None,
                    )
                    if course
                    else None
                ),
            }

    # Score every course's topics to find best keyword candidate
    best_course: Course | None = None
    best_topic_hint = "none"
    best_conf_hint = 0.0
    for c in courses:
        c_topic_names = [t.name for t in topics_by_course.get(c.id, [])]
        t_match, t_conf = _keyword_match_topic(title, text, c_topic_names)
        if t_conf > best_conf_hint:
            best_conf_hint = t_conf
            best_topic_hint = t_match
            best_course = c

    queries = _build_research_queries(
        title,
        text,
        best_topic_hint,
        best_course.name if best_course else "general academic",
    )
    research_sources = search_reference_sources(queries, limit_per_query=2)
    verified_by_url = {s["url"]: s for s in research_sources}

    mode = "rule_based_fallback"
    summary_points: list[str] = []
    matched_course_obj: Course | None = None
    matched_topic_raw = "none"
    confidence = 0.0
    content_check: dict[str, str] | None = None
    research_notes: list[str] = []
    selected_sources: list[dict[str, str]] = []

    if has_active_ai_key():
        try:
            system_prompt = load_prompt("lesson_autodetect_system.txt")
            user_template = load_prompt("lesson_autodetect_user.txt")
            courses_lines = []
            for c in courses:
                t_list = ", ".join(t.name for t in topics_by_course.get(c.id, []))
                courses_lines.append(f"- {c.code} ({c.name}): [{t_list}]")
            courses_block = (
                "\n".join(courses_lines)
                if courses_lines
                else "- None uploaded yet (return matched_course_code='none' and matched_topic='none')"
            )
            research_block = (
                "\n".join(
                    f"- {s['title']} ({s['url']}): {s['snippet']}" for s in research_sources
                )
                if research_sources
                else "- None available"
            )
            user_prompt = user_template.format(
                courses_block=courses_block,
                title=title or "(Untitled page)",
                text=text[:12000],
                research_block=research_block,
            )
            raw_reply = call_nebius_chat(system_prompt, user_prompt)
            parsed = extract_json_object(raw_reply)

            raw_summary = parsed.get("summary", [])
            if isinstance(raw_summary, list):
                summary_points = [str(item).strip() for item in raw_summary if str(item).strip()][:4]

            raw_code = str(parsed.get("matched_course_code", "none")).strip().upper()
            matched_course_obj = courses_by_code.get(raw_code)

            if matched_course_obj is not None:
                c_topic_lookup = {
                    t.name.lower(): t for t in topics_by_course.get(matched_course_obj.id, [])
                }
                raw_topic = str(parsed.get("matched_topic", "none")).strip()
                matched_t_obj = c_topic_lookup.get(raw_topic.lower())
                matched_topic_raw = matched_t_obj.name if matched_t_obj else "none"
            else:
                matched_topic_raw = "none"

            confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.0))))
            if matched_course_obj is None or matched_topic_raw == "none":
                confidence = min(confidence, 0.55)

            raw_check = parsed.get("content_check")
            if isinstance(raw_check, dict):
                status_val = str(raw_check.get("status", "up_to_date")).strip().lower()
                if status_val not in {"up_to_date", "needs_update", "outdated"}:
                    status_val = "needs_update"
                verdict_val = str(raw_check.get("verdict", "")).strip()
                if verdict_val:
                    content_check = {"status": status_val, "verdict": verdict_val}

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
        matched_course_obj = best_course if best_conf_hint >= CONFIDENCE_THRESHOLD else None
        matched_topic_raw = best_topic_hint if matched_course_obj else "none"
        confidence = best_conf_hint
        selected_sources = [{"title": s["title"], "url": s["url"]} for s in research_sources[:3]]
        research_notes = [
            f"{s['title']}: {s['snippet']}" for s in research_sources[:3] if s.get("snippet")
        ]
        if not research_notes:
            research_notes = ["Investigated visible content across all available course syllabi."]
        content_check = {
            "status": "up_to_date" if matched_course_obj else "needs_update",
            "verdict": (
                f"Detected match with {matched_course_obj.code} — '{matched_topic_raw}' ({round(confidence * 100)}% match)."
                if matched_course_obj
                else "Visible content did not match any stored course syllabus with high confidence."
            ),
        }

    topic_obj: Topic | None = None
    if matched_course_obj is not None and matched_topic_raw != "none":
        c_topic_lookup = {
            t.name.lower(): t for t in topics_by_course.get(matched_course_obj.id, [])
        }
        topic_obj = c_topic_lookup.get(matched_topic_raw.lower())

    topic_confirmed = (
        matched_course_obj is not None
        and topic_obj is not None
        and confidence >= CONFIDENCE_THRESHOLD
    )
    display_topic = topic_obj.name if topic_confirmed and topic_obj else "Topic not confirmed"

    junk_alert = detect_junk_content(text)
    if junk_alert is not None:
        content_check = {
            "status": "outdated",
            "verdict": f"Red alert: {junk_alert['message']}",
        }

    teacher_audit = _build_teacher_audit(
        db,
        course=matched_course_obj,
        topic_name=topic_obj.name if topic_confirmed and topic_obj else None,
        topic_confirmed=topic_confirmed,
        junk_alert=junk_alert,
        content_check=content_check,
    )
    agent_update = _build_agent_update(
        teacher_audit=teacher_audit,
        content_check=content_check,
        junk_alert=junk_alert,
        research_notes=research_notes,
        sources=selected_sources,
    )

    research_json = json.dumps(
        {
            "mode": mode,
            "content_check": content_check,
            "junk_alert": junk_alert,
            "teacher_audit": teacher_audit,
            "agent_update": agent_update,
            "research_notes": research_notes,
            "sources": selected_sources,
        }
    )

    # Persist into lessons table when a course is identified so it appears on Lessons & Topics UI
    if matched_course_obj is not None:
        existing_for_course = (
            db.query(Lesson)
            .filter(Lesson.course_id == matched_course_obj.id, Lesson.url_hash == url_digest)
            .first()
        )
        if existing_for_course is not None:
            existing_for_course.topic_id = topic_obj.id if topic_confirmed and topic_obj else None
            existing_for_course.title = (title or "Untitled lesson")[:500]
            existing_for_course.summary = json.dumps(summary_points)
            existing_for_course.confidence = round(float(confidence), 2)
            existing_for_course.research_json = research_json
        else:
            db.add(
                Lesson(
                    course_id=matched_course_obj.id,
                    topic_id=topic_obj.id if topic_confirmed and topic_obj else None,
                    url_hash=url_digest,
                    title=(title or "Untitled lesson")[:500],
                    summary=json.dumps(summary_points),
                    confidence=round(float(confidence), 2),
                    research_json=research_json,
                )
            )
        db.commit()

    return {
        "course_id": matched_course_obj.id if matched_course_obj else None,
        "course_code": matched_course_obj.code if matched_course_obj else None,
        "course_name": matched_course_obj.name if matched_course_obj else "Course not confirmed",
        "url_hash": url_digest,
        "title": (title or "Untitled lesson")[:500],
        "cached": False,
        "mode": mode,
        "summary": summary_points,
        "matched_topic": display_topic,
        "topic_confirmed": topic_confirmed,
        "confidence": round(float(confidence), 2),
        "content_check": content_check,
        "junk_alert": junk_alert,
        "teacher_audit": teacher_audit,
        "agent_update": agent_update,
        "research_notes": research_notes,
        "sources": selected_sources,
        "weak_topic_note": (
            _build_weak_topic_note(
                db,
                matched_course_obj,
                topic_obj.name if topic_confirmed and topic_obj else None,
            )
            if matched_course_obj
            else None
        ),
    }
