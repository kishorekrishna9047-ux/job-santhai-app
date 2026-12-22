from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.models import Base
from app.db.session import get_db

client = TestClient(app)


def test_sqlalchemy_models_include_existing_and_ai_tables():
    tables = set(Base.metadata.tables.keys())
    expected_existing = {
        "users",
        "candidate_profile",
        "jobs",
        "applications",
        "chat_sessions",
        "chat_messages",
    }
    expected_ai = {
        "resume_analyses",
        "ai_agent_logs",
        "voice_transcripts",
        "ai_job_matches",
    }
    assert expected_existing.issubset(tables)
    assert expected_ai.issubset(tables)


def test_get_db_closes_session_and_rolls_back_on_error():
    mock_session = MagicMock()
    with patch("app.db.session.SessionLocal", return_value=mock_session):
        gen = get_db()
        db = next(gen)
        assert db is mock_session
        try:
            gen.throw(RuntimeError("simulated db error"))
        except RuntimeError:
            pass
    mock_session.rollback.assert_called_once()
    mock_session.close.assert_called_once()


def test_db_health_endpoint_handles_connected_and_unavailable():
    with patch("app.api.routes.health.check_db_connection", return_value=(True, "connected")):
        res = client.get("/api/ai/health/db")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"
        assert res.json()["database"] == "mysql"

    with patch(
        "app.api.routes.health.check_db_connection",
        return_value=(False, "unavailable (OperationalError)"),
    ):
        res = client.get("/api/ai/health/db")
        assert res.status_code == 200
        assert res.json()["status"] == "error"
        assert "unavailable" in res.json()["detail"]
