"""Step 2 tests: authentication, CSV validation, column mapping, and anonymisation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.database import Base, get_db
from app.main import app as fastapi_app
from app.models import AuditLog, Course, Mark, Student, Topic, User
from app.services.security import hash_password

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture()
def client_and_db(tmp_path: Path):
    db_file = tmp_path / "test_step2.db"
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
        student_u = User(
            role="student",
            email="student@eduinsight.edu",
            password_hash=hash_password("pass-stu"),
            anon_id="dummy-anon",
        )
        db.add_all([staff_a, staff_b, student_u])
        db.commit()

        client = TestClient(fastapi_app)
        yield client, db
    finally:
        db.close()
        fastapi_app.dependency_overrides.clear()
        engine.dispose()


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_auth_login_and_role_guards(client_and_db) -> None:
    client, _db = client_and_db

    bad = client.post(
        "/auth/login",
        json={"email": "staff_a@eduinsight.edu", "password": "wrong"},
    )
    assert bad.status_code == 401

    token = _login(client, "staff_a@eduinsight.edu", "pass-a")
    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["role"] == "staff"

    # Student cannot upload marks
    stu_token = _login(client, "student@eduinsight.edu", "pass-stu")
    upload_resp = client.post(
        "/upload/marks",
        headers={"Authorization": f"Bearer {stu_token}"},
        files={"file": ("marks.csv", b"student,course,topic,score\nS1,C1,T1,80\n", "text/csv")},
    )
    assert upload_resp.status_code == 403


def test_upload_with_custom_mapping_anonymises_ids_and_audits(client_and_db) -> None:
    client, db = client_and_db
    token = _login(client, "staff_a@eduinsight.edu", "pass-a")

    csv_body = (
        "stu_no,subj_code,subj_name,term,module,quiz,mark,out_of,att_pct\n"
        "RAW-99101,CS200,Algorithms,2026-S1,Graphs,Quiz 1,42,100,80\n"
        "RAW-99102,CS200,Algorithms,2026-S1,Graphs,Quiz 1,88,100,95\n"
    ).encode("utf-8")

    mapping = json.dumps(
        {
            "student": "stu_no",
            "course": "subj_code",
            "course_name": "subj_name",
            "semester": "term",
            "topic": "module",
            "assessment": "quiz",
            "score": "mark",
            "max_score": "out_of",
            "attendance": "att_pct",
        }
    )

    resp = client.post(
        "/upload/marks",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("custom_marks.csv", csv_body, "text/csv")},
        data={"mapping": mapping},
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["marks_inserted"] == 2
    assert payload["students_anonymised"] == 2
    assert payload["course_codes"] == ["CS200"]

    # Confirm raw IDs never exist in DB or audit logs
    students = db.query(Student).all()
    assert len(students) == 2
    for stu in students:
        assert "RAW-99101" not in stu.anon_id
        assert "RAW-99102" not in stu.anon_id
        assert len(stu.anon_id) == 64

    audits = db.query(AuditLog).filter(AuditLog.action == "upload_marks").all()
    assert len(audits) == 1
    assert "RAW-99101" not in (audits[0].details or "")
    assert db.query(Topic).count() == 1
    assert db.query(Mark).count() == 2


def test_upload_validation_rejects_invalid_csv_cleanly(client_and_db) -> None:
    client, db = client_and_db
    token = _login(client, "staff_a@eduinsight.edu", "pass-a")

    # Missing required columns
    bad_headers = client.post(
        "/upload/marks",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("bad.csv", b"name,grade\nAlice,90\n", "text/csv")},
    )
    assert bad_headers.status_code == 400
    errors = bad_headers.json()["detail"]["errors"]
    assert any("student" in e for e in errors)
    assert any("course" in e for e in errors)
    assert any("score" in e for e in errors)

    # Row-level errors: non-numeric score, score > max_score, missing topic & assessment
    bad_rows = (
        "student,course,topic,assessment,score,max_score\n"
        "RAW-1,CS101,,,abc,100\n"
        "RAW-2,CS101,Sorting,Quiz 1,120,100\n"
    ).encode("utf-8")
    bad_row_resp = client.post(
        "/upload/marks",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("bad_rows.csv", bad_rows, "text/csv")},
    )
    assert bad_row_resp.status_code == 400
    row_errors = bad_row_resp.json()["detail"]["errors"]
    assert len(row_errors) >= 3
    # Never echo raw student IDs in validation errors
    assert all("RAW-1" not in err and "RAW-2" not in err for err in row_errors)
    # Zero partial writes
    assert db.query(Course).count() == 0
    assert db.query(Mark).count() == 0


def test_staff_cannot_upload_to_another_staff_course(client_and_db) -> None:
    client, _db = client_and_db
    token_a = _login(client, "staff_a@eduinsight.edu", "pass-a")
    token_b = _login(client, "staff_b@eduinsight.edu", "pass-b")

    csv_body = b"student,course,topic,score\nS1,CS101,Arrays,80\n"
    r1 = client.post(
        "/upload/marks",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("a.csv", csv_body, "text/csv")},
    )
    assert r1.status_code == 200

    r2 = client.post(
        "/upload/marks",
        headers={"Authorization": f"Bearer {token_b}"},
        files={"file": ("b.csv", csv_body, "text/csv")},
    )
    assert r2.status_code == 403


def test_upload_full_demo_csv(client_and_db) -> None:
    client, db = client_and_db
    token = _login(client, "staff_a@eduinsight.edu", "pass-a")
    demo_csv = DATA_DIR / "demo_marks.csv"
    assert demo_csv.exists()

    with demo_csv.open("rb") as fh:
        resp = client.post(
            "/upload/marks",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("demo_marks.csv", fh.read(), "text/csv")},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["courses_processed"] == 3
    assert data["students_anonymised"] == 450
    assert data["marks_inserted"] == 4050
    assert db.query(Mark).count() == 4050
