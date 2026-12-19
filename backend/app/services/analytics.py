"""Course risk ranking, semester trend, ML risk prediction, and weak-topic analytics."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Attendance, Course, Mark, Topic

PASS_THRESHOLD_PCT = 50.0
WEAK_TOPIC_FAIL_THRESHOLD_PCT = 40.0
WEAK_TOPIC_AVG_THRESHOLD_PCT = 55.0

# Modern syllabus topic checks keyed by course subject keywords.
SYLLABUS_BENCHMARKS: list[dict[str, Any]] = [
    {
        "course_keywords": ("database", "sql", "db"),
        "expected": [
            {
                "topic": "NoSQL & Document Databases",
                "match_keywords": ("nosql", "document", "non-relational", "mongodb", "key-value"),
                "reason": "Modern database curricula cover non-relational / NoSQL models alongside SQL.",
            },
            {
                "topic": "Distributed & Cloud Databases",
                "match_keywords": ("distributed", "cloud", "replication", "sharding"),
                "reason": "Modern data systems require understanding replication, partitioning, and cloud storage.",
            },
        ],
    },
    {
        "course_keywords": ("data structures", "algorithms", "cs101"),
        "expected": [
            {
                "topic": "Asymptotic Complexity",
                "match_keywords": ("asymptotic", "big-o", "complexity"),
                "reason": "Essential foundation for algorithm analysis.",
            },
            {
                "topic": "Graph & Dynamic Programming",
                "match_keywords": ("graph", "dynamic programming"),
                "reason": "Core problem-solving paradigms for intermediate CS.",
            },
        ],
    },
    {
        "course_keywords": ("software engineering", "se301"),
        "expected": [
            {
                "topic": "Version Control & Automated Testing",
                "match_keywords": ("version control", "unit testing", "testing"),
                "reason": "Core modern engineering workflow.",
            },
            {
                "topic": "CI/CD & Release Automation",
                "match_keywords": ("ci/cd", "devops", "pipeline", "release"),
                "reason": "Industry-standard continuous delivery practice.",
            },
        ],
    },
]


def _compute_topic_metrics(
    marks: list[Mark],
    topics_by_id: dict[int, Topic],
) -> list[dict[str, Any]]:
    """Compute per-topic average mark, failure rate, and weak flag."""
    topic_marks = [m for m in marks if m.topic_id is not None and m.topic_id in topics_by_id]
    if not topic_marks:
        return []

    rows = []
    for m in topic_marks:
        max_s = float(m.max_score) if m.max_score and m.max_score > 0 else 100.0
        pct = max(0.0, min(100.0, (float(m.score) / max_s) * 100.0))
        rows.append({"topic_id": m.topic_id, "pct": pct})

    df = pd.DataFrame(rows)
    topic_items: list[dict[str, Any]] = []
    for topic_id, group in df.groupby("topic_id"):
        topic_obj = topics_by_id[int(topic_id)]
        avg_mark = round(float(group["pct"].mean()), 1)
        fail_rate = round(float((group["pct"] < PASS_THRESHOLD_PCT).mean() * 100.0), 1)
        is_weak = (
            fail_rate >= WEAK_TOPIC_FAIL_THRESHOLD_PCT
            or avg_mark < WEAK_TOPIC_AVG_THRESHOLD_PCT
        )
        topic_items.append(
            {
                "topic_id": topic_obj.id,
                "name": topic_obj.name,
                "order": topic_obj.order,
                "record_count": int(len(group)),
                "average_mark": avg_mark,
                "failure_rate": fail_rate,
                "is_weak": is_weak,
            }
        )

    topic_items.sort(key=lambda t: (t["failure_rate"], -t["average_mark"]), reverse=True)
    return topic_items


def evaluate_content_quality(
    course: Course,
    topics: list[Topic],
    topic_metrics: list[dict[str, Any]],
    trend_direction: str,
    fail_rate: float,
) -> dict[str, Any]:
    """Assess whether course syllabus & content are up to date based on topic coverage and marks."""
    course_text = f"{course.code} {course.name}".lower()
    topic_names_lower = [t.name.lower() for t in topics]

    missing_topics: list[dict[str, str]] = []
    for benchmark in SYLLABUS_BENCHMARKS:
        if any(kw in course_text for kw in benchmark["course_keywords"]):
            for exp in benchmark["expected"]:
                covered = any(
                    any(mk in t_name for mk in exp["match_keywords"])
                    for t_name in topic_names_lower
                )
                if not covered:
                    missing_topics.append({"topic": exp["topic"], "reason": exp["reason"]})

    weak_topics = [t for t in topic_metrics if t["is_weak"]]
    has_topics = len(topics) > 0

    checks = [
        {
            "check": "Syllabus Topic Structure",
            "passed": has_topics,
            "detail": (
                f"{len(topics)} syllabus topics mapped."
                if has_topics
                else "No syllabus topics mapped; assessment-level marks only."
            ),
        },
        {
            "check": "Modern Curriculum Currency",
            "passed": len(missing_topics) == 0,
            "detail": (
                "No missing modern benchmark topics detected."
                if len(missing_topics) == 0
                else (
                    f"Missing {len(missing_topics)} modern topic(s): "
                    + ", ".join(m["topic"] for m in missing_topics)
                ),
            ),
        },
        {
            "check": "Learning Material Effectiveness",
            "passed": len(weak_topics) == 0 and fail_rate < 35.0,
            "detail": (
                "All topics within target mastery thresholds."
                if len(weak_topics) == 0 and fail_rate < 35.0
                else f"{len(weak_topics)} weak topic(s) and {fail_rate}% overall failure rate indicate materials need refresh."
            ),
        },
        {
            "check": "Multi-Semester Stability",
            "passed": trend_direction != "declining",
            "detail": f"Semester trend is {trend_direction}.",
        },
    ]

    score = 100
    if not has_topics:
        score -= 20
    score -= len(missing_topics) * 25
    score -= min(30, len(weak_topics) * 10)
    if trend_direction == "declining":
        score -= 15
    elif trend_direction == "improving":
        score = min(100, score + 5)
    quality_score = max(0, min(100, score))

    if len(missing_topics) > 0:
        status = "outdated"
        label = "Outdated"
        is_up_to_date = False
        summary = (
            f"Syllabus is outdated: omits {', '.join(m['topic'] for m in missing_topics)}"
            + (f" and has {len(weak_topics)} weak topic(s)." if weak_topics else ".")
        )
    elif (
        trend_direction == "declining"
        or fail_rate >= 35.0
        or (len(weak_topics) >= 2 and trend_direction != "improving")
        or not has_topics
    ):
        status = "needs_update"
        label = "Needs Update"
        is_up_to_date = False
        if not has_topics:
            summary = "Topic-level syllabus breakdown is missing; add topic tags to assess content currency."
        else:
            weak_names = ", ".join(t["name"] for t in weak_topics[:2])
            summary = (
                f"Core syllabus topics are present, but {trend_direction} performance "
                + (f"and weak topics ({weak_names}) " if weak_names else "")
                + "indicate content updates are needed."
            )
    else:
        status = "up_to_date"
        label = "Up to Date"
        is_up_to_date = True
        summary = "Syllabus covers modern benchmark topics with stable or improving student outcomes."

    return {
        "is_up_to_date": is_up_to_date,
        "status": status,
        "label": label,
        "quality_score": quality_score,
        "summary": summary,
        "missing_topics": missing_topics,
        "checks": checks,
    }


def _compute_ml_risk(df: pd.DataFrame) -> float | None:
    """Predict proportion of at-risk records via scikit-learn when data >= threshold.

    Uses LogisticRegression on attendance and normalized score features when both
    classes (pass and fail) exist; skips cleanly on small or single-class datasets.
    """
    if len(df) < settings.SMALL_DATA_THRESHOLD:
        return None

    y = (df["pct"] < PASS_THRESHOLD_PCT).astype(int)
    if y.nunique() < 2:
        return round(float(y.mean() * 100.0), 1)

    features = df[["attendance_pct", "semester_idx"]].to_numpy(dtype=float)
    model = LogisticRegression(max_iter=300, random_state=42)
    model.fit(features, y)
    probs = model.predict_proba(features)[:, 1]
    return round(float((probs >= 0.5).mean() * 100.0), 1)


def compute_course_risk(db: Session, course: Course) -> dict[str, Any]:
    """Compute failure rate, average mark, semester trend, content quality, and risk for a course."""
    marks = db.query(Mark).filter(Mark.course_id == course.id).all()
    topics = db.query(Topic).filter(Topic.course_id == course.id).order_by(Topic.order).all()
    topics_by_id = {t.id: t for t in topics}

    if not marks:
        content_quality = evaluate_content_quality(course, topics, [], "stable", 0.0)
        return {
            "course_id": course.id,
            "code": course.code,
            "name": course.name,
            "semester": course.semester,
            "student_count": 0,
            "record_count": 0,
            "small_data_mode": True,
            "average_mark": 0.0,
            "failure_rate": 0.0,
            "trend_slope": 0.0,
            "trend_direction": "stable",
            "risk_score": 0.0,
            "risk_level": "low",
            "ml_predicted_at_risk_rate": None,
            "ml_note": f"Fewer than {settings.SMALL_DATA_THRESHOLD} records: showing statistics only; ML prediction skipped.",
            "semester_stats": [],
            "content_quality": content_quality,
        }

    att_rows = db.query(Attendance).filter(Attendance.course_id == course.id).all()
    att_by_student = {a.student_id: float(a.percent) for a in att_rows}

    records = []
    for m in marks:
        max_s = float(m.max_score) if m.max_score and m.max_score > 0 else 100.0
        pct = max(0.0, min(100.0, (float(m.score) / max_s) * 100.0))
        records.append(
            {
                "student_id": m.student_id,
                "semester": m.semester or course.semester,
                "pct": pct,
                "attendance_pct": att_by_student.get(m.student_id, 75.0),
            }
        )

    df = pd.DataFrame(records)
    semesters_sorted = sorted(df["semester"].unique().tolist())
    sem_idx_map = {sem: idx for idx, sem in enumerate(semesters_sorted)}
    df["semester_idx"] = df["semester"].map(sem_idx_map)

    record_count = int(len(df))
    student_count = int(df["student_id"].nunique())
    small_data_mode = record_count < settings.SMALL_DATA_THRESHOLD

    avg_mark = round(float(df["pct"].mean()), 1)
    fail_rate = round(float((df["pct"] < PASS_THRESHOLD_PCT).mean() * 100.0), 1)

    semester_stats: list[dict[str, Any]] = []
    for sem in semesters_sorted:
        sub = df[df["semester"] == sem]
        semester_stats.append(
            {
                "semester": sem,
                "average_mark": round(float(sub["pct"].mean()), 1),
                "failure_rate": round(float((sub["pct"] < PASS_THRESHOLD_PCT).mean() * 100.0), 1),
                "student_count": int(sub["student_id"].nunique()),
                "record_count": int(len(sub)),
            }
        )

    trend_slope = 0.0
    trend_direction = "stable"
    if len(semester_stats) >= 2:
        x = np.arange(len(semester_stats), dtype=float)
        y_vals = np.array([s["average_mark"] for s in semester_stats], dtype=float)
        trend_slope = round(float(np.polyfit(x, y_vals, 1)[0]), 2)
        if trend_slope <= -1.0:
            trend_direction = "declining"
        elif trend_slope >= 1.0:
            trend_direction = "improving"

    # Risk score (0-100): weighted failure rate, low average mark, and declining trend penalty
    trend_penalty = max(0.0, -trend_slope * 2.5)
    risk_score = round(
        min(100.0, max(0.0, (0.55 * fail_rate) + (0.35 * (100.0 - avg_mark)) + trend_penalty)),
        1,
    )
    if risk_score >= 45.0:
        risk_level = "high"
    elif risk_score >= 28.0:
        risk_level = "medium"
    else:
        risk_level = "low"

    ml_rate = None if small_data_mode else _compute_ml_risk(df)
    ml_note = (
        f"Fewer than {settings.SMALL_DATA_THRESHOLD} records ({record_count}): statistics only; ML prediction skipped."
        if small_data_mode
        else "ML risk model active."
    )

    topic_metrics = _compute_topic_metrics(marks, topics_by_id)
    content_quality = evaluate_content_quality(
        course, topics, topic_metrics, trend_direction, fail_rate
    )

    return {
        "course_id": course.id,
        "code": course.code,
        "name": course.name,
        "semester": course.semester,
        "student_count": student_count,
        "record_count": record_count,
        "small_data_mode": small_data_mode,
        "average_mark": avg_mark,
        "failure_rate": fail_rate,
        "trend_slope": trend_slope,
        "trend_direction": trend_direction,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "ml_predicted_at_risk_rate": ml_rate,
        "ml_note": ml_note,
        "semester_stats": semester_stats,
        "content_quality": content_quality,
    }


def list_ranked_courses(db: Session, staff_id: int) -> list[dict[str, Any]]:
    """Return all courses owned by staff_id ranked from highest risk to lowest."""
    courses = db.query(Course).filter(Course.staff_id == staff_id).all()
    ranked = [compute_course_risk(db, c) for c in courses]
    ranked.sort(
        key=lambda item: (item["risk_score"], item["failure_rate"], -item["average_mark"]),
        reverse=True,
    )
    for rank_idx, item in enumerate(ranked, start=1):
        item["risk_rank"] = rank_idx
    return ranked


def compute_weak_topics(db: Session, course: Course) -> dict[str, Any]:
    """Compute per-topic failure rates if topic-level marks exist, else subject-level summary."""
    marks = db.query(Mark).filter(Mark.course_id == course.id).all()
    topics_by_id = {
        t.id: t for t in db.query(Topic).filter(Topic.course_id == course.id).order_by(Topic.order).all()
    }

    overall = compute_course_risk(db, course)
    topic_items = _compute_topic_metrics(marks, topics_by_id)

    if not topic_items:
        return {
            "course_id": course.id,
            "code": course.code,
            "name": course.name,
            "has_topic_data": False,
            "small_data_mode": overall["small_data_mode"],
            "note": "No topic-level marks recorded; showing subject-level summary only.",
            "subject_summary": {
                "average_mark": overall["average_mark"],
                "failure_rate": overall["failure_rate"],
                "record_count": overall["record_count"],
                "student_count": overall["student_count"],
            },
            "topics": [],
            "weak_topics": [],
        }

    weak_only = [t for t in topic_items if t["is_weak"]]

    from app.models import Lesson  # local import to avoid circularity

    lesson_rows = (
        db.query(Lesson.topic_id)
        .filter(Lesson.course_id == course.id, Lesson.topic_id.isnot(None))
        .all()
    )
    lesson_counts: dict[int, int] = {}
    for (tid,) in lesson_rows:
        lesson_counts[int(tid)] = lesson_counts.get(int(tid), 0) + 1

    for t in topic_items:
        t["lesson_count"] = lesson_counts.get(t["topic_id"], 0)

    metrics_by_id = {t["topic_id"]: t for t in topic_items}
    syllabus_topics = []
    for t_obj in topics_by_id.values():
        m = metrics_by_id.get(t_obj.id)
        syllabus_topics.append(
            {
                "topic_id": t_obj.id,
                "name": t_obj.name,
                "order": t_obj.order,
                "record_count": m["record_count"] if m else 0,
                "average_mark": m["average_mark"] if m else None,
                "failure_rate": m["failure_rate"] if m else None,
                "is_weak": m["is_weak"] if m else False,
                "lesson_count": lesson_counts.get(t_obj.id, 0),
            }
        )

    return {
        "course_id": course.id,
        "code": course.code,
        "name": course.name,
        "has_topic_data": True,
        "small_data_mode": overall["small_data_mode"],
        "note": None,
        "subject_summary": {
            "average_mark": overall["average_mark"],
            "failure_rate": overall["failure_rate"],
            "record_count": overall["record_count"],
            "student_count": overall["student_count"],
        },
        "topics": topic_items,
        "weak_topics": weak_only,
        "syllabus_topics": syllabus_topics,
    }
