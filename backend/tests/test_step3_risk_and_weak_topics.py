"""Step 3 tests: subject risk ranking, weak topics, small data rule, and scoping."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.database import Base, get_db
from app.main import app as fastapi_app
from app.models import AuditLog, User
from app.services.security import hash_password

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture()
def client_and_db(tmp_path: Path):
    db_file = tmp_path / "test_step3.db"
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
    db: Session = TestingSessionLocal()
    try:
        staff_a = User(
            role="staff",
            email="staff_a@eduinsight.edu",
            password_hash=hash_password("pass-a"),
        )
        staff_b = User(
            role="staff",
            email="staff_b@eduinsight.edu",
            password_hash=hash_password("pass-b"),
        )
        db.add_all([staff_a, staff_b])
        db.commit()

        client = TestClient(fastapi_app)
        yield client, db
    finally:
        db.close()
        fastapi_app.dependency_overrides.clear()
        engine.dispose()


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_risk_ranking_and_weak_topics_on_demo_csv(client_and_db) -> None:
    client, db = client_and_db
    token_a = _login(client, "staff_a@eduinsight.edu", "pass-a")
    token_b = _login(client, "staff_b@eduinsight.edu", "pass-b")

    with (DATA_DIR / "demo_marks.csv").open("rb") as fh:
        up = client.post(
            "/upload/marks",
            headers={"Authorization": f"Bearer {token_a}"},
            files={"file": ("demo_marks.csv", fh.read(), "text/csv")},
        )
    assert up.status_code == 200

    ranked_resp = client.get("/courses", headers={"Authorization": f"Bearer {token_a}"})
    assert ranked_resp.status_code == 200
    courses = ranked_resp.json()["courses"]
    assert len(courses) == 3
    assert [c["code"] for c in courses] == ["DB202", "CS101", "SE301"]
    assert courses[0]["risk_rank"] == 1
    assert courses[0]["small_data_mode"] is False
    assert courses[0]["ml_predicted_at_risk_rate"] is not None
    assert courses[0]["trend_direction"] == "declining"
    assert courses[2]["trend_direction"] == "improving"

    # Content quality checks: DB202 outdated (no NoSQL), CS101 needs_update, SE301 up_to_date
    assert courses[0]["content_quality"]["status"] == "outdated"
    assert courses[0]["content_quality"]["is_up_to_date"] is False
    missing_names = {m["topic"] for m in courses[0]["content_quality"]["missing_topics"]}
    assert "NoSQL & Document Databases" in missing_names
    assert courses[1]["content_quality"]["status"] == "needs_update"
    assert courses[2]["content_quality"]["status"] == "up_to_date"
    assert courses[2]["content_quality"]["is_up_to_date"] is True

    db202_id = courses[0]["course_id"]
    risk_detail = client.get(
        f"/courses/{db202_id}/risk",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert risk_detail.status_code == 200
    assert len(risk_detail.json()["semester_stats"]) == 3

    weak_resp = client.get(
        f"/courses/{db202_id}/topics/weak",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert weak_resp.status_code == 200
    weak_data = weak_resp.json()
    assert weak_data["has_topic_data"] is True
    weak_names = {t["name"] for t in weak_data["weak_topics"]}
    assert "Query Optimization & Indexing" in weak_names
    assert "Transactions & Concurrency Control" in weak_names

    # Staff B sees only their own courses (none) and cannot read Staff A's course
    b_courses = client.get("/courses", headers={"Authorization": f"Bearer {token_b}"})
    assert b_courses.status_code == 200
    assert b_courses.json()["courses"] == []
    forbidden = client.get(
        f"/courses/{db202_id}/risk",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert forbidden.status_code == 403

    # Audit log entries recorded
    actions = {a.action for a in db.query(AuditLog).all()}
    assert {"upload_marks", "view_courses_risk_ranking", "view_course_risk", "view_weak_topics"}.issubset(
        actions
    )


def test_small_data_rule_skips_ml_and_assessment_only_skips_topics(client_and_db) -> None:
    client, _db = client_and_db
    token = _login(client, "staff_a@eduinsight.edu", "pass-a")

    # Small dataset (< 30 records)
    with (DATA_DIR / "demo_small_course.csv").open("rb") as fh:
        up_small = client.post(
            "/upload/marks",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("demo_small_course.csv", fh.read(), "text/csv")},
        )
    assert up_small.status_code == 200

    # Assessment-only dataset (no topic column)
    no_topic_csv = (
        "student,course,assessment,score\n"
        "S1,MATH101,Midterm,35\n"
        "S2,MATH101,Midterm,75\n"
    ).encode("utf-8")
    up_no_topic = client.post(
        "/upload/marks",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("no_topic.csv", no_topic_csv, "text/csv")},
    )
    assert up_no_topic.status_code == 200

    courses = client.get("/courses", headers={"Authorization": f"Bearer {token}"}).json()["courses"]
    by_code = {c["code"]: c for c in courses}

    ml105 = by_code["ML105"]
    assert ml105["record_count"] == 15
    assert ml105["small_data_mode"] is True
    assert ml105["ml_predicted_at_risk_rate"] is None

    math101 = by_code["MATH101"]
    weak_math = client.get(
        f"/courses/{math101['course_id']}/topics/weak",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert weak_math.status_code == 200
    assert weak_math.json()["has_topic_data"] is False
    assert weak_math.json()["topics"] == []
    assert weak_math.json()["subject_summary"]["failure_rate"] == 50.0
