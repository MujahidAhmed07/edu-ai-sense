"""Step 7 tests: /lesson/analyze, Nebius + research, confidence < 0.6 rule, and URL caching."""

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
from app.models import Lesson, User
from app.services.security import hash_password

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture()
def client_and_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_step7.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(settings, "AI_PROVIDER", "nebius")
    monkeypatch.setattr(settings, "NEBIUS_API_KEY", "")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")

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
        login_resp = client.post(
            "/auth/login",
            json={"email": "staff@eduinsight.edu", "password": "staff1234"},
        )
        token = login_resp.json()["access_token"]
        with (DATA_DIR / "demo_marks.csv").open("rb") as fh:
            client.post(
                "/upload/marks",
                headers={"Authorization": f"Bearer {token}"},
                files={"file": ("demo_marks.csv", fh.read(), "text/csv")},
            )
        yield client, db
    finally:
        db.close()
        fastapi_app.dependency_overrides.clear()
        engine.dispose()


def test_lesson_analyze_matches_topic_caches_by_url_and_notes_weak_topic(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, db = client_and_db

    courses_resp = client.get("/lesson/courses")
    assert courses_resp.status_code == 200
    db202 = next(c for c in courses_resp.json()["courses"] if c["code"] == "DB202")

    verified_url = "https://en.wikipedia.org/wiki/Query_optimization"
    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [
            {
                "query": "Query Optimization & Indexing",
                "title": "Query optimization",
                "snippet": "Database query optimizer evaluates execution plans.",
                "url": verified_url,
            }
        ],
    )

    payload = {
        "course_id": db202["id"],
        "url": "http://127.0.0.1:5500/demo_lesson.html",
        "title": "Query Optimization & Indexing",
        "text": (
            "Query optimization and indexing help relational databases choose low-cost execution plans. "
            "B-Tree indexing speeds up lookup and range scans while EXPLAIN ANALYZE inspects query optimization."
        ),
    }

    first = client.post("/lesson/analyze", json=payload)
    assert first.status_code == 200, first.text
    d1 = first.json()
    assert d1["cached"] is False
    assert d1["topic_confirmed"] is True
    assert d1["matched_topic"] == "Query Optimization & Indexing"
    assert d1["confidence"] >= 0.6
    assert d1["weak_topic_note"] is not None
    assert "Query Optimization & Indexing" in d1["weak_topic_note"]
    assert any(s["url"] == verified_url for s in d1["sources"])

    # Second call for the same URL hits URL-hash cache
    second = client.post("/lesson/analyze", json=payload)
    assert second.status_code == 200
    d2 = second.json()
    assert d2["cached"] is True
    assert d2["matched_topic"] == "Query Optimization & Indexing"
    assert db.query(Lesson).count() == 1

    # GET /lesson/list returns the analyzed lesson for the Lessons & Topics UI
    listed = client.get(f"/lesson/list?course_id={db202['id']}")
    assert listed.status_code == 200
    lessons = listed.json()["lessons"]
    assert len(lessons) == 1
    assert lessons[0]["matched_topic"] == "Query Optimization & Indexing"

    # Topic weak-area payload reflects lesson_count = 1
    staff_token = client.post(
        "/auth/login",
        json={"email": "staff@eduinsight.edu", "password": "staff1234"},
    ).json()["access_token"]
    weak_topics = client.get(
        f"/courses/{db202['id']}/topics/weak",
        headers={"Authorization": f"Bearer {staff_token}"},
    ).json()
    matched_row = next(
        t for t in weak_topics["syllabus_topics"] if t["name"] == "Query Optimization & Indexing"
    )
    assert matched_row["lesson_count"] == 1


