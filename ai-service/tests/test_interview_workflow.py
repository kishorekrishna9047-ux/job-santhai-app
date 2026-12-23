"""End-to-end tests for Tamil & English interview-style discovery, summary,
recommendations, ordinal job selection, confirmation, submission, and duplicate guard."""

from unittest.mock import AsyncMock, MagicMock, patch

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


def _seed():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        db.add(User(id=1, name="Hari", email="hari@example.com", password_hash="h", preferred_language="ta"))
        db.add_all(
            [
                Job(
                    id=1,
                    title="Delivery & Van Driver",
                    company="Cauvery Logistics",
                    role_keywords="driver, delivery, van",
                    city="Trichy",
                    required_skills="Driving, LMV, Route Planning",
                    min_experience="0-2 years",
                    shift="full-time",
                    salary_min=16000,
                    salary_max=22000,
                    job_type="full-time",
                    description="Local delivery driving role in Trichy.",
                ),
                Job(
                    id=2,
                    title="Python Backend Developer",
                    company="Rockfort AI",
                    role_keywords="python developer, fastapi",
                    city="Trichy",
                    required_skills="Python, FastAPI, MySQL",
                    min_experience="1-2 years",
                    shift="full-time",
                    salary_min=20000,
                    salary_max=30000,
                    job_type="full-time",
                    description="Python APIs.",
                ),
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


def _jwt_headers() -> dict[str, str]:
    secret = get_settings().JWT_SECRET or "x" * 48
    tok = pyjwt.encode({"sub": "hari@example.com", "userId": 1}, secret, algorithm="HS384")
    return {"Authorization": f"Bearer {tok}"}


def test_complete_tamil_driver_interview_summary_recommend_and_apply():
    _seed()
    app.dependency_overrides[get_db] = _override_db
    headers = _jwt_headers()

    def _mock_java_apply(*_args, **kwargs):
        db = TestingSessionLocal()
        try:
            job_ids = kwargs["json"]["jobIds"]
            applied, skipped = [], []
            for jid in job_ids:
                exists = db.query(Application).filter_by(user_id=1, job_id=jid).first()
                if exists:
                    skipped.append(jid)
                else:
                    db.add(Application(user_id=1, job_id=jid, status="APPLIED"))
                    applied.append(jid)
            db.commit()
        finally:
            db.close()
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {
            "appliedCount": len(applied),
            "skippedCount": len(skipped),
            "appliedJobIds": applied,
            "skippedJobIds": skipped,
            "message": "ok",
        }
        return resp

    mock_java = AsyncMock()
    mock_java.post.side_effect = _mock_java_apply
    mock_java.__aenter__.return_value = mock_java
    mock_java.__aexit__.return_value = None

    try:
        with (
            patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")),
            patch("app.agent.tools.httpx.AsyncClient", return_value=mock_java),
        ):
            # 1. Ask for driver job in Trichy -> asks experience (no jobs yet)
            r1 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "எனக்கு திருச்சியில் டிரைவர் வேலை வேண்டும்.", "language": "ta"})
            d1 = r1.json()
            assert d1["jobs"] == []
            assert "அனுபவம்" in d1["reply"]

            # 2. Provide Tamil word number ("எனக்கு இரண்டு வருட அனுபவம் இருக்கு.") -> asks expected salary
            r2 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "எனக்கு இரண்டு வருட அனுபவம் இருக்கு.", "language": "ta", "search_context": d1["search_context"]})
            d2 = r2.json()
            assert d2["jobs"] == []
            assert "சம்பளம்" in d2["reply"]
            assert d2["search_context"]["collected"]["experience_years"] == 2

            # 3. Provide Tamil word salary ("இருபதாயிரம் ரூபாய்.") -> asks job type
            r3 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "இருபதாயிரம் ரூபாய்.", "language": "ta", "search_context": d2["search_context"]})
            d3 = r3.json()
            assert d3["jobs"] == []
            assert "Full-time" in d3["reply"]
            assert d3["search_context"]["collected"]["expected_salary"] == 20000

            # 4. Provide Full-time -> asks Driving Licence
            r4 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Full-time.", "language": "ta", "search_context": d3["search_context"]})
            d4 = r4.json()
            assert d4["jobs"] == []
            assert "Licence" in d4["reply"]

            # 5. Provide LMV -> asks final requirement confirmation before searching
            r5_confirm = client.post("/api/ai/agent/chat", headers=headers, json={"message": "LMV.", "language": "ta", "search_context": d4["search_context"]})
            d5c = r5_confirm.json()
            assert "இது சரியா?" in d5c["reply"]
            assert d5c["jobs"] == []

            # 5b. Confirm requirements -> shows requirement summary + actual MySQL driver job
            r5 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "ஆம்", "language": "ta", "search_context": d5c["search_context"]})
            d5 = r5.json()
            assert "உங்களுடைய வேலைத் தேவைகள்" in d5["reply"]
            assert "LMV" in d5["reply"]
            assert len(d5["jobs"]) == 1
            assert d5["jobs"][0]["title"] == "Delivery & Van Driver"

            # 6. Apply to first job ("முதல் வேலைக்கு Apply செய்யுங்கள்.") -> asks confirmation
            r6 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "முதல் வேலைக்கு Apply செய்யுங்கள்.", "language": "ta", "search_context": d5["search_context"]})
            d6 = r6.json()
            assert d6["requires_confirmation"] is True
            assert d6["pending_job_ids"] == [1]
            assert "உறுதிப்படுத்தவும்" in d6["reply"]

            # 7. Confirm -> submits via Java API -> success message in Tamil
            r7 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "ஆம்", "language": "ta", "confirm_apply": True, "pending_job_ids": d6["pending_job_ids"]})
            d7 = r7.json()
            assert d7["tool_used"] == "apply_to_jobs"
            assert d7["tool_result"]["applied_count"] == 1
            assert "வெற்றிகரமாக சமர்ப்பிக்கப்பட்டது" in d7["reply"]

            # 8. Dashboard shows real application
            dash = client.get("/api/ai/applications/my", headers=headers).json()
            assert dash["summary"]["total"] == 1
            assert dash["applications"][0]["title"] == "Delivery & Van Driver"

            # 9. Duplicate application is prevented
            r8 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "ஆம்", "language": "ta", "confirm_apply": True, "pending_job_ids": [1]})
            assert r8.json()["tool_result"]["skipped_count"] == 1
            assert "ஏற்கனவே விண்ணப்பித்துள்ளீர்கள்" in r8.json()["reply"]
    finally:
        app.dependency_overrides.clear()


