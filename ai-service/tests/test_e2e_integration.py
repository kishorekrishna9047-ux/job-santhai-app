"""Phase 10 End-to-End System Integration Test covering all 10 demo workflow steps."""

import io
from unittest.mock import AsyncMock, MagicMock, patch

import jwt as pyjwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Application, Base, Job, User

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _seed_e2e_db():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add(User(id=1, name="Karthik", email="karthik@example.com", password_hash="h", preferred_language="en"))
        db.add_all(
            [
                Job(id=1, title="Python Backend Developer", company="Rockfort AI Labs", role_keywords="python developer, fastapi", city="Trichy", required_skills="Python, FastAPI, MySQL", min_experience="1-2 years", shift="full-time", salary_min=20000, salary_max=30000, job_type="full-time", description="Build FastAPI AI services."),
                Job(id=2, title="Junior Flutter Developer", company="Cauvery Tech Solutions", role_keywords="flutter developer, mobile", city="Trichy", required_skills="Flutter, Dart, REST API", min_experience="Fresher", shift="full-time", salary_min=15000, salary_max=22000, job_type="fresher", description="Build mobile apps."),
            ]
        )
        db.commit()
    finally:
        db.close()


def _override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


def test_full_e2e_voice_search_details_confirm_apply_and_status():
    _seed_e2e_db()
    app.dependency_overrides[get_db] = _override_db

    from app.core.config import get_settings

    signing_secret = get_settings().JWT_SECRET or "demo-secret-key-at-least-32-bytes-long"
    jwt_token = pyjwt.encode({"sub": "karthik@example.com", "userId": 1}, signing_secret, algorithm="HS256")
    headers = {"Authorization": f"Bearer {jwt_token}"}

    # Mock Whisper STT returning complete Tanglish job search query
    mock_seg = MagicMock()
    mock_seg.text = "Enakku Trichy-la Python developer job venum, 2 years experience irukku, 20000 salary full-time."
    mock_info = MagicMock()
    mock_info.language = "en"
    mock_info.language_probability = 0.95
    mock_info.duration = 2.8
    mock_whisper = MagicMock()
    mock_whisper.transcribe.return_value = ([mock_seg], mock_info)

    # Mock Java Spring Boot /api/applications/apply-all saving into shared DB
    def _mock_java_apply(*_args, **kwargs):
        db = TestingSessionLocal()
        try:
            job_ids = kwargs["json"]["jobIds"]
            for jid in job_ids:
                db.add(Application(user_id=1, job_id=jid, status="APPLIED"))
            db.commit()
        finally:
            db.close()
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {
            "appliedCount": len(job_ids),
            "skippedCount": 0,
            "appliedJobIds": job_ids,
            "skippedJobIds": [],
            "message": f"Applied to {len(job_ids)} job(s). (0 already applied skipped.)",
        }
        return resp

    mock_java_client = AsyncMock()
    mock_java_client.post.side_effect = _mock_java_apply
    mock_java_client.__aenter__.return_value = mock_java_client
    mock_java_client.__aexit__.return_value = None

    try:
        with (
            patch("app.services.whisper_service.WhisperService._get_model", return_value=mock_whisper),
            patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")),
            patch("app.agent.tools.httpx.AsyncClient", return_value=mock_java_client),
        ):
            # Step 1-6: Voice upload -> Whisper -> NLP -> Agent -> MySQL -> Top jobs with match scores
            r_voice = client.post(
                "/api/ai/voice/agent",
                headers=headers,
                files={"file": ("query.wav", io.BytesIO(b"RIFF_WAV"), "audio/wav")},
                data={"language": "en"},
            )
            assert r_voice.status_code == 200
            agent_res = r_voice.json()["agent_response"]
            assert agent_res["intent"] in {"search_jobs", "JOB_SEARCH"}
            assert len(agent_res["jobs"]) >= 1
            top_job = agent_res["jobs"][0]
            assert top_job["title"] == "Python Backend Developer"
            assert top_job["match_score"] > 0

            # Step 7: Request job details
            r_details = client.post(
                "/api/ai/agent/chat",
                headers=headers,
                json={"message": f"Show job details for {top_job['id']}"},
            )
            assert r_details.status_code == 200
            assert r_details.json()["tool_used"] == "get_job_details"
            assert "Rockfort AI Labs" in r_details.json()["reply"]

            # Step 8: Ask to apply -> explicit confirmation required
            r_apply_req = client.post(
                "/api/ai/agent/chat",
                headers=headers,
                json={"message": f"Apply to job {top_job['id']}"},
            )
            assert r_apply_req.status_code == 200
            assert r_apply_req.json()["requires_confirmation"] is True
            assert r_apply_req.json()["pending_job_ids"] == [top_job["id"]]

            # Step 9: Confirm -> Java API saves application in MySQL
            r_confirm = client.post(
                "/api/ai/agent/chat",
                headers=headers,
                json={
                    "message": "Yes",
                    "confirm_apply": True,
                    "pending_job_ids": [top_job["id"]],
                },
            )
            assert r_confirm.status_code == 200
            assert r_confirm.json()["tool_used"] == "apply_to_jobs"
            assert r_confirm.json()["tool_result"]["source"] == "java_backend"
            assert r_confirm.json()["tool_result"]["applied_count"] == 1

            # Step 10: Check application status
            r_status = client.post(
                "/api/ai/agent/chat",
                headers=headers,
                json={"message": "Check my application status"},
            )
            assert r_status.status_code == 200
            assert r_status.json()["tool_used"] == "get_application_status"
            apps = r_status.json()["tool_result"]["applications"]
            assert len(apps) == 1
            assert apps[0]["job_title"] == "Python Backend Developer"
            assert apps[0]["status"] == "APPLIED"
    finally:
        app.dependency_overrides.clear()
