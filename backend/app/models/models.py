"""SQLAlchemy ORM models for EduInsight AI (SQLite & MySQL compatible)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Staff (lecturer/HOD) or student account."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # Only populated for student accounts; stores hashed student ID, never raw ID.
    anon_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True, nullable=True)

    courses: Mapped[list["Course"]] = relationship("Course", back_populates="staff")


class Course(Base):
    """Academic subject/course."""

    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    semester: Mapped[str] = mapped_column(String(32), nullable=False)
    staff_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)

    staff: Mapped["User | None"] = relationship("User", back_populates="courses")
    topics: Mapped[list["Topic"]] = relationship(
        "Topic", back_populates="course", cascade="all, delete-orphan"
    )
    students: Mapped[list["Student"]] = relationship(
        "Student", back_populates="course", cascade="all, delete-orphan"
    )
    marks: Mapped[list["Mark"]] = relationship(
        "Mark", back_populates="course", cascade="all, delete-orphan"
    )
    attendance_records: Mapped[list["Attendance"]] = relationship(
        "Attendance", back_populates="course", cascade="all, delete-orphan"
    )
    lessons: Mapped[list["Lesson"]] = relationship(
        "Lesson", back_populates="course", cascade="all, delete-orphan"
    )
    recommendations: Mapped[list["Recommendation"]] = relationship(
        "Recommendation", back_populates="course", cascade="all, delete-orphan"
    )


class Topic(Base):
    """Syllabus topic within a course."""

    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("course_id", "name", name="uq_topic_course_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    course: Mapped["Course"] = relationship("Course", back_populates="topics")
    marks: Mapped[list["Mark"]] = relationship("Mark", back_populates="topic")
    lessons: Mapped[list["Lesson"]] = relationship("Lesson", back_populates="topic")
    recommendations: Mapped[list["Recommendation"]] = relationship(
        "Recommendation", back_populates="topic"
    )


class Student(Base):
    """Anonymised student enrolment record scoped to a course."""

    __tablename__ = "students"
    __table_args__ = (UniqueConstraint("anon_id", "course_id", name="uq_student_anon_course"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    anon_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id"), nullable=False, index=True)

    course: Mapped["Course"] = relationship("Course", back_populates="students")
    marks: Mapped[list["Mark"]] = relationship(
        "Mark", back_populates="student", cascade="all, delete-orphan"
    )
    attendance_records: Mapped[list["Attendance"]] = relationship(
        "Attendance", back_populates="student", cascade="all, delete-orphan"
    )


class Mark(Base):
    """Assessment score for an anonymised student."""

    __tablename__ = "marks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    topic_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("topics.id"), nullable=True, index=True)
    assessment: Mapped[str] = mapped_column(String(255), nullable=False)
    semester: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)

    student: Mapped["Student"] = relationship("Student", back_populates="marks")
    course: Mapped["Course"] = relationship("Course", back_populates="marks")
    topic: Mapped["Topic | None"] = relationship("Topic", back_populates="marks")


class Attendance(Base):
    """Attendance percentage per anonymised student in a course."""

    __tablename__ = "attendance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    percent: Mapped[float] = mapped_column(Float, nullable=False)

    student: Mapped["Student"] = relationship("Student", back_populates="attendance_records")
    course: Mapped["Course"] = relationship("Course", back_populates="attendance_records")


class Lesson(Base):
    """Cached lesson analysis produced by EDU AI Sense."""

    __tablename__ = "lessons"
    __table_args__ = (UniqueConstraint("course_id", "url_hash", name="uq_lesson_course_url_hash"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    topic_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("topics.id"), nullable=True, index=True)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    research_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    course: Mapped["Course"] = relationship("Course", back_populates="lessons")
    topic: Mapped["Topic | None"] = relationship("Topic", back_populates="lessons")


class Recommendation(Base):
    """AI or rule-based curriculum recommendation requiring staff review."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey("courses.id"), nullable=False, index=True)
    topic_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("topics.id"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="suggested")
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)

    course: Mapped["Course"] = relationship("Course", back_populates="recommendations")
    topic: Mapped["Topic | None"] = relationship("Topic", back_populates="recommendations")


class AuditLog(Base):
    """Audit trail for every marks upload and every view of student data."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(255), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class LessonAnalysisEvent(Base):
    """Tracks every lesson analysis run and classifies fake, abandoned, useless, or valid content."""

    __tablename__ = "lesson_analysis_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("courses.id"), nullable=True, index=True)
    course_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="extension")
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="rule_based_fallback")
    classification: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    matched_topic: Mapped[str] = mapped_column(String(255), nullable=False, default="Topic not confirmed")
    topic_confirmed: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_fake: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    is_abandoned: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    is_useless: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    supabase_synced: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
