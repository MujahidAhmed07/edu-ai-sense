"""CSV upload parsing, validation, column mapping, anonymisation, and persistence."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.models import Attendance, Course, Mark, Student, Topic, User
from app.services.audit import record_audit
from app.services.security import hash_student_id

DEFAULT_ALIASES: dict[str, tuple[str, ...]] = {
    "student": ("student", "student_id", "anon_id"),
    "course": ("course", "course_code", "subject"),
    "course_name": ("course_name", "subject_name", "title"),
    "semester": ("semester", "term"),
    "topic": ("topic", "topic_name", "module"),
    "assessment": ("assessment", "assessment_name", "exam"),
    "score": ("score", "mark", "marks"),
    "max_score": ("max_score", "max_marks", "out_of"),
    "attendance": ("attendance", "attendance_percent", "attendance_pct"),
}

MAX_REPORTED_ERRORS = 25


class CSVValidationError(Exception):
    """Raised when uploaded CSV fails structure or row-level validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


class CourseOwnershipError(Exception):
    """Raised when a staff member attempts to upload marks to another staff member's course."""


@dataclass
class _ParsedRow:
    anon_id: str
    course_code: str
    course_name: str
    semester: str
    topic_name: str | None
    assessment: str
    score: float
    max_score: float
    attendance_percent: float | None


def _resolve_column_mapping(
    columns: list[str],
    user_mapping: dict[str, str] | None,
) -> tuple[dict[str, str], list[str]]:
    """Resolve logical field names to CSV column names and report missing/invalid mappings."""
    errors: list[str] = []
    col_set = set(columns)
    lower_lookup = {col.strip().lower(): col for col in columns}
    resolved: dict[str, str] = {}
    user_mapping = user_mapping or {}

    for logical, aliases in DEFAULT_ALIASES.items():
        explicit = user_mapping.get(logical)
        if explicit is not None and str(explicit).strip() != "":
            explicit_col = str(explicit).strip()
            if explicit_col in col_set:
                resolved[logical] = explicit_col
            elif explicit_col.lower() in lower_lookup:
                resolved[logical] = lower_lookup[explicit_col.lower()]
            else:
                errors.append(
                    f"Mapped column '{explicit_col}' for '{logical}' was not found in CSV headers."
                )
            continue

        # Fall back to standard header aliases when not explicitly mapped
        for alias in aliases:
            if alias in lower_lookup:
                resolved[logical] = lower_lookup[alias]
                break

    for required in ("student", "course", "score"):
        if required not in resolved:
            errors.append(f"Missing required column mapping for '{required}'.")

    if "topic" not in resolved and "assessment" not in resolved:
        errors.append(
            "Missing required column mapping: provide at least 'topic' or 'assessment'."
        )

    return resolved, errors


def _parse_finite_float(raw: str) -> float | None:
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val):
        return None
    return val


