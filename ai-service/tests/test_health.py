from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "JobSanthai AI Service"
    assert "version" in data
    assert "timestamp" in data


def test_api_ai_health_check():
    response = client.get("/api/ai/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_not_found_returns_structured_error():
    response = client.get("/api/ai/non-existent-endpoint")
    assert response.status_code == 404
    data = response.json()
    assert data["status"] == 404
    assert data["error"] == "HTTP Error"
    assert "message" in data
