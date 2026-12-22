import jwt as pyjwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.session import get_db
from app.main import app
from app.models import Application, Base, Job, User

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _seed_two_users():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add_all(
            [
                User(id=1, name="User One", email="u1@example.com", password_hash="h", preferred_language="en"),
                User(id=2, name="User Two", email="u2@example.com", password_hash="h", preferred_language="ta"),
                Job(id=1, title="Python Developer", company="Rockfort AI", role_keywords="python", city="Trichy", required_skills="Python", min_experience="Fresher", shift="full-time", salary_min=18000, salary_max=25000, job_type="fresher", description="Python APIs."),
                Job(id=2, title="Flutter Developer", company="Cauvery Tech", role_keywords="flutter", city="Chennai", required_skills="Flutter", min_experience="1-2 years", shift="full-time", salary_min=20000, salary_max=30000, job_type="full-time", description="Mobile apps."),
            ]
        )
        db.add_all(
            [
                Application(id=1, user_id=1, job_id=1, status="APPLIED"),
                Application(id=2, user_id=1, job_id=2, status="SHORTLISTED"),
                Application(id=3, user_id=2, job_id=1, status="SELECTED"),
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


def _token_for(user_id: int, email: str) -> str:
    secret = get_settings().JWT_SECRET or "x" * 48
    return pyjwt.encode({"sub": email, "userId": user_id}, secret, algorithm="HS384")


def test_dashboard_requires_jwt():
    res = client.get("/api/ai/applications/my")
    assert res.status_code == 401


def test_dashboard_isolates_user_applications_and_summary():
    _seed_two_users()
    app.dependency_overrides[get_db] = _override_db
    try:
        t1 = _token_for(1, "u1@example.com")
        res1 = client.get("/api/ai/applications/my", headers={"Authorization": f"Bearer {t1}"})
        assert res1.status_code == 200
        d1 = res1.json()
        assert d1["summary"]["total"] == 2
        assert d1["summary"]["pending"] == 1
        assert d1["summary"]["shortlisted"] == 1
        assert d1["summary"]["selected"] == 0
        assert len(d1["applications"]) == 2

        t2 = _token_for(2, "u2@example.com")
        res2 = client.get("/api/ai/applications/my", headers={"Authorization": f"Bearer {t2}"})
        assert res2.status_code == 200
        d2 = res2.json()
        assert d2["summary"]["total"] == 1
        assert d2["summary"]["selected"] == 1
        assert d2["applications"][0]["status"] == "SELECTED"
    finally:
        app.dependency_overrides.clear()


def test_profile_get_and_update():
    _seed_two_users()
    app.dependency_overrides[get_db] = _override_db
    try:
        t1 = _token_for(1, "u1@example.com")
        res = client.put(
            "/api/ai/profile/me",
            headers={"Authorization": f"Bearer {t1}"},
            json={"name": "User One Updated", "preferred_language": "ta", "city": "Madurai"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["name"] == "User One Updated"
        assert data["preferred_language"] == "ta"
        assert data["city"] == "Madurai"
    finally:
        app.dependency_overrides.clear()
