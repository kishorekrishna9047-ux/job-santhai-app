"""Tests for Improvement 1 (conversational job selection & apply) and Improvement 2 (job_type NLP)."""

from unittest.mock import patch

import jwt as pyjwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.application import Application
from app.models.job import Job
from app.models.user import User
from app.services.nlp_service import nlp_service

engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def _seed_3_drivers():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        db.add(
            User(
                id=1,
                name="Ravi",
                email="ravi@example.com",
                password_hash="x",
                preferred_language="en",
            )
        )
        db.add_all(
            [
                Job(
                    id=101,
                    title="Driver",
                    company="ABC Travels",
                    city="Trichy",
                    required_skills="Driving, LMV",
                    min_experience="1-2 years",
                    shift="full-time",
                    salary_min=18000,
                    salary_max=22000,
                    job_type="full-time",
                    role_keywords="driver",
                    description="City car driver.",
                ),
                Job(
                    id=102,
                    title="Heavy Vehicle Driver",
                    company="XYZ Logistics",
                    city="Trichy",
                    required_skills="Driving, HMV",
                    min_experience="2-4 years",
                    shift="full-time",
                    salary_min=20000,
                    salary_max=26000,
                    job_type="full-time",
                    role_keywords="driver, heavy vehicle",
                    description="HMV logistics driver.",
                ),
                Job(
                    id=103,
                    title="Delivery Driver",
                    company="Local Company",
                    city="Trichy",
                    required_skills="Driving, LMV",
                    min_experience="0-2 years",
                    shift="full-time",
                    salary_min=14000,
                    salary_max=18000,
                    job_type="full-time",
                    role_keywords="driver, delivery",
                    description="Local delivery driver.",
                ),
            ]
        )
        db.commit()
    finally:
        db.close()


client = TestClient(app)


def test_job_type_nlp_variations():
    full_time_cases = [
        "Full time.",
        "Full-time",
        "Fulltime",
        "I need a full-time job.",
        "I prefer full-time work.",
        "Full time job venum.",
        "Enakku full time job venum.",
        "Full time dhaan.",
    ]
    for text in full_time_cases:
        res = nlp_service.parse_query(text)
        assert res["job_type"] == "full-time", f"Expected full-time for {text!r}, got {res['job_type']}"

    part_time_cases = [
        "Part time.",
        "Part-time",
        "Parttime",
        "I prefer part-time.",
        "Part time venum.",
        "Enakku part time job venum.",
    ]
    for text in part_time_cases:
        res = nlp_service.parse_query(text)
        assert res["job_type"] == "part-time", f"Expected part-time for {text!r}, got {res['job_type']}"

    for text in ["Internship", "Intern", "I want an internship.", "Internship venum."]:
        res = nlp_service.parse_query(text)
        assert res["job_type"] == "internship", f"Expected internship for {text!r}, got {res['job_type']}"


def _jwt_headers(user_id: int = 1, email: str = "ravi@example.com") -> dict[str, str]:
    tok = pyjwt.encode({"sub": email, "userId": user_id, "email": email}, get_settings().JWT_SECRET, algorithm="HS384")
    return {"Authorization": f"Bearer {tok}"}


def test_conversational_job_type_and_correction_preserves_other_fields():
    _seed_3_drivers()
    app.dependency_overrides[get_db] = _override_db
    headers = _jwt_headers()
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            r1 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "I need a Driver job in Trichy.", "language": "en"})
            r2 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "2 years", "language": "en", "search_context": r1.json()["search_context"]})
            r3 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "20000", "language": "en", "search_context": r2.json()["search_context"]})
            assert "full-time" in r3.json()["reply"].lower()

            # Answer with space-separated "Full time." (Whisper variation)
            r4 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Full time.", "language": "en", "search_context": r3.json()["search_context"]})
            d4 = r4.json()
            assert d4["search_context"]["collected"]["job_type"] == "full-time"
            assert "licence" in d4["reply"].lower()

            # Correct full-time -> part-time without losing role/location/exp/salary
            r4b = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Actually, I prefer part-time.", "language": "en", "search_context": d4["search_context"]})
            c4b = r4b.json()["search_context"]["collected"]
            assert c4b["job_type"] == "part-time"
            assert c4b["job_role"] == "Driver"
            assert c4b["location"] == "Trichy"
            assert c4b["experience_years"] == 2
            assert c4b["expected_salary"] == 20000
    finally:
        app.dependency_overrides.clear()


def test_multi_job_selection_first_second_renduavathu_last_ambiguous_and_apply():
    _seed_3_drivers()
    app.dependency_overrides[get_db] = _override_db
    headers = _jwt_headers()
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            # Search returns multiple (2-3) driver jobs in Trichy
            r_search = client.post(
                "/api/ai/agent/chat",
                headers=headers,
                json={"message": "I need a full-time Driver job in Trichy, 2 years experience, 20000 salary, HMV", "language": "en"},
            )
            d_search = r_search.json()
            jobs = d_search["jobs"]
            assert len(jobs) == 3
            ctx = d_search["search_context"]

            # Ambiguous "apply" -> asks to clarify instead of applying to all 3
            r_ambig = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Apply", "language": "en", "search_context": ctx})
            assert r_ambig.json()["requires_confirmation"] is False
            assert r_ambig.json()["pending_job_ids"] == []
            assert "first job" in r_ambig.json()["reply"].lower()

            # "Apply for the second job." -> identifies jobs[1]
            r_second = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Apply for the second job.", "language": "en", "search_context": ctx})
            d_second = r_second.json()
            assert d_second["requires_confirmation"] is True
            assert d_second["pending_job_ids"] == [jobs[1]["id"]]
            assert jobs[1]["title"] in d_second["reply"]
            assert jobs[1]["company"] in d_second["reply"]

            # Tanglish: "Renduavathu job ku apply pannunga." -> identifies jobs[1]
            r_tang = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Renduavathu job ku apply pannunga.", "language": "en", "search_context": ctx})
            assert r_tang.json()["pending_job_ids"] == [jobs[1]["id"]]

            # "Apply for the first job." -> identifies jobs[0]
            r_first = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Apply for the first job.", "language": "en", "search_context": ctx})
            assert r_first.json()["pending_job_ids"] == [jobs[0]["id"]]

            # "Apply for the last one." -> identifies jobs[-1]
            r_last = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Apply for the last one.", "language": "en", "search_context": ctx})
            assert r_last.json()["pending_job_ids"] == [jobs[-1]["id"]]

            # Correction: "No, I meant the third job." -> updates selection to jobs[2]
            r_corr = client.post("/api/ai/agent/chat", headers=headers, json={"message": "No, I meant the third job.", "language": "en", "search_context": ctx, "pending_job_ids": d_second["pending_job_ids"]})
            assert r_corr.json()["pending_job_ids"] == [jobs[2]["id"]]

            # Confirm ONLY the second job -> submits only jobs[1]
            r_conf = client.post(
                "/api/ai/agent/chat",
                headers=headers,
                json={"message": "Yes", "language": "en", "confirm_apply": True, "pending_job_ids": d_second["pending_job_ids"]},
            )
            assert r_conf.json()["tool_result"]["applied_count"] == 1
            assert r_conf.json()["tool_result"]["applied_job_ids"] == [jobs[1]["id"]]

            db = TestingSessionLocal()
            apps = db.query(Application).all()
            assert len(apps) == 1
            assert apps[0].job_id == jobs[1]["id"]
            db.close()
    finally:
        app.dependency_overrides.clear()
