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


def _seed_db():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add(User(id=1, name="Arjun", email="arjun@example.com", password_hash="h", preferred_language="en"))
        db.add(
            Job(
                id=1,
                title="Python Backend Developer",
                company="Rockfort AI",
                role_keywords="python developer, fastapi",
                city="Trichy",
                required_skills="Python, FastAPI, SQL",
                min_experience="Fresher",
                shift="full-time",
                salary_min=18000,
                salary_max=25000,
                job_type="fresher",
                description="Python APIs.",
            )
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


def test_voice_transcribe_rejects_unsupported_format():
    res = client.post(
        "/api/ai/voice/transcribe",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res.status_code == 400
    assert "Unsupported audio format" in res.json()["message"]


def test_voice_transcribe_rejects_empty_file():
    res = client.post(
        "/api/ai/voice/transcribe",
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert res.status_code == 400
    assert "empty" in res.json()["message"].lower()


def test_voice_transcribe_english_and_nlp_pipeline():
    mock_seg = MagicMock()
    mock_seg.text = "I need a Python developer job in Trichy"
    mock_info = MagicMock()
    mock_info.language = "en"
    mock_info.language_probability = 0.98
    mock_info.duration = 2.4

    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    with patch("app.services.whisper_service.WhisperService._get_model", return_value=mock_model):
        res = client.post(
            "/api/ai/voice/transcribe",
            files={"file": ("query.wav", io.BytesIO(b"RIFF....WAVEfmt "), "audio/wav")},
            data={"language": "en"},
        )

    assert res.status_code == 200
    data = res.json()
    assert data["transcript"] == "I need a Python developer job in Trichy"
    assert data["detected_language"] == "en"
    assert data["nlp_parse"]["intent"] == "search_jobs"
    assert data["nlp_parse"]["location"] == "Trichy"


def test_voice_to_agent_tamil_end_to_end():
    _seed_db()
    app.dependency_overrides[get_db] = _override_db
    mock_seg = MagicMock()
    mock_seg.text = "எனக்கு திருச்சியில் பைதான் டெவலப்பர் வேலை வேண்டும்"
    mock_info = MagicMock()
    mock_info.language = "ta"
    mock_info.language_probability = 0.94
    mock_info.duration = 3.1

    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    try:
        with (
            patch("app.services.whisper_service.WhisperService._get_model", return_value=mock_model),
            patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")),
        ):
            res = client.post(
                "/api/ai/voice/agent",
                files={"file": ("tamil_query.m4a", io.BytesIO(b"FAKE_M4A_BYTES"), "audio/mp4")},
                data={"language": "ta", "user_id": "1"},
            )

        assert res.status_code == 200
        data = res.json()
        assert data["detected_language"] == "ta"
        agent = data["agent_response"]
        assert agent["intent"] in {"search_jobs", "JOB_SEARCH"}
        assert agent["language"] == "Tamil"
        # Interview starts by asking experience before searching
        assert agent["jobs"] == []
        assert agent["search_context"]["conversation_stage"] == "JOB_REQUIREMENT_COLLECTION"
    finally:
        app.dependency_overrides.clear()
