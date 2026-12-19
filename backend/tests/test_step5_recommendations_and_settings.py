"""Step 5 tests: Nebius settings, live research, AI recommendations, evidence rule, and fallback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.config import settings
from app.database import Base, get_db
from app.main import app as fastapi_app
from app.models import Recommendation, User
from app.services.security import hash_password

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture()
def client_and_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_step5.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    # Prevent tests from modifying backend/.env on disk
    monkeypatch.setattr("app.routers.settings.ENV_PATH", tmp_path / ".env")
    monkeypatch.setattr(settings, "AI_PROVIDER", "nebius")
    monkeypatch.setattr(settings, "NEBIUS_API_KEY", "")
    monkeypatch.setattr(
        settings, "NEBIUS_BASE_URL", "https://api.tokenfactory.eu-south1.nebius.com/v1/"
    )
    monkeypatch.setattr(settings, "NEBIUS_MODEL", "zai-org/GLM-5.4")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openai/gpt-4o-mini")

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = override_get_db
    db: Session = TestingSessionLocal()
    try:
        staff = User(
            role="staff",
            email="staff@eduinsight.edu",
            password_hash=hash_password("staff1234"),
        )
        db.add(staff)
        db.commit()
        client = TestClient(fastapi_app)
        yield client, db
    finally:
        db.close()
        fastapi_app.dependency_overrides.clear()
        engine.dispose()


def _login_staff(client: TestClient) -> str:
    resp = client.post(
        "/auth/login", json={"email": "staff@eduinsight.edu", "password": "staff1234"}
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _upload_demo(client: TestClient, token: str) -> dict[str, int]:
    with (DATA_DIR / "demo_marks.csv").open("rb") as fh:
        up = client.post(
            "/upload/marks",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("demo_marks.csv", fh.read(), "text/csv")},
        )
    assert up.status_code == 200
    courses = client.get("/courses", headers={"Authorization": f"Bearer {token}"}).json()["courses"]
    return {c["code"]: c["course_id"] for c in courses}


def test_nebius_settings_masks_key_and_persists_to_env(client_and_db, tmp_path: Path) -> None:
    client, _db = client_and_db
    token = _login_staff(client)

    initial = client.get("/settings/nebius", headers={"Authorization": f"Bearer {token}"})
    assert initial.status_code == 200
    assert initial.json()["configured"] is False
    assert initial.json()["base_url"] == "https://api.tokenfactory.eu-south1.nebius.com/v1/"
    assert initial.json()["model"] == "zai-org/GLM-5.4"

    secret = "nb-secret-token-12345678"
    saved = client.put(
        "/settings/nebius",
        headers={"Authorization": f"Bearer {token}"},
        json={"nebius_api_key": secret},
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["configured"] is True
    assert secret not in json.dumps(body)
    assert body["api_key_masked"] == "nb-s••••5678"
    assert (tmp_path / ".env").exists()


def test_recommendations_fallback_without_api_key(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _db = client_and_db
    token = _login_staff(client)
    course_ids = _upload_demo(client, token)

    verified_ref = "https://en.wikipedia.org/wiki/NoSQL"
    monkeypatch.setattr(
        "app.services.recommendations.search_reference_sources",
        lambda queries, limit_per_query=1: [
            {
                "query": "NoSQL & Document Databases",
                "title": "NoSQL",
                "snippet": "Non-relational databases",
                "url": verified_ref,
            }
        ],
    )

    resp = client.post(
        f"/courses/{course_ids['DB202']}/recommendations/generate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["mode"] == "rule_based_fallback"
    recs = data["recommendations"]
    assert len(recs) >= 3
    assert all(r["evidence"].strip() for r in recs)
    assert any(r["type"] == "add" and "NoSQL" in r["text"] for r in recs)
    assert any(r["source_url"] == verified_ref for r in recs)


def test_nebius_mode_drops_unverified_urls_and_missing_evidence(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, db = client_and_db
    token = _login_staff(client)
    course_ids = _upload_demo(client, token)
    db202_id = course_ids["DB202"]

    # Pre-existing approved recommendation must be preserved across regeneration
    existing_approved = Recommendation(
        course_id=db202_id,
        topic_id=None,
        type="update",
        text="Keep approved action",
        evidence="Failure rate 24.1%",
        source_url=None,
        status="approved",
    )
    db.add(existing_approved)
    db.commit()

    monkeypatch.setattr(settings, "NEBIUS_API_KEY", "test-nebius-key")
    verified_url = "https://en.wikipedia.org/wiki/Query_optimization"
    monkeypatch.setattr(
        "app.services.recommendations.search_reference_sources",
        lambda queries, limit_per_query=1: [
            {
                "query": "Query Optimization & Indexing",
                "title": "Query optimization",
                "snippet": "Relational query optimization",
                "url": verified_url,
            }
        ],
    )

    fake_ai_payload = {
        "recommendations": [
            {
                "type": "fix",
                "topic_name": "Query Optimization & Indexing",
                "text": "Add visual B-tree index lab exercises.",
                "evidence": "Topic failure rate is above 60%.",
                "source_url": verified_url,
            },
            {
                "type": "add",
                "topic_name": None,
                "text": "Add NoSQL document modeling week.",
                "evidence": "DB202 syllabus lacks NoSQL coverage.",
                "source_url": "https://fake-hallucinated-url.example.com/nope",
            },
            {
                "type": "update",
                "topic_name": "Subqueries & Views",
                "text": "Drop me because I have no evidence",
                "evidence": "",
                "source_url": None,
            },
        ]
    }
    monkeypatch.setattr(
        "app.services.recommendations.call_nebius_chat",
        lambda _sys, _usr: f"```json\n{json.dumps(fake_ai_payload)}\n```",
    )

    resp = client.post(
        f"/courses/{db202_id}/recommendations/generate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["mode"] == "nebius"
    recs = data["recommendations"]

    # Approved item preserved + 2 valid AI items (the empty-evidence one was dropped)
    assert len(recs) == 3
    assert any(r["status"] == "approved" and r["text"] == "Keep approved action" for r in recs)

    fix_item = next(r for r in recs if r["type"] == "fix")
    assert fix_item["topic_name"] == "Query Optimization & Indexing"
    assert fix_item["source_url"] == verified_url

    add_item = next(r for r in recs if r["type"] == "add")
    # Hallucinated URL stripped cleanly
    assert add_item["source_url"] is None


def test_openrouter_settings_and_generation(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _db = client_and_db
    token = _login_staff(client)
    course_ids = _upload_demo(client, token)

    or_key = "sk-or-v1-test-openrouter-9876"
    saved = client.put(
        "/settings/ai",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "ai_provider": "openrouter",
            "openrouter_api_key": or_key,
            "openrouter_model": "openai/gpt-4o-mini",
        },
    )
    assert saved.status_code == 200
    s_data = saved.json()
    assert s_data["active_provider"] == "openrouter"
    assert s_data["active_configured"] is True
    assert s_data["openrouter"]["api_key_masked"] == "sk-o••••9876"
    assert or_key not in json.dumps(s_data)

    monkeypatch.setattr(
        "app.services.recommendations.search_reference_sources",
        lambda queries, limit_per_query=1: [],
    )
    monkeypatch.setattr(
        "app.services.recommendations.call_nebius_chat",
        lambda _sys, _usr: json.dumps(
            {
                "recommendations": [
                    {
                        "type": "add",
                        "topic_name": None,
                        "text": "Add NoSQL document modeling lab.",
                        "evidence": "Syllabus lacks NoSQL coverage.",
                        "source_url": None,
                    }
                ]
            }
        ),
    )

    resp = client.post(
        f"/courses/{course_ids['DB202']}/recommendations/generate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["mode"] == "openrouter"
