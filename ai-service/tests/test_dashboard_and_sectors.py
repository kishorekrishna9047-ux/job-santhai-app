"""Tests for Phase 1-5: Dashboard counts, status tracking, deactivated job history, and 5-sector seed."""

import jwt as pyjwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import SessionLocal, get_db
from app.main import app
from app.models.application import Application
from app.models.job import Job
from app.models.user import User
from app.services.job_matching_service import MatchCriteria, search_and_rank_jobs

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


def _jwt_headers(user_id: int = 1, email: str = "ravi@example.com") -> dict[str, str]:
    tok = pyjwt.encode({"sub": email, "userId": user_id, "email": email}, get_settings().JWT_SECRET, algorithm="HS384")
    return {"Authorization": f"Bearer {tok}"}


client = TestClient(app)


def test_dashboard_counts_status_updates_and_missing_job_history():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        db.add(User(id=1, name="Ravi", email="ravi@example.com", password_hash="x"))
        db.add_all(
            [
                Job(id=1, title="Staff Nurse", company="Cauvery Care", city="Trichy", salary_min=18000, salary_max=26000),
                Job(id=2, title="CNC Machine Operator", company="Trichy Gears", city="Trichy", salary_min=17000, salary_max=24000),
                Job(id=3, title="Retail Associate", company="Trichy Mart", city="Trichy", salary_min=13000, salary_max=18000),
            ]
        )
        db.add_all(
            [
                Application(id=10, user_id=1, job_id=1, status="PENDING"),
                Application(id=11, user_id=1, job_id=2, status="PENDING"),
                Application(id=12, user_id=1, job_id=9999, status="REJECTED"),  # deactivated/missing job
            ]
        )
        db.commit()
    finally:
        db.close()

    app.dependency_overrides[get_db] = _override_db
    headers = _jwt_headers()
    try:
        r1 = client.get("/api/ai/applications/my", headers=headers)
        assert r1.status_code == 200
        d1 = r1.json()
        s1 = d1["summary"]
        assert s1["total"] == 3
        assert s1["pending"] == 2
        assert s1["shortlisted"] == 0
        assert s1["selected"] == 0
        assert s1["rejected"] == 1
        assert s1["total"] == s1["pending"] + s1["shortlisted"] + s1["selected"] + s1["rejected"]
        # Missing job does not break dashboard
        missing_item = [a for a in d1["applications"] if a["job_id"] == 9999][0]
        assert "Unavailable" in missing_item["title"]

        # Update status of application 11 to SHORTLISTED
        r_upd = client.patch("/api/ai/applications/11/status", headers=headers, json={"status": "SHORTLISTED"})
        assert r_upd.status_code == 200
        assert r_upd.json()["status"] == "SHORTLISTED"

        r2 = client.get("/api/ai/applications/my", headers=headers)
        s2 = r2.json()["summary"]
        assert s2["total"] == 3
        assert s2["pending"] == 1
        assert s2["shortlisted"] == 1
        assert s2["rejected"] == 1
    finally:
        app.dependency_overrides.clear()


def test_real_mysql_five_sectors_seeded_and_searchable():
    db = SessionLocal()
    try:
        total = db.query(Job).count()
        assert total >= 45
        for role in ["Nurse", "CNC Operator", "Delivery Van Driver", "South Indian Cook", "Retail Store Sales Associate"]:
            res = search_and_rank_jobs(db, MatchCriteria(job_role=role))
            assert res["count"] >= 1, f"Expected real MySQL match for {role}"
    finally:
        db.close()
