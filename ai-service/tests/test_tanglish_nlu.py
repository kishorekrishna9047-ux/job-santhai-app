"""Tests for Tamil, English, and Tanglish NLU, semantic intents, and state management."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_all_12_tanglish_and_natural_expressions():
    with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
        # 12. "Enakku cooking field la job venum." -> Cook
        r12 = client.post("/api/ai/agent/chat", json={"message": "Enakku cooking field la job venum."})
        d12 = r12.json()
        assert d12["search_context"]["collected"]["job_role"] == "Cook"

        # 8. "Location Chennai ku change pannu." -> updates only location
        r8 = client.post(
            "/api/ai/agent/chat",
            json={"message": "Location Chennai ku change pannu.", "search_context": d12["search_context"]},
        )
        d8 = r8.json()
        assert d8["search_context"]["collected"]["location"] == "Chennai"
        assert d8["search_context"]["collected"]["job_role"] == "Cook"
        assert d8["search_context"]["semantic_intent"] == "CHANGE_PREFERENCE"

        # 7. "Rendu varusham experience irukku." -> experience_years = 2
        r7 = client.post(
            "/api/ai/agent/chat",
            json={"message": "Rendu varusham experience irukku.", "search_context": d8["search_context"]},
        )
        d7 = r7.json()
        assert d7["search_context"]["collected"]["experience_years"] == 2

        # 6. "Salary 15k expect panren." -> expected_salary = 15000
        r6 = client.post(
            "/api/ai/agent/chat",
            json={"message": "Salary 15k expect panren.", "search_context": d7["search_context"]},
        )
        d6 = r6.json()
        assert d6["search_context"]["collected"]["expected_salary"] == 15000

        # 1. "Full ah work pannanum." -> job_type = full-time
        r1 = client.post(
            "/api/ai/agent/chat",
            json={"message": "Full ah work pannanum.", "search_context": d6["search_context"]},
        )
        d1 = r1.json()
        assert d1["search_context"]["collected"]["job_type"] == "full-time"
        assert d1["search_context"]["conversation_stage"] == "REQUIREMENT_CONFIRMATION"

        # 9. "Job type full-time la irundhu part-time ku change pannu." -> updates job_type to part-time
        r9 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "Job type full-time la irundhu part-time ku change pannu.",
                "search_context": d1["search_context"],
            },
        )
        d9 = r9.json()
        assert d9["search_context"]["collected"]["job_type"] == "part-time"
        assert d9["search_context"]["collected"]["job_role"] == "Cook"
        assert d9["search_context"]["collected"]["expected_salary"] == 15000

        # 2. "Enakku part-time job venum." -> job_type = part-time
        r2 = client.post("/api/ai/agent/chat", json={"message": "Enakku part-time job venum."})
        assert r2.json()["search_context"]["collected"]["job_type"] == "part-time"

        # Mock recommendation context for 3, 4, 5, 10, 11
        rec_ctx = {
            "active_language": "English",
            "conversation_stage": "JOB_RECOMMENDATION",
            "collected": {"job_role": "Cook", "location": "Chennai", "expected_salary": 15000},
            "recommended_job_ids": [1, 2, 3],
            "recommended_jobs": [
                {"id": 1, "title": "Junior Flutter Developer", "company": "Cauvery Tech Solutions", "city": "Trichy"},
                {"id": 2, "title": "Java Spring Boot Trainee", "company": "Rockfort Software Labs", "city": "Trichy"},
                {"id": 3, "title": "Flutter App Intern", "company": "Srirangam Digital Studio", "city": "Trichy"},
            ],
            "offset": 0,
            "limit": 5,
            "requirements_confirmed": True,
        }

        # 3. "Vera job sollu." -> NEXT_JOB
        r3 = client.post("/api/ai/agent/chat", json={"message": "Vera job sollu.", "search_context": rec_ctx})
        assert r3.json()["search_context"]["semantic_intent"] == "NEXT_JOB"
        assert r3.json()["tool_used"] == "search_jobs"

        # 4. "Innum rendu job kaatu." -> NEXT_JOB
        r4 = client.post("/api/ai/agent/chat", json={"message": "Innum rendu job kaatu.", "search_context": rec_ctx})
        assert r4.json()["search_context"]["semantic_intent"] == "NEXT_JOB"
        assert r4.json()["tool_used"] == "search_jobs"

        # 5. "Second job apply pannu." -> SELECT_JOB (position 2 -> id=2)
        r5 = client.post("/api/ai/agent/chat", json={"message": "Second job apply pannu.", "user_id": 1, "search_context": rec_ctx})
        assert r5.json()["search_context"]["semantic_intent"] == "SELECT_JOB"
        assert r5.json()["pending_job_ids"] == [2]
        assert r5.json()["requires_confirmation"] is True

        # 10. "I don't want this job." -> DENY
        r10 = client.post("/api/ai/agent/chat", json={"message": "I don't want this job.", "search_context": rec_ctx})
        assert r10.json()["search_context"]["semantic_intent"] == "DENY"
        assert "skipped" in r10.json()["reply"].lower()

        # 11. "Show me another job in Trichy." -> NEXT_JOB + location=Trichy
        r11 = client.post("/api/ai/agent/chat", json={"message": "Show me another job in Trichy.", "search_context": rec_ctx})
        assert r11.json()["search_context"]["semantic_intent"] == "NEXT_JOB"
        assert r11.json()["search_context"]["collected"]["location"] == "Trichy"
        assert r11.json()["tool_used"] == "search_jobs"
