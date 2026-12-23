"""Tests for dynamic Tamil <-> English language switching and context preservation."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_tamil_to_english_and_english_to_tamil_switching_preserves_context():
    with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
        # 1. Start in Tamil (even with language="ta" UI hint)
        r1 = client.post(
            "/api/ai/agent/chat",
            json={"message": "எனக்கு திருச்சியில் டிரைவர் வேலை வேண்டும்.", "language": "ta"},
        )
        d1 = r1.json()
        assert d1["language"] == "Tamil"
        assert "அனுபவம்" in d1["reply"]
        assert d1["search_context"]["collected"]["job_role"] == "Driver"
        assert d1["search_context"]["collected"]["location"] == "Trichy"

        # 2. Continue in Tamil
        r2 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "எனக்கு இரண்டு வருட அனுபவம் உள்ளது.",
                "language": "ta",
                "search_context": d1["search_context"],
            },
        )
        d2 = r2.json()
        assert d2["language"] == "Tamil"
        assert "சம்பளம்" in d2["reply"]
        assert d2["search_context"]["collected"]["experience_years"] == 2

        # 3. User switches to English even though client still sends language="ta"
        r3 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "I am expecting 20,000 rupees per month.",
                "language": "ta",
                "search_context": d2["search_context"],
            },
        )
        d3 = r3.json()
        assert d3["language"] == "English"
        assert "full-time" in d3["reply"].lower()
        # Context preserved across language switch
        assert d3["search_context"]["collected"]["job_role"] == "Driver"
        assert d3["search_context"]["collected"]["location"] == "Trichy"
        assert d3["search_context"]["collected"]["experience_years"] == 2
        assert d3["search_context"]["collected"]["expected_salary"] == 20000

        # 4. Short neutral reply ("Full time.") stays in English (newly switched active language)
        r4 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "Full time.",
                "language": "ta",
                "search_context": d3["search_context"],
            },
        )
        d4 = r4.json()
        assert d4["language"] == "English"
        assert "licence" in d4["reply"].lower()

        # 5. User switches back to Tamil -> response switches back to Tamil
        r5 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "என்னிடம் LMV ஓட்டுநர் உரிமம் உள்ளது.",
                "language": "ta",
                "search_context": d4["search_context"],
            },
        )
        d5 = r5.json()
        assert d5["language"] == "Tamil"
        assert "இது சரியா?" in d5["reply"]
        assert d5["search_context"]["collected"]["driving_licence"] == "LMV"


def test_manual_language_selector_switches_continue_same_conversation_without_reset():
    with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
        # Scenario A: Tamil start -> Cook in Trichy -> selector switched to English -> "2 years"
        r1 = client.post(
            "/api/ai/agent/chat",
            json={"message": "எனக்கு திருச்சியில் சமையல் வேலை வேண்டும்.", "language": "ta"},
        )
        d1 = r1.json()
        assert d1["language"] == "Tamil"
        assert d1["search_context"]["collected"]["job_role"] == "Cook"
        assert d1["search_context"]["collected"]["location"] == "Trichy"

        # User toggles language selector from 'ta' to 'en' and sends short neutral "2 years"
        r2 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "2 years",
                "language": "en",
                "search_context": d1["search_context"],
            },
        )
        d2 = r2.json()
        assert d2["language"] == "English"
        assert "salary" in d2["reply"].lower()
        assert d2["search_context"]["collected"]["job_role"] == "Cook"
        assert d2["search_context"]["collected"]["location"] == "Trichy"
        assert d2["search_context"]["collected"]["experience_years"] == 2

        # Switch back to Tamil at salary question -> continues at job_type in Tamil
        r3 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "20000",
                "language": "ta",
                "search_context": d2["search_context"],
            },
        )
        d3 = r3.json()
        assert d3["language"] == "Tamil"
        assert "Full-time" in d3["reply"]
        assert d3["search_context"]["collected"]["expected_salary"] == 20000
        assert d3["search_context"]["collected"]["job_role"] == "Cook"
        assert d3["search_context"]["collected"]["location"] == "Trichy"

        # Switch back to English again -> continues from Full-time to confirmation in English
        r4 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "Full-time",
                "language": "en",
                "search_context": d3["search_context"],
            },
        )
        d4 = r4.json()
        assert d4["language"] == "English"
        assert "is that correct?" in d4["reply"].lower()
        assert d4["search_context"]["collected"]["job_role"] == "Cook"
        assert d4["search_context"]["collected"]["location"] == "Trichy"
        assert d4["search_context"]["collected"]["experience_years"] == 2
        assert d4["search_context"]["collected"]["expected_salary"] == 20000
        assert d4["search_context"]["collected"]["job_type"] == "full-time"
