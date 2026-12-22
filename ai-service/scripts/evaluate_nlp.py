"""Evaluate saved NLP models on unseen English, Tamil, and Tanglish queries."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.services.nlp_service import nlp_service

UNSEEN_TESTS = [
    {
        "text": "Enakku Trichy-la Python developer job venum, 2 years experience irukku.",
        "expected_intent": "search_jobs",
        "expected_language": "Tanglish",
        "expected_role": "Python Developer",
        "expected_location": "Trichy",
        "expected_exp": 2,
    },
    {
        "text": "Looking for a Java developer role in Madurai with 3 years experience and 25000 salary",
        "expected_intent": "search_jobs",
        "expected_language": "English",
        "expected_role": "Java Developer",
        "expected_location": "Madurai",
        "expected_exp": 3,
    },
    {
        "text": "சென்னையில் பிளட்டர் டெவலப்பர் வேலை வேண்டும்",
        "expected_intent": "search_jobs",
        "expected_language": "Tamil",
        "expected_role": "Flutter Developer",
        "expected_location": "Chennai",
        "expected_exp": None,
    },
    {
        "text": "Please analyze my resume and suggest missing skills",
        "expected_intent": "analyze_resume",
        "expected_language": "English",
        "expected_role": None,
        "expected_location": None,
        "expected_exp": None,
    },
    {
        "text": "Naan apply panna jobs status enna aachu?",
        "expected_intent": "check_status",
        "expected_language": "Tanglish",
        "expected_role": None,
        "expected_location": None,
        "expected_exp": None,
    },
    {
        "text": "என் திறமைக்கு பொருத்தமான வேலைகளைக் காட்டுங்கள்",
        "expected_intent": "match_jobs",
        "expected_language": "Tamil",
        "expected_role": None,
        "expected_location": None,
        "expected_exp": None,
    },
]


def main() -> None:
    intent_hits = 0
    lang_hits = 0
    for idx, case in enumerate(UNSEEN_TESTS, start=1):
        out = nlp_service.parse_query(case["text"])
        i_ok = out["intent"] == case["expected_intent"]
        l_ok = out["language"] == case["expected_language"]
        intent_hits += int(i_ok)
        lang_hits += int(l_ok)
        print(f"\n--- Unseen Test {idx} ---")
        print(f"Input : {case['text']}")
        print(f"Output: {json.dumps(out, ensure_ascii=False)}")
        print(f"Intent Match={i_ok}, Language Match={l_ok}")

    total = len(UNSEEN_TESTS)
    print("\n=== Unseen Evaluation Summary ===")
    print(f"Intent Accuracy  : {intent_hits}/{total} ({intent_hits / total:.2%})")
    print(f"Language Accuracy: {lang_hits}/{total} ({lang_hits / total:.2%})")


if __name__ == "__main__":
    main()
