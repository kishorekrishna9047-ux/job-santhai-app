import io
from unittest.mock import AsyncMock, MagicMock, patch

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


def _seed_db():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add(
            User(
                id=1,
                name="Arjun",
                email="arjun@example.com",
                password_hash="h",
                preferred_language="en",
            )
        )
        db.add_all(
            [
                Job(
                    id=1,
                    title="Junior Flutter Developer",
                    company="Cauvery Tech Solutions",
                    role_keywords="flutter developer",
                    city="Trichy",
                    required_skills="Flutter, Dart",
                    min_experience="Fresher",
                    shift="full-time",
                    salary_min=15000,
                    salary_max=22000,
                    job_type="fresher",
                    description="Flutter role.",
                ),
                Job(
                    id=2,
                    title="Python Backend Developer",
                    company="Rockfort AI Labs",
                    role_keywords="python developer",
                    city="Madurai",
                    required_skills="Python, FastAPI, SQL",
                    min_experience="1-2 years",
                    shift="full-time",
                    salary_min=20000,
                    salary_max=30000,
                    job_type="full-time",
                    description="Python role.",
                ),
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


def test_select_job_by_id_displays_details_and_requires_confirmation():
    _seed_db()
    app.dependency_overrides[get_db] = _override_db
    try:
        with patch(
            "app.services.qwen_service.httpx.AsyncClient",
            side_effect=RuntimeError("offline"),
        ):
            res = client.post(
                "/api/ai/agent/chat",
                json={"message": "Apply to job 2", "user_id": 1},
            )
        assert res.status_code == 200
        data = res.json()
        assert data["requires_confirmation"] is True
        assert data["pending_job_ids"] == [2]
        assert data["pending_jobs"][0]["title"] == "Python Backend Developer"
        assert data["pending_jobs"][0]["company"] == "Rockfort AI Labs"
        assert data["pending_jobs"][0]["city"] == "Madurai"
        assert "Python Backend Developer" in data["reply"]
        assert "Rockfort AI Labs" in data["reply"]
        assert "Madurai" in data["reply"]

        db = TestingSessionLocal()
        assert db.query(Application).count() == 0
        db.close()
    finally:
        app.dependency_overrides.clear()


def test_voice_apply_tamil_confirmation_submits_via_java_api_when_jwt_present():
    _seed_db()
    app.dependency_overrides[get_db] = _override_db

    import jwt as pyjwt
    from app.core.config import get_settings

    signing_secret = get_settings().JWT_SECRET or "demo-secret-key-at-least-32-bytes-long"
    fake_token = pyjwt.encode({"sub": "arjun@example.com", "userId": 1}, signing_secret, algorithm="HS256")
    mock_java_resp = MagicMock()
    mock_java_resp.status_code = 200
    mock_java_resp.json.return_value = {
        "appliedCount": 1,
        "skippedCount": 0,
        "appliedJobIds": [1],
        "skippedJobIds": [],
        "message": "1 வேலைகளுக்கு விண்ணப்பிக்கப்பட்டது.",
    }
    mock_http_client = AsyncMock()
    mock_http_client.post.return_value = mock_java_resp
    mock_http_client.__aenter__.return_value = mock_http_client
    mock_http_client.__aexit__.return_value = None

    mock_seg = MagicMock()
    mock_seg.text = "ஆம்"
    mock_info = MagicMock()
    mock_info.language = "ta"
    mock_info.language_probability = 0.96
    mock_info.duration = 1.2
    mock_whisper = MagicMock()
    mock_whisper.transcribe.return_value = ([mock_seg], mock_info)

    try:
        with (
            patch("app.services.whisper_service.WhisperService._get_model", return_value=mock_whisper),
            patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")),
            patch("app.agent.tools.httpx.AsyncClient", return_value=mock_http_client),
        ):
            # Confirm via voice upload ("ஆம்")
            res = client.post(
                "/api/ai/agent/chat",
                headers={"Authorization": f"Bearer {fake_token}"},
                json={
                    "message": "ஆம்",
                    "language": "ta",
                    "confirm_apply": True,
                    "pending_job_ids": [1],
                },
            )
        assert res.status_code == 200
        data = res.json()
        assert data["requires_confirmation"] is False
        assert data["tool_used"] == "apply_to_jobs"
        assert data["tool_result"]["source"] == "java_backend"
        assert data["tool_result"]["applied_count"] == 1
        assert data["tool_result"]["applied_job_ids"] == [1]
    finally:
        app.dependency_overrides.clear()


def test_cancel_apply_does_not_submit():
    _seed_db()
    app.dependency_overrides[get_db] = _override_db
    try:
        with patch(
            "app.services.qwen_service.httpx.AsyncClient",
            side_effect=RuntimeError("offline"),
        ):
            res = client.post(
                "/api/ai/agent/chat",
                json={"message": "No", "user_id": 1, "pending_job_ids": [1, 2]},
            )
        assert res.status_code == 200
        data = res.json()
        assert data["requires_confirmation"] is False
        assert data["tool_used"] == "none"
        assert "cancel" in data["reply"].lower()

        db = TestingSessionLocal()
        assert db.query(Application).count() == 0
        db.close()
    finally:
        app.dependency_overrides.clear()
