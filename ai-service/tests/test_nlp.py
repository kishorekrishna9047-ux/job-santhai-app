from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_nlp_parse_tanglish_example():
    payload = {
        "text": "Enakku Trichy-la Python developer job venum, 2 years experience irukku."
    }
    res = client.post("/api/ai/nlp/parse", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "search_jobs"
    assert data["job_role"] == "Python Developer"
    assert data["location"] == "Trichy"
    assert data["experience_years"] == 2
    assert "Python" in data["skills"]
    assert data["language"] == "Tanglish"
    assert 0.0 < data["confidence"]["intent"] <= 1.0
    assert 0.0 < data["confidence"]["language"] <= 1.0


def test_nlp_parse_english_query():
    payload = {
        "text": "Looking for part-time data entry job in Thanjavur with 12000 salary"
    }
    res = client.post("/api/ai/nlp/parse", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "search_jobs"
    assert data["language"] == "English"
    assert data["location"] == "Thanjavur"
    assert data["job_type"] == "part-time"
    assert data["salary_expectation"] == 12000


def test_nlp_parse_tamil_query():
    payload = {"text": "சென்னையில் பிளட்டர் டெவலப்பர் வேலை வேண்டும்"}
    res = client.post("/api/ai/nlp/parse", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "search_jobs"
    assert data["language"] == "Tamil"
    assert data["location"] == "Chennai"
    assert data["job_role"] == "Flutter Developer"


def test_nlp_parse_rejects_empty_text():
    res = client.post("/api/ai/nlp/parse", json={"text": ""})
    assert res.status_code == 422
    assert res.json()["error"] == "Validation Error"


def test_nlp_info_endpoint():
    res = client.get("/api/ai/nlp/info")
    assert res.status_code == 200
    data = res.json()
    assert "search_jobs" in data["classes"]
    assert set(data["languages"]) == {"English", "Tamil", "Tanglish"}