def test_complete_english_driver_interview_flow():
    _seed()
    app.dependency_overrides[get_db] = _override_db
    headers = _jwt_headers()
    try:
        with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
            r1 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "I need a driver job in Trichy.", "language": "en"})
            assert "experience" in r1.json()["reply"].lower()
            r2 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "2 years", "language": "en", "search_context": r1.json()["search_context"]})
            assert "salary" in r2.json()["reply"].lower()
            r3 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "20000", "language": "en", "search_context": r2.json()["search_context"]})
            assert "full-time" in r3.json()["reply"].lower()
            r4 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Full-time", "language": "en", "search_context": r3.json()["search_context"]})
            assert "licence" in r4.json()["reply"].lower()
            r5_confirm = client.post("/api/ai/agent/chat", headers=headers, json={"message": "LMV", "language": "en", "search_context": r4.json()["search_context"]})
            d5c = r5_confirm.json()
            assert "is that correct?" in d5c["reply"].lower()
            assert d5c["jobs"] == []

            r5 = client.post("/api/ai/agent/chat", headers=headers, json={"message": "Yes", "language": "en", "search_context": d5c["search_context"]})
            d5 = r5.json()
            assert "Your job preferences:" in d5["reply"]
            assert len(d5["jobs"]) == 1
            assert "Which job would you like to apply for?" in d5["reply"]
    finally:
        app.dependency_overrides.clear()
