"""Trainable JobSanthai NLP pipeline (Intent, Language, and Token-level BIO NER)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "data" / "nlp_training_data.json"
MODEL_DIR = BASE_DIR / "models" / "nlp"

# Canonical normalizers for Tamil / Tanglish / English entity surface forms
CITY_ALIASES: dict[str, str] = {
    "trichy": "Trichy",
    "tiruchirappalli": "Trichy",
    "திருச்சி": "Trichy",
    "திருச்சியில்": "Trichy",
    "chennai": "Chennai",
    "சென்னை": "Chennai",
    "சென்னையில்": "Chennai",
    "madurai": "Madurai",
    "மதுரை": "Madurai",
    "மதுரையில்": "Madurai",
    "thanjavur": "Thanjavur",
    "tanjore": "Thanjavur",
    "தஞ்சாவூர்": "Thanjavur",
    "தஞ்சாவூரில்": "Thanjavur",
    "coimbatore": "Coimbatore",
    "kovai": "Coimbatore",
    "கோயம்புத்தூர்": "Coimbatore",
    "கோயம்புத்தூரில்": "Coimbatore",
    "karur": "Karur",
    "கரூர்": "Karur",
    "கரூரில்": "Karur",
    "salem": "Salem",
    "சேலம்": "Salem",
    "சேலத்தில்": "Salem",
    "pudukkottai": "Pudukkottai",
    "புதுக்கோட்டை": "Pudukkottai",
    "புதுக்கோட்டையில்": "Pudukkottai",
    "bangalore": "Bangalore",
    "bengaluru": "Bangalore",
    "பெங்களூர்": "Bangalore",
}

SKILL_ALIASES: dict[str, str] = {
    "python": "Python",
    "பைதான்": "Python",
    "flutter": "Flutter",
    "பிளட்டர்": "Flutter",
    "dart": "Dart",
    "java": "Java",
    "ஜாவா": "Java",
    "spring": "Spring Boot",
    "react": "React",
    "html": "HTML",
    "css": "CSS",
    "javascript": "JavaScript",
    "sql": "SQL",
    "mysql": "MySQL",
    "எஸ்க்யூஎல்": "SQL",
    "fastapi": "FastAPI",
    "kotlin": "Kotlin",
    "android": "Android",
    "tally": "Tally",
    "டேலி": "Tally",
    "gst": "GST",
    "firebase": "Firebase",
    "excel": "Excel",
    "testing": "Manual Testing",
    "driving": "Driving",
    "டிரைவர்": "Driving",
    "driver": "Driving",
    "cooking": "Cooking",
    "சமையல்": "Cooking",
    "samayal": "Cooking",
    "electrician": "Electrical",
    "எலக்ட்ரீஷியன்": "Electrical",
    "electrical": "Electrical",
    "plumber": "Plumbing",
    "mechanic": "Mechanic",
    "carpenter": "Carpentry",
    "welder": "Welding",
}

ROLE_PHRASES: list[tuple[str, str]] = [
    ("python developer", "Python Developer"),
    ("பைதான் டெவலப்பர்", "Python Developer"),
    ("flutter developer", "Flutter Developer"),
    ("பிளட்டர் டெவலப்பர்", "Flutter Developer"),
    ("java developer", "Java Developer"),
    ("java backend developer", "Java Developer"),
    ("ஜாவா டெவலப்பர்", "Java Developer"),
    ("web developer", "Web Developer"),
    ("வெப் டெவலப்பர்", "Web Developer"),
    ("android developer", "Android Developer"),
    ("data entry", "Data Entry"),
    ("டேட்டா என்ட்ரி", "Data Entry"),
    ("qa tester", "QA Tester"),
    ("customer support", "Customer Support"),
    ("வாடிக்கையாளர் சேவை", "Customer Support"),
    ("digital marketing", "Digital Marketing"),
    ("it support", "IT Support"),
    ("ஐடி சப்போர்ட்", "IT Support"),
    ("sales executive", "Sales Executive"),
    ("accountant", "Accountant"),
    ("கணக்காளர்", "Accountant"),
    ("trainer", "Trainer"),
    ("driver", "Driver"),
    ("டிரைவர்", "Driver"),
    ("cook", "Cook"),
    ("சமையல்", "Cook"),
    ("samayal", "Cook"),
    ("electrician", "Electrician"),
    ("எலக்ட்ரீஷியன்", "Electrician"),
    ("plumber", "Plumber"),
    ("பிளம்பர்", "Plumber"),
    ("mechanic", "Mechanic"),
    ("மெக்கானிக்", "Mechanic"),
    ("carpenter", "Carpenter"),
    ("welder", "Welder"),
    ("delivery", "Delivery"),
    ("டெலிவரி", "Delivery"),
    ("security", "Security Guard"),
    ("nurse", "Nurse"),
    ("staff nurse", "Nurse"),
    ("pharmacist", "Pharmacist"),
    ("lab technician", "Lab Technician"),
    ("cnc operator", "CNC Operator"),
    ("quality inspector", "Quality Control Inspector"),
    ("production supervisor", "Production Supervisor"),
    ("warehouse executive", "Warehouse Executive"),
    ("forklift operator", "Forklift Operator"),
    ("fleet coordinator", "Fleet Coordinator"),
    ("chef", "Cook"),
    ("restaurant captain", "Restaurant Captain"),
    ("housekeeping", "Housekeeping Supervisor"),
    ("retail associate", "Retail Store Associate"),
    ("teacher", "Teacher"),
    ("tailor", "Tailor"),
    ("cashier", "Cashier"),
    ("receptionist", "Receptionist"),
]

JOB_TYPE_ALIASES: dict[str, str] = {
    "full-time": "full-time",
    "full time": "full-time",
    "fulltime": "full-time",
    "முழு நேரம்": "full-time",
    "முழு": "full-time",
    "part-time": "part-time",
    "part time": "part-time",
    "parttime": "part-time",
    "பகுதி நேரம்": "part-time",
    "பகுதி": "part-time",
    "internship": "internship",
    "intern": "internship",
    "இன்டர்ன்ஷிப்": "internship",
    "fresher": "fresher",
    "பிரஷர்": "fresher",
}

_JOB_TYPE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\bfull[\s\-_]*time\b|\bfull[\s\-_]*ah\b|\bpermanent\b|முழு\s*நேர|முழு",
            re.IGNORECASE,
        ),
        "full-time",
    ),
    (
        re.compile(
            r"\bpart[\s\-_]*time\b|\bpart[\s\-_]*ah\b|பகுதி\s*நேர|பகுதி",
            re.IGNORECASE,
        ),
        "part-time",
    ),
    (re.compile(r"\bintern(?:ship)?\b|இன்டர்ன்ஷிப்", re.IGNORECASE), "internship"),
    (re.compile(r"\bfresher\b|பிரஷர்", re.IGNORECASE), "fresher"),
]


def extract_job_type(text: str) -> str | None:
    """Extract normalized job_type; picks latest mention to handle 'X to Y' corrections."""
    if not text:
        return None
    best_pos = -1
    best_val: str | None = None
    for pat, canonical in _JOB_TYPE_PATTERNS:
        for m in pat.finditer(text):
            if m.start() >= best_pos:
                best_pos = m.start()
                best_val = canonical
    return best_val

TOKEN_PATTERN = re.compile(r"[\w\u0B80-\u0BFF]+(?:-[\w\u0B80-\u0BFF]+)?", re.UNICODE)


def tokenize_text(text: str) -> list[str]:
    """Tokenize English, Tamil Unicode, and hyphenated Tanglish words."""
    raw_tokens = TOKEN_PATTERN.findall(text)
    tokens: list[str] = []
    for tok in raw_tokens:
        # Split Tanglish locative/case suffixes like Trichy-la, skills-ku, job-ku
        if "-" in tok and tok.lower() not in {"full-time", "part-time"}:
            parts = tok.split("-", 1)
            if parts[0]:
                tokens.append(parts[0])
            if parts[1]:
                tokens.append(f"-{parts[1]}")
        else:
            tokens.append(tok)
    return tokens


def token_features(tokens: list[str], idx: int) -> dict[str, Any]:
    """Extract rich lexical & contextual features for BIO sequence tagging."""
    tok = tokens[idx]
    lower = tok.lower()
    prev_tok = tokens[idx - 1].lower() if idx > 0 else "<BOS>"
    next_tok = tokens[idx + 1].lower() if idx + 1 < len(tokens) else "<EOS>"
    has_tamil = any("\u0B80" <= ch <= "\u0BFF" for ch in tok)

    return {
        "word.lower": lower,
        "word.isupper": tok.isupper(),
        "word.istitle": tok.istitle(),
        "word.isdigit": tok.isdigit(),
        "word.has_digit": any(c.isdigit() for c in tok),
        "word.has_tamil": has_tamil,
        "word.prefix2": lower[:2],
        "word.prefix3": lower[:3],
        "word.suffix2": lower[-2:],
        "word.suffix3": lower[-3:],
        "word.is_k_salary": bool(re.fullmatch(r"\d+k", lower)),
        "prev.lower": prev_tok,
        "next.lower": next_tok,
        "next.is_tanglish_loc": next_tok in {"-la", "-il", "la"},
        "next.is_exp_unit": next_tok in {"year", "years", "yr", "yrs", "வருடம்", "ஆண்டு"},
        "prev.is_exp_num": prev_tok.isdigit(),
        "next.is_sal_unit": next_tok in {"salary", "sambalam", "சம்பளம்", "சம்பளத்தில்"},
    }


def _annotate_tokens_bio(text: str, entities: dict[str, Any]) -> list[str]:
    """Generate BIO tags for training tokens from dataset entity annotations."""
    tokens = tokenize_text(text)
    tags = ["O"] * len(tokens)
    lower_tokens = [t.lower() for t in tokens]

    # 1. Location
    loc = entities.get("location")
    if loc:
        for i, lt in enumerate(lower_tokens):
            if CITY_ALIASES.get(lt) == loc or lt == loc.lower():
                tags[i] = "B-LOC"

    # 2. Job Role (phrase match)
    role = entities.get("job_role")
    if role:
        role_words = role.lower().split()
        for i, lt in enumerate(lower_tokens):
            if tags[i] == "O" and lt in role_words:
                tags[i] = "B-ROLE" if (i == 0 or tags[i - 1] not in {"B-ROLE", "I-ROLE"}) else "I-ROLE"
            elif tags[i] == "O" and lt in {"டெவலப்பர்", "வேலை", "கணக்காளர்", "சப்போர்ட்"} and any(
                CITY_ALIASES.get(t) or SKILL_ALIASES.get(t) for t in lower_tokens
            ):
                if lt in {"டெவலப்பர்", "கணக்காளர்", "சப்போர்ட்"}:
                    tags[i] = "I-ROLE" if (i > 0 and tags[i - 1] in {"B-ROLE", "I-ROLE"}) else "B-ROLE"

    # 3. Skills
    skills = [s.lower() for s in (entities.get("skills") or [])]
    for i, lt in enumerate(lower_tokens):
        mapped = SKILL_ALIASES.get(lt, "").lower()
        if tags[i] == "O" and (lt in skills or (mapped and mapped in skills)):
            tags[i] = "B-SKILL"

    # 4. Experience
    exp = entities.get("experience_years")
    if exp is not None:
        exp_str = str(int(exp)) if float(exp).is_integer() else str(exp)
        for i, lt in enumerate(lower_tokens):
            if lt == exp_str and i + 1 < len(lower_tokens) and lower_tokens[i + 1] in {
                "year", "years", "yr", "yrs", "வருடம்", "ஆண்டு"
            }:
                tags[i] = "B-EXP"
                tags[i + 1] = "I-EXP"
            elif exp == 0 and lt in {"fresher", "பிரஷர்"}:
                tags[i] = "B-EXP"

    # 5. Salary
    sal = entities.get("salary_expectation")
    if sal is not None:
        sal_k = f"{sal // 1000}k" if sal % 1000 == 0 else ""
        for i, lt in enumerate(lower_tokens):
            if tags[i] == "O" and (lt == str(sal) or (sal_k and lt == sal_k)):
                tags[i] = "B-SAL"

    # 6. Job Type
    jtype = entities.get("job_type")
    if jtype:
        for i, lt in enumerate(lower_tokens):
            if tags[i] == "O" and JOB_TYPE_ALIASES.get(lt) == jtype:
                tags[i] = "B-TYPE"

    return tags


def _build_text_pipeline(C: float = 5.0, class_weight: str | None = None) -> Pipeline:
    return Pipeline(
        [
            (
                "features",
                FeatureUnion(
                    [
                        ("word_tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                        (
                            "char_tfidf",
                            TfidfVectorizer(
                                analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True
                            ),
                        ),
                    ]
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    C=C, max_iter=1000, class_weight=class_weight, random_state=42
                ),
            ),
        ]
    )


def train_and_save(
    dataset_path: Path = DATASET_PATH,
    model_dir: Path = MODEL_DIR,
    test_size: float = 0.2,
) -> dict[str, Any]:
    """Train Intent, Language, and BIO NER models, evaluate, and save artifacts."""
    with dataset_path.open("r", encoding="utf-8") as f:
        records = json.load(f)

    texts = [r["text"] for r in records]
    intents = [r["intent"] for r in records]
    languages = [r["language"] for r in records]

    # Train/Validation split (stratified on intent)
    idx_train, idx_val = train_test_split(
        list(range(len(records))),
        test_size=test_size,
        random_state=42,
        stratify=intents,
    )

    X_train = [texts[i] for i in idx_train]
    X_val = [texts[i] for i in idx_val]
    y_int_train = [intents[i] for i in idx_train]
    y_int_val = [intents[i] for i in idx_val]
    y_lang_train = [languages[i] for i in idx_train]
    y_lang_val = [languages[i] for i in idx_val]

    # 1. Intent Classifier
    intent_model = _build_text_pipeline(C=5.0, class_weight="balanced")
    intent_model.fit(X_train, y_int_train)
    int_preds = intent_model.predict(X_val)
    intent_acc = float(accuracy_score(y_int_val, int_preds))

    # 2. Language Classifier
    language_model = _build_text_pipeline(C=5.0, class_weight="balanced")
    language_model.fit(X_train, y_lang_train)
    lang_preds = language_model.predict(X_val)
    language_acc = float(accuracy_score(y_lang_val, lang_preds))

    # 3. Token-level BIO NER Model
    ner_X_train, ner_y_train = [], []
    for i in idx_train:
        toks = tokenize_text(records[i]["text"])
        tags = _annotate_tokens_bio(records[i]["text"], records[i]["entities"])
        for t_idx in range(len(toks)):
            ner_X_train.append(token_features(toks, t_idx))
            ner_y_train.append(tags[t_idx])

    ner_X_val, ner_y_val = [], []
    for i in idx_val:
        toks = tokenize_text(records[i]["text"])
        tags = _annotate_tokens_bio(records[i]["text"], records[i]["entities"])
        for t_idx in range(len(toks)):
            ner_X_val.append(token_features(toks, t_idx))
            ner_y_val.append(tags[t_idx])

    ner_pipeline = Pipeline(
        [
            ("vec", DictVectorizer(sparse=True)),
            ("clf", LogisticRegression(C=3.0, max_iter=1000, class_weight="balanced", random_state=42)),
        ]
    )
    ner_pipeline.fit(ner_X_train, ner_y_train)
    ner_preds = ner_pipeline.predict(ner_X_val)
    ner_token_acc = float(accuracy_score(ner_y_val, ner_preds))

    # Refit on 100% of dataset for final saved production artifacts
    intent_model.fit(texts, intents)
    language_model.fit(texts, languages)

    ner_X_all = ner_X_train + ner_X_val
    ner_y_all = ner_y_train + ner_y_val
    ner_pipeline.fit(ner_X_all, ner_y_all)

    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(intent_model, model_dir / "intent_model.joblib")
    joblib.dump(language_model, model_dir / "language_model.joblib")
    joblib.dump(ner_pipeline, model_dir / "ner_model.joblib")

    metrics = {
        "dataset_size": len(records),
        "train_size": len(idx_train),
        "val_size": len(idx_val),
        "intent_val_accuracy": round(intent_acc, 4),
        "language_val_accuracy": round(language_acc, 4),
        "ner_token_val_accuracy": round(ner_token_acc, 4),
        "intent_report": classification_report(y_int_val, int_preds, zero_division=0),
    }
    with (model_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "dataset_size": metrics["dataset_size"],
                "train_size": metrics["train_size"],
                "val_size": metrics["val_size"],
                "intent_val_accuracy": metrics["intent_val_accuracy"],
                "language_val_accuracy": metrics["language_val_accuracy"],
                "ner_token_val_accuracy": metrics["ner_token_val_accuracy"],
            },
            f,
            indent=2,
        )

    return metrics


if __name__ == "__main__":
    results = train_and_save()
    print("=== JobSanthai NLP Training Complete ===")
    print(f"Dataset size          : {results['dataset_size']} (train={results['train_size']}, val={results['val_size']})")
    print(f"Intent Val Accuracy   : {results['intent_val_accuracy']:.2%}")
    print(f"Language Val Accuracy : {results['language_val_accuracy']:.2%}")
    print(f"NER Token Val Accuracy: {results['ner_token_val_accuracy']:.2%}")
    print("\nIntent Classification Report (Validation):")
    print(results["intent_report"])
