import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _mock_ollama_response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {"message": {"content": json.dumps(payload)}}
    return resp


def test_llm_understand_tanglish_with_mocked_ollama():
    mock_payload = {
        "intent": "search_jobs",
        "language": "Tanglish",
        "entities": {
            "job_role": "Python Developer",
            "location": "Trichy",
            "experience_years": 2,
            "skills": ["Python"],
            "salary_expectation": None,
            "job_type": None,
        },
        "tool_call": {
            "name": "search_jobs",
            "arguments": {
                "job_role": "Python Developer",
                "location": "Trichy",
                "experience_years": 2,
                "skills": ["Python"],
            },
        },
        "reply": "Trichy-la 2 years experience-ku Python Developer jobs theduren.",
    }
    mock_client = AsyncMock()
    mock_client.post.return_value = _mock_ollama_response(mock_payload)
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.qwen_service.httpx.AsyncClient", return_value=mock_client):
        res = client.post(
            "/api/ai/llm/understand",
            json={
                "text": "Enakku Trichy-la Python developer job venum, 2 years experience irukku."
            },
        )

    assert res.status_code == 200
    data = res.json()
    assert data["llm_used"] is True
    assert data["intent"] == "search_jobs"
    assert data["language"] == "Tanglish"
    assert data["entities"]["job_role"] == "Python Developer"
    assert data["entities"]["location"] == "Trichy"
    assert data["entities"]["experience_years"] == 2
    assert data["tool_call"]["name"] == "search_jobs"
    assert data["nlp_parse"]["intent"] == "search_jobs"


def test_llm_understand_falls_back_on_timeout_for_tamil_query():
    mock_client = AsyncMock()
    mock_client.post.side_effect = httpx.TimeoutException("timed out")
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.qwen_service.httpx.AsyncClient", return_value=mock_client):
        res = client.post(
            "/api/ai/llm/understand",
            json={"text": "சென்னையில் பிளட்டர் டெவலப்பர் வேலை வேண்டும்"},
        )

    assert res.status_code == 200
    data = res.json()
    assert data["llm_used"] is False
    assert "timeout" in data["fallback_reason"].lower()
    assert data["intent"] == "search_jobs"
    assert data["language"] == "Tamil"
    assert data["entities"]["location"] == "Chennai"
    assert data["entities"]["job_role"] == "Flutter Developer"
    assert data["tool_call"]["name"] == "search_jobs"


def test_llm_understand_falls_back_on_connection_error_for_english_query():
    mock_client = AsyncMock()
    mock_client.post.side_effect = httpx.ConnectError("connection refused")
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.qwen_service.httpx.AsyncClient", return_value=mock_client):
        res = client.post(
            "/api/ai/llm/understand",
            json={"text": "Please analyze my resume and suggest missing skills"},
        )

    assert res.status_code == 200
    data = res.json()
    assert data["llm_used"] is False
    assert data["intent"] == "analyze_resume"
    assert data["tool_call"]["name"] == "analyze_resume"


def test_llm_health_endpoint():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "models": [{"name": "qwen2.5:7b-instruct"}]
    }
    mock_client = AsyncMock()
    mock_client.get.return_value = mock_resp
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("app.services.qwen_service.httpx.AsyncClient", return_value=mock_client):
        res = client.get("/api/ai/health/llm")

    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["ollama_reachable"] is True
    assert data["model_available"] is True
