"""Regression & verification tests for all 9 AI-human interaction fixes."""

from unittest.mock import patch

from app.db.session import SessionLocal
from app.services.job_matching_service import MatchCriteria, search_and_rank_jobs
from app.services.nlp_service import nlp_service
from app.services.qwen_service import qwen_service
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_role_extraction_for_driver_cook_electrician_and_no_qwen_override():
    # TEST 1-4: Driver, Cook, Electrician in EN and Tanglish
    cases = [
        ("I need a Driver job in Trichy.", "Driver", "Trichy"),
        ("Enakku driver velai venum.", "Driver", None),
        ("I want a cooking job.", "Cook", None),
        ("I need an electrician job in Chennai.", "Electrician", "Chennai"),
        ("Enakku electrician job venum.", "Electrician", None),
    ]
    for query, exp_role, exp_loc in cases:
        res = nlp_service.parse_query(query)
        assert res["job_role"] == exp_role, f"Failed for {query}: {res}"
        if exp_loc:
            assert res["location"] == exp_loc, f"Failed location for {query}: {res}"

    # Verify Qwen cannot override a deterministic NLP role (e.g. Driver -> IT)
    nlp_res = nlp_service.parse_query("I want a Driver job.")
    normalized = qwen_service._normalize_llm_output(
        {
            "intent": "search_jobs",
            "language": "English",
            "entities": {"job_role": "IT", "location": None},
            "tool_call": {"name": "search_jobs", "arguments": {}},
            "reply": "Searching IT jobs.",
        },
        nlp_res,
    )
    assert normalized["entities"]["job_role"] == "Driver"


def test_one_shot_driver_extraction_and_location_correction():
    # TEST 5: Full requirement extraction in one message
    with patch("app.services.qwen_service.httpx.AsyncClient", side_effect=RuntimeError("offline")):
        r1 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "I want a Driver job, 2 years experience, ₹20,000 salary, full-time, HMV licence.",
                "language": "en",
            },
        )
        assert r1.status_code == 200
        d1 = r1.json()
        collected = d1["search_context"]["collected"]
        assert collected["job_role"] == "Driver"
        assert collected["experience_years"] == 2
        assert collected["expected_salary"] == 20000
        assert collected["job_type"] == "full-time"
        assert collected["driving_licence"] == "HMV"
        # Only location is missing
        assert d1["search_context"]["pending_question"] == "location"

        # Provide Trichy -> triggers confirmation summary (ISSUE 7)
        r2 = client.post(
            "/api/ai/agent/chat",
            json={"message": "Trichy", "language": "en", "search_context": d1["search_context"]},
        )
        d2 = r2.json()
        assert d2["search_context"]["awaiting_requirement_confirmation"] is True
        assert "Driver" in d2["reply"]
        assert "Trichy" in d2["reply"]
        assert "HMV" in d2["reply"]
        assert "Is that correct?" in d2["reply"]

        # TEST 6: Change location from Trichy to Chennai -> updates ONLY location
        r3 = client.post(
            "/api/ai/agent/chat",
            json={
                "message": "Change my location from Trichy to Chennai.",
                "language": "en",
                "search_context": d2["search_context"],
            },
        )
        d3 = r3.json()
        c3 = d3["search_context"]["collected"]
        assert c3["location"] == "Chennai"
        assert c3["job_role"] == "Driver"
        assert c3["experience_years"] == 2
        assert c3["expected_salary"] == 20000
        assert c3["driving_licence"] == "HMV"


def test_real_mysql_driver_search_never_recommends_it_support_and_explains_location_salary():
    # TEST 7 & Real MySQL DB check
    db = SessionLocal()
    try:
        res = search_and_rank_jobs(
            db,
            MatchCriteria(
                job_role="Driver",
                location="Trichy",
                skills=["Driving"],
                experience_years=2,
                salary_expectation=20000,
                job_type="full-time",
                driving_licence="HMV",
            ),
        )
        titles = [j["title"] for j in res["jobs"]]
        assert "IT Support Technician" not in titles
        assert "Delivery Van Driver" in titles
        assert res["exact_location_count"] >= 1
        assert res["jobs"][0]["city"] == "Trichy"
    finally:
        db.close()