def process_marks_csv(
    db: Session,
    *,
    file_bytes: bytes,
    filename: str,
    current_user: User,
    mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Validate, anonymise, and persist marks from an uploaded CSV."""
    if not file_bytes or not file_bytes.strip():
        raise CSVValidationError(["Uploaded CSV file is empty."])

    try:
        text_stream = io.StringIO(file_bytes.decode("utf-8-sig"))
        df = pd.read_csv(text_stream, dtype=str, keep_default_na=False)
    except UnicodeDecodeError as exc:
        raise CSVValidationError(["CSV file must be UTF-8 encoded."]) from exc
    except Exception as exc:
        raise CSVValidationError([f"Could not parse CSV file: {exc}"]) from exc

    df.columns = [str(c).strip() for c in df.columns]
    if len(df.columns) == 0:
        raise CSVValidationError(["CSV file has no header columns."])
    if len(df) == 0:
        raise CSVValidationError(["CSV file contains headers but no data rows."])

    resolved, mapping_errors = _resolve_column_mapping(list(df.columns), mapping)
    if mapping_errors:
        raise CSVValidationError(mapping_errors)

    row_errors: list[str] = []
    parsed_rows: list[_ParsedRow] = []

    for idx, raw_row in df.iterrows():
        row_num = int(idx) + 2  # 1-based line number accounting for header row
        raw_student = str(raw_row[resolved["student"]]).strip()
        course_code = str(raw_row[resolved["course"]]).strip()
        course_name = (
            str(raw_row[resolved["course_name"]]).strip()
            if "course_name" in resolved
            else ""
        )
        semester = (
            str(raw_row[resolved["semester"]]).strip()
            if "semester" in resolved
            else ""
        ) or "2026-S1"
        topic_name = (
            str(raw_row[resolved["topic"]]).strip()
            if "topic" in resolved
            else ""
        ) or None
        assessment = (
            str(raw_row[resolved["assessment"]]).strip()
            if "assessment" in resolved
            else ""
        )

        # Never embed raw_student in any error string
        if not raw_student:
            row_errors.append(f"Row {row_num}: missing student identifier.")
        if not course_code:
            row_errors.append(f"Row {row_num}: missing course code.")
        if not topic_name and not assessment:
            row_errors.append(
                f"Row {row_num}: at least one of 'topic' or 'assessment' must be provided."
            )

        score_val = _parse_finite_float(str(raw_row[resolved["score"]]).strip())
        if score_val is None:
            row_errors.append(f"Row {row_num}: 'score' must be a valid number.")

        max_score_val = 100.0
        if "max_score" in resolved:
            raw_max = str(raw_row[resolved["max_score"]]).strip()
            if raw_max != "":
                parsed_max = _parse_finite_float(raw_max)
                if parsed_max is None or parsed_max <= 0:
                    row_errors.append(
                        f"Row {row_num}: 'max_score' must be a positive number."
                    )
                else:
                    max_score_val = parsed_max

        if score_val is not None:
            if score_val < 0:
                row_errors.append(f"Row {row_num}: 'score' cannot be negative.")
            elif score_val > max_score_val:
                row_errors.append(
                    f"Row {row_num}: 'score' ({score_val}) exceeds 'max_score' ({max_score_val})."
                )

        attendance_val: float | None = None
        if "attendance" in resolved:
            raw_att = str(raw_row[resolved["attendance"]]).strip()
            if raw_att != "":
                parsed_att = _parse_finite_float(raw_att)
                if parsed_att is None or parsed_att < 0 or parsed_att > 100:
                    row_errors.append(
                        f"Row {row_num}: 'attendance' must be between 0 and 100."
                    )
                else:
                    attendance_val = parsed_att

        if len(row_errors) >= MAX_REPORTED_ERRORS:
            break

        if not row_errors and score_val is not None:
            parsed_rows.append(
                _ParsedRow(
                    anon_id=hash_student_id(raw_student),
                    course_code=course_code,
                    course_name=course_name or course_code,
                    semester=semester,
                    topic_name=topic_name,
                    assessment=assessment or (topic_name or "Assessment"),
                    score=score_val,
                    max_score=max_score_val,
                    attendance_percent=attendance_val,
                )
            )

    if row_errors:
        raise CSVValidationError(row_errors)

    # Persist inside the caller's DB session transaction
    courses_by_code: dict[str, Course] = {}
    topics_created = 0
    students_created = 0
    marks_inserted = 0

    topic_cache: dict[tuple[int, str], Topic] = {}
    student_cache: dict[tuple[str, int], Student] = {}
    attendance_seen: set[tuple[int, int]] = set()

    for row in parsed_rows:
        course = courses_by_code.get(row.course_code)
        if course is None:
            course = db.query(Course).filter(Course.code == row.course_code).first()
            if course is None:
                course = Course(
                    code=row.course_code,
                    name=row.course_name,
                    semester=row.semester,
                    staff_id=current_user.id,
                )
                db.add(course)
                db.flush()
            else:
                if course.staff_id is not None and course.staff_id != current_user.id:
                    raise CourseOwnershipError(
                        f"Course '{row.course_code}' is assigned to another staff member."
                    )
                if course.staff_id is None:
                    course.staff_id = current_user.id
            courses_by_code[row.course_code] = course

        topic_id: int | None = None
        if row.topic_name:
            t_key = (course.id, row.topic_name)
            topic = topic_cache.get(t_key)
            if topic is None:
                topic = (
                    db.query(Topic)
                    .filter(Topic.course_id == course.id, Topic.name == row.topic_name)
                    .first()
                )
                if topic is None:
                    next_order = (
                        db.query(Topic).filter(Topic.course_id == course.id).count() + 1
                    )
                    topic = Topic(
                        course_id=course.id,
                        name=row.topic_name,
                        order=next_order,
                    )
                    db.add(topic)
                    db.flush()
                    topics_created += 1
                topic_cache[t_key] = topic
            topic_id = topic.id

        s_key = (row.anon_id, course.id)
        student = student_cache.get(s_key)
        if student is None:
            student = (
                db.query(Student)
                .filter(Student.anon_id == row.anon_id, Student.course_id == course.id)
                .first()
            )
            if student is None:
                student = Student(anon_id=row.anon_id, course_id=course.id)
                db.add(student)
                db.flush()
                students_created += 1
            student_cache[s_key] = student

        if row.attendance_percent is not None and (student.id, course.id) not in attendance_seen:
            existing_att = (
                db.query(Attendance)
                .filter(
                    Attendance.student_id == student.id,
                    Attendance.course_id == course.id,
                )
                .first()
            )
            if existing_att is None:
                db.add(
                    Attendance(
                        student_id=student.id,
                        course_id=course.id,
                        percent=row.attendance_percent,
                    )
                )
            else:
                existing_att.percent = row.attendance_percent
            attendance_seen.add((student.id, course.id))

        db.add(
            Mark(
                student_id=student.id,
                course_id=course.id,
                topic_id=topic_id,
                assessment=row.assessment,
                semester=row.semester,
                score=row.score,
                max_score=row.max_score,
            )
        )
        marks_inserted += 1

    record_audit(
        db,
        user_id=current_user.id,
        action="upload_marks",
        resource=filename,
        details={
            "courses_processed": sorted(courses_by_code.keys()),
            "students_created": students_created,
            "topics_created": topics_created,
            "marks_inserted": marks_inserted,
        },
    )
    db.commit()

    return {
        "status": "ok",
        "courses_processed": len(courses_by_code),
        "course_codes": sorted(courses_by_code.keys()),
        "students_anonymised": len(student_cache),
        "students_created": students_created,
        "topics_created": topics_created,
        "marks_inserted": marks_inserted,
    }
