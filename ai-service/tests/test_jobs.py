from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Base, CandidateProfile, Job, User

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _seed_7_jobs():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add(
            User(
                id=1,
                name="Priya",
                email="priya@example.com",
                password_hash="hashed",
                preferred_language="en",
            )
        )
        db.add(
            CandidateProfile(
                id=1,
                user_id=1,
                role="Python Developer",
                city="Trichy",
                skills="Python, FastAPI, SQL",
                experience="Fresher",
                shift="full-time",
                expected_salary=20000,
            )
        )
        jobs = [
            Job(id=1, title="Python Backend Developer", company="Rockfort AI", role_keywords="python developer, fastapi", city="Trichy", required_skills="Python, FastAPI, SQL", min_experience="Fresher", shift="full-time", salary_min=18000, salary_max=25000, job_type="fresher", description="Python APIs."),
            Job(id=2, title="Junior Python Intern", company="Cauvery Labs", role_keywords="python developer, intern", city="Trichy", required_skills="Python, Git", min_experience="Fresher", shift="internship", salary_min=8000, salary_max=12000, job_type="internship", description="Python internship."),
            Job(id=3, title="Python Data Analyst", company="Delta Tech", role_keywords="python, data", city="Trichy", required_skills="Python, SQL, Excel", min_experience="0-2 years", shift="full-time", salary_min=15000, salary_max=22000, job_type="full-time", description="Data pipelines."),
            Job(id=4, title="Python Trainer", company="Trichy Academy", role_keywords="python trainer", city="Trichy", required_skills="Python, Teaching", min_experience="Fresher", shift="part-time", salary_min=10000, salary_max=15000, job_type="part-time", description="Teach Python."),
            Job(id=5, title="Full Stack Python Dev", company="Kaveri Web", role_keywords="python developer", city="Trichy", required_skills="Python, React, SQL", min_experience="1-2 years", shift="full-time", salary_min=20000, salary_max=30000, job_type="full-time", description="Web apps."),
            Job(id=6, title="Python QA Automation", company="BHEL Tech", role_keywords="python qa", city="Trichy", required_skills="Python, Selenium", min_experience="Fresher", shift="full-time", salary_min=15000, salary_max=21000, job_type="fresher", description="QA automation."),
            Job(id=7, title="Java Developer", company="Meenakshi Soft", role_keywords="java developer", city="Madurai", required_skills="Java, Spring Boot, MySQL", min_experience="Fresher", shift="full-time", salary_min=16000, salary_max=24000, job_type="fresher", description="Java backend."),
        ]
        db.add_all(jobs)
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


def test_ai_job_search_top5_with_score_breakdown_and_show_more():
    _seed_7_jobs()
    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            res1 = client.post(
                "/api/ai/jobs/search",
                json={"query": "I need a Python developer job in Trichy.", "user_id": 1},
            )
            assert res1.status_code == 200
            d1 = res1.json()
            assert d1["count"] == 5
            assert d1["total_matches"] == 6
            assert d1["has_more"] is True
            top = d1["jobs"][0]
            assert "Python" in top["title"]
            assert top["match_score"] >= d1["jobs"][1]["match_score"]
            assert "score_breakdown" in top
            assert set(top["score_breakdown"].keys()) == {"skills", "role", "location", "experience"}
            assert "Trichy" in top["match_explanation"]

            # Follow-up: Show more jobs
            res2 = client.post(
                "/api/ai/jobs/search",
                json={
                    "query": "Show more jobs",
                    "user_id": 1,
                    "search_context": d1["search_context"],
                },
            )
            assert res2.status_code == 200
            d2 = res2.json()
            assert d2["offset"] == 5
            assert d2["count"] == 1
            assert d2["has_more"] is False
    finally:
        app.dependency_overrides.clear()


def test_follow_up_fresher_location_and_empty_results():
    _seed_7_jobs()
    app.dependency_overrides[get_db] = _override_db
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            # Fresher filter via direct search API
            res_fresher = client.post(
                "/api/ai/jobs/search",
                json={"query": "Find fresher jobs in Trichy", "user_id": 1},
            )
            assert res_fresher.status_code == 200
            fresher_jobs = res_fresher.json()["jobs"]
            assert len(fresher_jobs) >= 1
            assert all("fresher" in (j.get("job_type") or "").lower() for j in fresher_jobs)

            # Empty result handling
            res_empty = client.post(
                "/api/ai/jobs/search",
                json={"query": "Looking for Rust developer job in Salem", "user_id": 1},
            )
            assert res_empty.status_code == 200
            assert res_empty.json()["count"] == 0
            assert "matching jobs" in res_empty.json()["reply"].lower()
    finally:
        app.dependency_overrides.clear()


def test_profile_match_endpoint():
    _seed_7_jobs()
    app.dependency_overrides[get_db] = _override_db
    try:
        res = client.get("/api/ai/jobs/match/1")
        assert res.status_code == 200
        data = res.json()
        assert data["count"] == 4
        assert all(j["city"] == "Trichy" for j in data["jobs"])
        assert data["jobs"][0]["match_score"] >= data["jobs"][1]["match_score"]
    finally:
        app.dependency_overrides.clear()
