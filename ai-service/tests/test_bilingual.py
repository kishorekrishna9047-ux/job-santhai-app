import io
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Base, Job, User

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _seed_jobs():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add(User(id=1, name="Ravi", email="ravi@example.com", password_hash="h", preferred_language="ta"))
        db.add_all(
            [
                Job(id=1, title="Delivery & Van Driver", company="Cauvery Logistics", role_keywords="driver, delivery, van", city="Trichy", required_skills="Driving, Route Planning, Tamil", min_experience="Fresher", shift="full-time", salary_min=14000, salary_max=20000, job_type="full-time", description="Local delivery driving role."),
                Job(id=2, title="Hotel Cook & Kitchen Assistant", company="Annalakshmi Foods", role_keywords="cook, samayal, kitchen", city="Chennai", required_skills="Cooking, Hygiene, Tamil", min_experience="0-1 years", shift="full-time", salary_min=15000, salary_max=22000, job_type="full-time", description="Prepare South Indian meals."),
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


def test_tamil_driver_and_cook_and_tanglish_and_english_queries():
    _seed_jobs()
    app.dependency_overrides[get_db] = _override_db
    cases = [
        ("எனக்கு திருச்சியில் டிரைவர் வேலை வேணும்", "Tamil", None),
        ("எனக்கு சமையல் வேலை வேண்டும்", "Tamil", None),
        ("Enakku Trichy-la driver job venum", "Tanglish", None),
        ("I am looking for a driver job in Trichy.", "English", None),
    ]
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            for text, expected_lang, expected_title in cases:
                res = client.post(
                    "/api/ai/agent/chat",
                    json={"message": text, "user_id": 1},
                )
                assert res.status_code == 200
                data = res.json()
                assert data["intent"] in {"search_jobs", "JOB_SEARCH"}
                assert data["language"] == expected_lang
                if expected_title is None:
                    assert data["jobs"] == []
                    assert data["search_context"]["conversation_stage"] == "JOB_REQUIREMENT_COLLECTION"
                else:
                    assert len(data["jobs"]) >= 1
                    assert data["jobs"][0]["title"] == expected_title
    finally:
        app.dependency_overrides.clear()


def test_whisper_auto_detects_language_without_forcing_english():
    mock_seg = MagicMock()
    mock_seg.text = "எனக்கு டிரைவர் வேலை வேணும்"
    mock_info = MagicMock()
    mock_info.language = "ta"
    mock_info.language_probability = 0.92
    mock_info.duration = 2.0
    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    _seed_jobs()
    app.dependency_overrides[get_db] = _override_db
    try:
        with (
            patch("app.services.whisper_service.WhisperService._get_model", return_value=mock_model),
            patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")),
        ):
            res = client.post(
                "/api/ai/voice/agent",
                files={"file": ("voice.wav", io.BytesIO(b"RIFF_WAV"), "audio/wav")},
                data={"language": "auto", "user_id": 1},
            )
        assert res.status_code == 200
        # Verify Whisper was called with language=None (auto-detect)
        _, kwargs = mock_model.transcribe.call_args
        assert kwargs["language"] is None
        assert res.json()["detected_language"] == "ta"
        assert res.json()["agent_response"]["language"] == "Tamil"
    finally:
        app.dependency_overrides.clear()
