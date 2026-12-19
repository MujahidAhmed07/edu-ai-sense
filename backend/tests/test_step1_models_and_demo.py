"""Step 1 tests: health check, schema creation, student ID hashing, and demo data invariants."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND_DIR.parent / "data"
if str(DATA_DIR) not in sys.path:
    sys.path.insert(0, str(DATA_DIR))

from app.database import Base, get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
import app.models  # noqa: E402, F401
from app.services.security import hash_password, hash_student_id, verify_password  # noqa: E402
from generate_demo_data import COURSES_SPEC, generate_csv_files  # noqa: E402


def test_health_endpoint_with_isolated_db(tmp_path: Path) -> None:
    db_file = tmp_path / "test_step1.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(fastapi_app)
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

        tables = set(inspect(engine).get_table_names())
        expected = {
            "users",
            "courses",
            "topics",
            "students",
            "marks",
            "attendance",
            "lessons",
            "recommendations",
            "audit_logs",
        }
        assert expected.issubset(tables)
    finally:
        fastapi_app.dependency_overrides.clear()
        engine.dispose()


def test_security_hashing_never_returns_raw_values() -> None:
    raw_id = "STU1001"
    hashed_1 = hash_student_id(raw_id)
    hashed_2 = hash_student_id("  STU1001  ")
    assert hashed_1 == hashed_2
    assert raw_id not in hashed_1
    assert len(hashed_1) == 64

    pw_hash = hash_password("secret-pass")
    assert pw_hash != "secret-pass"
    assert verify_password("secret-pass", pw_hash) is True
    assert verify_password("wrong-pass", pw_hash) is False


def test_demo_data_generation_meets_spec(tmp_path: Path) -> None:
    outputs = generate_csv_files(output_dir=tmp_path, seed=42)
    marks_csv = outputs["demo_marks"]
    assert marks_csv.exists()

    with marks_csv.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    courses = {r["course_code"] for r in rows}
    assert courses == {"DB202", "CS101", "SE301"}

    for spec in COURSES_SPEC:
        assert 8 <= len(spec["topics"]) <= 12
        course_rows = [r for r in rows if r["course_code"] == spec["code"]]
        students_in_course = {r["student_id"] for r in course_rows}
        semesters_in_course = {r["semester"] for r in course_rows}
        assert len(students_in_course) == 150
        assert len(semesters_in_course) == 3

    # Verify outdated syllabus constraint: DB202 has no NoSQL topic
    db_topics = next(c["topics"] for c in COURSES_SPEC if c["code"] == "DB202")
    assert all("nosql" not in t.lower() for t in db_topics)