def test_low_confidence_returns_topic_not_confirmed_and_nebius_enforces_topic_list(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _db = client_and_db
    db202 = next(c for c in client.get("/lesson/courses").json()["courses"] if c["code"] == "DB202")

    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [],
    )

    unrelated = client.post(
        "/lesson/analyze",
        json={
            "course_id": db202["id"],
            "url": "http://127.0.0.1:5500/unrelated.html",
            "title": "Marine Biology Field Notes",
            "text": "Coral reef biodiversity depends on water temperature, salinity, and seasonal currents across ocean basins.",
        },
    )
    assert unrelated.status_code == 200
    u_data = unrelated.json()
    assert u_data["topic_confirmed"] is False
    assert u_data["confidence"] < 0.6
    assert u_data["matched_topic"] == "Topic not confirmed"

    # Nebius returning a topic outside DB202's topic list must not be accepted as confirmed
    monkeypatch.setattr(settings, "NEBIUS_API_KEY", "test-key")
    monkeypatch.setattr(
        "app.services.lesson_analyzer.call_nebius_chat",
        lambda _s, _u: json.dumps(
            {
                "summary": ["Covers quantum computing gates."],
                "matched_topic": "Quantum Entanglement",
                "confidence": 0.92,
                "research_notes": ["Not in DB202 syllabus."],
                "verified_source_urls": ["https://fake.example.com/nope"],
            }
        ),
    )
    nebius_resp = client.post(
        "/lesson/analyze",
        json={
            "course_id": db202["id"],
            "url": "http://127.0.0.1:5500/quantum.html",
            "title": "Quantum Gates",
            "text": "Quantum gates manipulate qubits using unitary matrices across quantum circuits.",
        },
    )
    assert nebius_resp.status_code == 200
    n_data = nebius_resp.json()
    assert n_data["topic_confirmed"] is False
    assert n_data["matched_topic"] == "Topic not confirmed"
    assert n_data["sources"] == []


def test_openrouter_upgrades_fallback_cache_and_returns_content_check(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _db = client_and_db
    db202 = next(c for c in client.get("/lesson/courses").json()["courses"] if c["code"] == "DB202")

    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [],
    )
    payload = {
        "course_id": db202["id"],
        "url": "http://127.0.0.1:5500/indexing_upgrade.html",
        "title": "Query Optimization & Indexing",
        "text": "B-Tree indexes speed up SQL query lookups and query optimization plans.",
    }
    fallback_res = client.post("/lesson/analyze", json=payload).json()
    assert fallback_res["mode"] == "rule_based_fallback"

    # Now enable OpenRouter; calling the same URL upgrades the fallback cache automatically
    monkeypatch.setattr(settings, "AI_PROVIDER", "openrouter")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "sk-or-test-key")
    monkeypatch.setattr(
        "app.services.lesson_analyzer.call_nebius_chat",
        lambda _s, _u: json.dumps(
            {
                "summary": ["Explains B-Tree indexes and execution plans."],
                "matched_topic": "Query Optimization & Indexing",
                "confidence": 0.91,
                "content_check": {
                    "status": "needs_update",
                    "verdict": "Covers classic B-Tree indexing; add EXPLAIN ANALYZE exercises.",
                },
                "research_notes": ["Query optimization pairs statistics with index selectivity."],
                "verified_source_urls": [],
            }
        ),
    )

    or_res = client.post("/lesson/analyze", json=payload)
    assert or_res.status_code == 200
    data = or_res.json()
    assert data["cached"] is False
    assert data["mode"] == "openrouter"
    assert data["content_check"]["status"] == "needs_update"
    assert "EXPLAIN ANALYZE" in data["content_check"]["verdict"]


def test_extension_zip_download_endpoint(client_and_db) -> None:
    import io
    import zipfile

    client, _db = client_and_db
    resp = client.get("/extension/download")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    names = set(zf.namelist())
    assert {"manifest.json", "content.js", "background.js", "sidepanel/sidepanel.js"}.issubset(
        names
    )


