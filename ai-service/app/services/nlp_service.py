"""Job-domain NLP service backed by trained scikit-learn Intent, Language, and BIO NER models."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import joblib

from app.core.exceptions import AppException
from app.core.logging import get_logger
from scripts.train_nlp import (
    CITY_ALIASES,
    JOB_TYPE_ALIASES,
    ROLE_PHRASES,
    SKILL_ALIASES,
    extract_job_type,
    token_features,
    tokenize_text,
)

logger = get_logger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent
MODEL_DIR = BASE_DIR / "models" / "nlp"


class NLPService:
    """Loads trained NLP artifacts and parses English, Tamil, and Tanglish queries."""

    def __init__(self, model_dir: Path = MODEL_DIR) -> None:
        self.model_dir = model_dir
        self._intent_model = None
        self._language_model = None
        self._ner_model = None
        self._metadata: dict[str, Any] = {}

    def _ensure_loaded(self) -> None:
        if self._intent_model is not None:
            return
        intent_path = self.model_dir / "intent_model.joblib"
        lang_path = self.model_dir / "language_model.joblib"
        ner_path = self.model_dir / "ner_model.joblib"
        meta_path = self.model_dir / "metadata.json"

        if not (intent_path.exists() and lang_path.exists() and ner_path.exists()):
            raise AppException(
                message="NLP models are not trained yet. Run scripts/train_nlp.py first.",
                status_code=503,
                error="Model Not Ready",
            )

        self._intent_model = joblib.load(intent_path)
        self._language_model = joblib.load(lang_path)
        self._ner_model = joblib.load(ner_path)
        if meta_path.exists():
            with meta_path.open("r", encoding="utf-8") as f:
                self._metadata = json.load(f)
        logger.info("Loaded trained NLP models from %s", self.model_dir)

    def get_model_info(self) -> dict[str, Any]:
        self._ensure_loaded()
        return {
            "model_dir": str(self.model_dir),
            "classes": list(self._intent_model.classes_),
            "languages": list(self._language_model.classes_),
            "metadata": self._metadata,
        }

    def parse_query(self, text: str) -> dict[str, Any]:
        """Classify intent & language and extract structured job entities."""
        self._ensure_loaded()
        cleaned = text.strip()

        # 1. Intent prediction + probability
        intent_probs = self._intent_model.predict_proba([cleaned])[0]
        intent_idx = int(intent_probs.argmax())
        intent = str(self._intent_model.classes_[intent_idx])
        intent_conf = round(float(intent_probs[intent_idx]), 4)

        # 2. Language prediction + probability
        lang_probs = self._language_model.predict_proba([cleaned])[0]
        lang_idx = int(lang_probs.argmax())
        language = str(self._language_model.classes_[lang_idx])
        lang_conf = round(float(lang_probs[lang_idx]), 4)

        # 3. Token-level BIO NER prediction
        tokens = tokenize_text(cleaned)
        ner_tags: list[str] = []
        entity_confs: list[float] = []
        if tokens:
            feats = [token_features(tokens, i) for i in range(len(tokens))]
            probs_matrix = self._ner_model.predict_proba(feats)
            classes = self._ner_model.classes_
            for row in probs_matrix:
                best_i = int(row.argmax())
                ner_tags.append(str(classes[best_i]))
                entity_confs.append(float(row[best_i]))

        entities = self._decode_entities(cleaned, tokens, ner_tags)
        avg_entity_conf = (
            round(sum(entity_confs) / len(entity_confs), 4) if entity_confs else 0.0
        )

        return {
            "intent": intent,
            "job_role": entities["job_role"],
            "location": entities["location"],
            "experience_years": entities["experience_years"],
            "skills": entities["skills"],
            "salary_expectation": entities["salary_expectation"],
            "job_type": entities["job_type"],
            "language": language,
            "confidence": {
                "intent": intent_conf,
                "language": lang_conf,
                "entities": avg_entity_conf,
            },
            "raw_text": cleaned,
        }

    def _decode_entities(
        self, text: str, tokens: list[str], tags: list[str]
    ) -> dict[str, Any]:
        role_tokens: list[str] = []
        loc_tokens: list[str] = []
        skill_tokens: list[str] = []
        exp_tokens: list[str] = []
        sal_tokens: list[str] = []
        type_tokens: list[str] = []

        for tok, tag in zip(tokens, tags):
            if tag.endswith("-ROLE"):
                role_tokens.append(tok)
            elif tag.endswith("-LOC"):
                loc_tokens.append(tok)
            elif tag.endswith("-SKILL"):
                skill_tokens.append(tok)
            elif tag.endswith("-EXP"):
                exp_tokens.append(tok)
            elif tag.endswith("-SAL"):
                sal_tokens.append(tok)
            elif tag.endswith("-TYPE"):
                type_tokens.append(tok)

        # Normalize Location
        location = None
        for lt in loc_tokens:
            mapped = CITY_ALIASES.get(lt.lower())
            if mapped:
                location = mapped
                break
        if location is None and loc_tokens:
            location = loc_tokens[0].title()

        # Normalize Skills
        skills: list[str] = []
        seen_skills: set[str] = set()
        for st in skill_tokens:
            mapped = SKILL_ALIASES.get(st.lower(), st)
            if mapped.lower() not in seen_skills:
                seen_skills.add(mapped.lower())
                skills.append(mapped)

        # Also check known skill aliases in role tokens (e.g., "Python developer")
        for rt in role_tokens:
            mapped = SKILL_ALIASES.get(rt.lower())
            if mapped and mapped.lower() not in seen_skills:
                seen_skills.add(mapped.lower())
                skills.append(mapped)

        # Normalize Job Role
        job_role = None
        role_phrase_candidate = " ".join(role_tokens).lower()
        lower_text = text.lower()
        for phrase, canonical in ROLE_PHRASES:
            if phrase in role_phrase_candidate or phrase in lower_text:
                job_role = canonical
                break
        if job_role is None and role_tokens:
            job_role = " ".join(role_tokens).title()

        # Normalize Experience Years
        experience_years = self._parse_experience(exp_tokens)

        # Normalize Salary
        salary_expectation = self._parse_salary(sal_tokens)

        # Normalize Job Type
        job_type = extract_job_type(text)
        if job_type is None:
            for tt in type_tokens:
                mapped = JOB_TYPE_ALIASES.get(tt.lower())
                if mapped:
                    job_type = mapped
                    break

        return {
            "job_role": job_role,
            "location": location,
            "experience_years": experience_years,
            "skills": skills,
            "salary_expectation": salary_expectation,
            "job_type": job_type,
        }

    @staticmethod
    def _parse_experience(exp_tokens: list[str]) -> float | int | None:
        if not exp_tokens:
            return None
        joined = " ".join(exp_tokens).lower()
        if "fresher" in joined or "பிரஷர்" in joined:
            return 0
        m = re.search(r"(\d+(?:\.\d+)?)", joined)
        if not m:
            return None
        val = float(m.group(1))
        return int(val) if val.is_integer() else val

    @staticmethod
    def _parse_salary(sal_tokens: list[str]) -> int | None:
        if not sal_tokens:
            return None
        for tok in sal_tokens:
            lower = tok.lower().replace(",", "")
            m = re.fullmatch(r"(\d+)(k)?", lower)
            if m:
                val = int(m.group(1))
                if m.group(2) or val < 500:
                    val *= 1000
                return val
        return None


nlp_service = NLPService()
