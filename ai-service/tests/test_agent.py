from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Application, Base, CandidateProfile, Job, User

# In-memory SQLite test database mirroring the shared MySQL schema
test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _setup_test_db():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        user = User(
            id=1,
            name="Arjun",
            email="arjun@example.com",
            password_hash="hashed",
            preferred_language="en",
        )
        db.add(user)
        db.add(
            CandidateProfile(
                user_id=1,
                role="Flutter Developer",
                city="Trichy",
                skills="Flutter, Dart, REST API",
                experience="Fresher",
                shift="full-time",
                expected_salary=18000,
            )
        )
        db.add_all(
            [
                Job(
                    id=1,
                    title="Junior Flutter Developer",
                    company="Cauvery Tech Solutions",
                    role_keywords="flutter developer, mobile app",
                    city="Trichy",
                    required_skills="Flutter, Dart, REST API, Firebase",
                    min_experience="Fresher",
                    shift="full-time",
                    salary_min=15000,
                    salary_max=22000,
                    job_type="fresher",
                    description="Build cross-platform mobile apps in Trichy.",
                ),
                Job(
                    id=2,
                    title="Python Backend Developer",
                    company="Rockfort AI Labs",
                    role_keywords="python developer, fastapi, backend",
                    city="Trichy",
                    required_skills="Python, FastAPI, MySQL, SQL",
                    min_experience="1-2 years",
                    shift="full-time",
                    salary_min=20000,
                    salary_max=30000,
                    job_type="full-time",
                    description="Build Python FastAPI services in Trichy.",
                ),
            ]
        )
        db.commit()
    finally:
        db.close()


def _override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


def test_list_agent_tools():
    res = client.get("/api/ai/agent/tools")
    assert res.status_code == 200
    tools = set(res.json()["tools"])
    assert tools == {
        "search_jobs",
        "match_jobs",
        "get_job_details",
        "apply_to_jobs",
        "analyze_resume",
        "get_application_status",
        "update_candidate_profile",
    }


def test_agent_search_jobs_tanglish_end_to_end():
    _setup_test_db()
    app.dependency_overrides[get_db] = _override_get_db
    try:
        # Force deterministic NLP fallback so test doesn't depend on external Ollama process
        with patch(
            "app.services.qwen_service.httpx.AsyncClient",
            side_effect=RuntimeError("offline test"),
        ):
            res = client.post(
                "/api/ai/agent/chat",
                json={
                    "message": "Enakku Trichy-la Python developer job venum, 2 years experience irukku, 20000 salary full-time.",
                    "user_id": 1,
                },
            )
        assert res.status_code == 200
        data = res.json()
        assert data["intent"] in {"search_jobs", "JOB_SEARCH"}
        assert data["language"] == "Tanglish"
        assert data["tool_used"] == "search_jobs"
        assert data["tool_status"] == "SUCCESS"
        assert len(data["jobs"]) >= 1
        assert data["jobs"][0]["title"] == "Python Backend Developer"
        assert data["jobs"][0]["match_score"] > 0
    finally:
        app.dependency_overrides.clear()


def test_agent_apply_requires_explicit_confirmation_then_submits():
    _setup_test_db()
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with patch(
            "app.services.qwen_service.httpx.AsyncClient",
            side_effect=RuntimeError("offline test"),
        ):
            # Step 1: User asks to apply without confirm_apply=True
            res1 = client.post(
                "/api/ai/agent/chat",
                json={"message": "Yes apply to all suggested jobs now", "user_id": 1},
            )
            assert res1.status_code == 200
            d1 = res1.json()
            assert d1["requires_confirmation"] is True
            assert d1["confirmation_action"] == "apply_to_jobs"
            assert len(d1["pending_job_ids"]) == 2

            # Verify no applications were inserted yet
            db = TestingSessionLocal()
            assert db.query(Application).count() == 0
            db.close()

            # Step 2: User explicitly confirms
            res2 = client.post(
                "/api/ai/agent/chat",
                json={
                    "message": "Yes",
                    "user_id": 1,
                    "confirm_apply": True,
                    "pending_job_ids": d1["pending_job_ids"],
                },
            )
            assert res2.status_code == 200
            d2 = res2.json()
            assert d2["requires_confirmation"] is False
            assert d2["tool_used"] == "apply_to_jobs"
            assert d2["tool_result"]["applied_count"] == 2

            # Step 3: Check application status
            res3 = client.post(
                "/api/ai/agent/chat",
                json={"message": "Check my application status", "user_id": 1},
            )
            assert res3.status_code == 200
            d3 = res3.json()
            assert d3["tool_used"] == "get_application_status"
            assert d3["tool_result"]["count"] == 2
    finally:
        app.dependency_overrides.clear()


def test_agent_match_jobs_and_update_profile():
    _setup_test_db()
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with patch(
            "app.services.qwen_service.httpx.AsyncClient",
            side_effect=RuntimeError("offline test"),
        ):
            res_upd = client.post(
                "/api/ai/agent/chat",
                json={
                    "message": "Update my profile with Python, FastAPI and SQL skills",
                    "user_id": 1,
                },
            )
            assert res_upd.status_code == 200
            assert res_upd.json()["tool_used"] == "update_candidate_profile"
            assert res_upd.json()["tool_result"]["updated"] is True

            res_match = client.post(
                "/api/ai/agent/chat",
                json={"message": "Suggest the best matching jobs for my profile", "user_id": 1},
            )
            assert res_match.status_code == 200
            assert res_match.json()["tool_used"] == "match_jobs"
            assert len(res_match.json()["jobs"]) == 2
    finally:
        app.dependency_overrides.clear()