def test_lesson_analyze_autodetects_course_and_topic_without_course_id(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _db = client_and_db
    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [],
    )
    monkeypatch.setattr(settings, "AI_PROVIDER", "openrouter")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "sk-or-auto")
    monkeypatch.setattr(
        "app.services.lesson_analyzer.call_nebius_chat",
        lambda _s, _u: json.dumps(
            {
                "matched_course_code": "DB202",
                "matched_topic": "Query Optimization & Indexing",
                "confidence": 0.93,
                "summary": ["Explains B-Tree index scans and query plans."],
                "content_check": {
                    "status": "up_to_date",
                    "verdict": "Strong coverage of relational indexing.",
                },
                "research_notes": ["Connects B-Trees with optimizer cost estimation."],
                "verified_source_urls": [],
            }
        ),
    )

    resp = client.post(
        "/lesson/analyze",
        json={
            "url": "http://127.0.0.1:5500/demo_lesson.html",
            "title": "Query Optimization & Indexing",
            "text": "Relational databases use B-Tree indexes and EXPLAIN ANALYZE for query optimization.",
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["course_code"] == "DB202"
    assert data["matched_topic"] == "Query Optimization & Indexing"
    assert data["topic_confirmed"] is True
    assert data["mode"] == "openrouter"
    assert data["weak_topic_note"] is not None


def test_junk_lorem_ipsum_triggers_red_alert(client_and_db, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _db = client_and_db
    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [],
    )
    resp = client.post(
        "/lesson/analyze",
        json={
            "url": "http://127.0.0.1:5500/demo_lesson.html#junk",
            "title": "Query Optimization & Indexing",
            "text": (
                "Query optimization uses B-Tree indexes. Appendix: Lorem ipsum dolor sit amet, "
                "consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore."
            ),
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["junk_alert"] is not None
    assert data["junk_alert"]["detected"] is True
    assert data["junk_alert"]["severity"] == "critical"
    assert "lorem ipsum" in data["junk_alert"]["snippets"]
    assert data["content_check"]["status"] == "outdated"


def test_demo_lesson_page_served_live(client_and_db) -> None:
    client, _db = client_and_db
    resp = client.get("/demo-lesson")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "Meridian University" in resp.text


def test_lesson_analytics_tracks_fake_useless_valid_and_supabase_sync(
    client_and_db, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client, _db = client_and_db
    monkeypatch.setattr("app.routers.settings.ENV_PATH", tmp_path / ".env")
    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [],
    )
    pushed_rows: list[dict] = []

    def fake_push(payload: dict) -> bool:
        pushed_rows.append(payload)
        return True

    monkeypatch.setattr("app.services.lesson_analyzer.push_event_to_supabase", fake_push)

    # 1. Valid analysis
    client.post(
        "/lesson/analyze",
        json={
            "course_id": 1,
            "url": "http://127.0.0.1:5500/valid.html",
            "title": "Query Optimization & Indexing",
            "text": "Query optimization uses B-Tree indexing and EXPLAIN ANALYZE to reduce query latency.",
        },
    )
    # 2. Fake / Lorem ipsum analysis
    client.post(
        "/lesson/analyze",
        json={
            "url": "http://127.0.0.1:5500/fake.html",
            "title": "Fake Lesson",
            "text": "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt.",
        },
    )
    # 3. Useless / unmatched analysis
    client.post(
        "/lesson/analyze",
        json={
            "course_id": 1,
            "url": "http://127.0.0.1:5500/useless.html",
            "title": "Cooking Blog",
            "text": "Fresh tomatoes, basil, garlic, and olive oil simmered slowly make a delicious pasta sauce.",
        },
    )

    analytics = client.get("/lesson/analytics")
    assert analytics.status_code == 200
    a = analytics.json()
    assert a["total_analyses"] == 3
    assert a["valid_count"] == 1
    assert a["fake_count"] == 1
    assert a["useless_count"] == 1
    assert len(pushed_rows) == 3
    assert all(ev["supabase_synced"] is True for ev in a["recent_events"])

    # Supabase settings endpoint masks key
    tok = client.post(
        "/auth/login",
        json={"email": "staff@eduinsight.edu", "password": "staff1234"},
    ).json()["access_token"]
    saved = client.put(
        "/settings/supabase",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "supabase_url": "https://mluzsldwktyyfyeaxhrt.supabase.co",
            "supabase_key": "sb_secret_test_12345678",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["configured"] is True
    assert "sb_secret_test_12345678" not in json.dumps(saved.json())

    # Live Supabase read-back overrides local counts when reachable
    monkeypatch.setattr(
        "app.services.lesson_analyzer.fetch_events_from_supabase",
        lambda limit=200: [
            {
                "id": 99,
                "course_id": 1,
                "course_code": "DB202",
                "title": "Remote Supabase Lesson",
                "source": "extension",
                "mode": "openrouter",
                "classification": "abandoned",
                "matched_topic": "Query Optimization & Indexing",
                "confidence": 0.88,
                "reason": "Outdated syllabus detected.",
                "created_at": "2026-12-19T00:00:00Z",
            }
        ],
    )
    live_a = client.get("/lesson/analytics").json()
    assert live_a["total_analyses"] == 1
    assert live_a["abandoned_count"] == 1
    assert live_a["recent_events"][0]["title"] == "Remote Supabase Lesson"


def test_teacher_audit_sections_returned_for_lesson(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _db = client_and_db
    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [],
    )
    monkeypatch.setattr(
        "app.services.lesson_analyzer.push_event_to_supabase",
        lambda event_payload: False,
    )

    resp = client.post(
        "/lesson/analyze",
        json={
            "url": "http://127.0.0.1:5500/demo_lesson.html",
            "title": "Query Optimization & Indexing",
            "text": (
                "Query Optimization & Indexing uses B-Tree indexes and execution plans. "
                "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor."
            ),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["course_code"] == "DB202"
    audit = data.get("teacher_audit")
    assert audit is not None
    assert isinstance(audit["unused_content"], list)
    assert isinstance(audit["needs_improvement"], list)
    assert isinstance(audit["outdated_content"], list)
    assert any("NoSQL" in item for item in audit["outdated_content"])
    assert any("placeholder" in item.lower() or "lorem" in item.lower() for item in audit["unused_content"])
    assert len(audit["needs_improvement"]) >= 1
    agent_update = data.get("agent_update")
    assert agent_update is not None
    assert agent_update["needs_update"] is True
    assert agent_update["priority"] == "high"
    assert len(agent_update["remove_snippets"]) >= 1
    assert len(agent_update["additions"]) >= 1


def test_analyze_works_on_short_and_non_cs_content(
    client_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _db = client_and_db
    monkeypatch.setattr(
        "app.services.lesson_analyzer.search_reference_sources",
        lambda queries, limit_per_query=2: [
            {
                "query": queries[0] if queries else "music",
                "title": "Rhythm",
                "snippet": "Rhythm is the timed pattern of sounds and silences in music.",
                "url": "https://en.wikipedia.org/wiki/Rhythm",
            }
        ],
    )
    monkeypatch.setattr(
        "app.services.lesson_analyzer.push_event_to_supabase",
        lambda event_payload: False,
    )

    # Short snippet (<30 chars) should still analyze without 422 validation error
    short_resp = client.post(
        "/lesson/analyze",
        json={
            "url": "https://example.org/short-note",
            "title": "Quick Note",
            "text": "SQL joins combine rows.",
        },
    )
    assert short_resp.status_code == 200
    assert len(short_resp.json()["summary"]) >= 1

    # Normal English words containing 'y' like 'rhythms' + URLs must not false-trigger Red Alert
    music_resp = client.post(
        "/lesson/analyze",
        json={
            "url": "https://en.wikipedia.org/wiki/Rhythm",
            "title": "Musical Rhythms & Meter",
            "text": (
                "Musical rhythms organize beats and tempo across measures. "
                "See reference https://en.wikipedia.org/wiki/Poly_rhythms_example_longpath for details."
            ),
        },
    )
    assert music_resp.status_code == 200
    music_data = music_resp.json()
    assert music_data["junk_alert"] is None
    assert music_data["matched_topic"] == "Topic not confirmed"
    assert len(music_data["sources"]) == 1
