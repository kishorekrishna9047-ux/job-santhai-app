from unittest.mock import patch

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


def _seed():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add(User(id=1, name="Hari", email="hari@example.com", password_hash="h", preferred_language="en"))
        db.add_all(
            [
                Job(id=1, title="Delivery & Van Driver", company="Cauvery Logistics", role_keywords="driver, delivery", city="Trichy", required_skills="Driving, Tamil", min_experience="Fresher", shift="full-time", salary_min=14000, salary_max=20000, job_type="fresher", description="Driver job in Trichy."),
                Job(id=2, title="Executive Car Driver", company="Marina Travels", role_keywords="driver", city="Chennai", required_skills="Driving, English", min_experience="1-2 years", shift="full-time", salary_min=18000, salary_max=25000, job_type="full-time", description="Driver job in Chennai."),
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


def test_greetings_and_chitchat_never_trigger_job_search():
    _seed()
    app.dependency_overrides[get_db] = _override_db
    greetings = [
        ("Hello", "English", "GREETING"),
        ("Hi", "English", "GREETING"),
        ("How are you?", "English", "GENERAL_CONVERSATION"),
        ("வணக்கம்", "Tamil", "GREETING"),
        ("Vanakkam", "Tanglish", "GREETING"),
    ]
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            for text, expected_lang, expected_intent in greetings:
                res = client.post("/api/ai/agent/chat", json={"message": text, "user_id": 1})
                assert res.status_code == 200
                d = res.json()
                assert d["intent"] == expected_intent
                assert d["language"] == expected_lang
                assert d["tool_used"] == "none"
                assert d["jobs"] == []
    finally:
        app.dependency_overrides.clear()


def test_context_location_change_updates_only_location():
    _seed()
    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            r1 = client.post(
                "/api/ai/agent/chat",
                json={"message": "Full-time driver job in Trichy, 2 years experience, 20000 salary, LMV", "user_id": 1},
            )
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["jobs"][0]["city"] == "Trichy"

            # Change location to Chennai without re-asking role
            r2 = client.post(
                "/api/ai/agent/chat",
                json={
                    "message": "Change location to Chennai",
                    "user_id": 1,
                    "search_context": d1["search_context"],
                },
            )
            assert r2.status_code == 200
            d2 = r2.json()
            assert d2["tool_used"] == "search_jobs"
            assert d2["jobs"][0]["city"] == "Chennai"
            assert d2["jobs"][0]["title"] == "Executive Car Driver"
    finally:
        app.dependency_overrides.clear()
