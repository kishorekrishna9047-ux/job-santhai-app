"""Bilingual Tamil + Indian English Neural TTS service using edge-tts."""

from __future__ import annotations

import re

import edge_tts

from app.core.exceptions import AppException
from app.core.logging import get_logger

logger = get_logger(__name__)

TAMIL_VOICE = "ta-IN-PallaviNeural"
ENGLISH_VOICE = "en-IN-NeerjaNeural"

_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
_LATIN_RE = re.compile(r"[A-Za-z]")


def split_bilingual_segments(text: str, hint_language: str = "en") -> list[tuple[str, str]]:
    """Split mixed Tamil + English text into ordered (text, voice) segments."""
    cleaned = text.strip()
    if not cleaned:
        return []

    has_tamil = bool(_TAMIL_RE.search(cleaned))
    has_latin = bool(_LATIN_RE.search(cleaned))
    if not has_tamil:
        return [(cleaned, ENGLISH_VOICE)]
    if not has_latin:
        return [(cleaned, TAMIL_VOICE)]

    tokens = cleaned.split()
    segments: list[tuple[str, str]] = []
    cur_voice: str | None = None
    buf: list[str] = []

    def flush():
        nonlocal buf, cur_voice
        if buf and cur_voice:
            joined = " ".join(buf).strip()
            if joined:
                segments.append((joined, cur_voice))
        buf = []

    for tok in tokens:
        t_ta = bool(_TAMIL_RE.search(tok))
        t_en = bool(_LATIN_RE.search(tok))
        if t_ta and t_en:
            # Handle hyphenated mixed tokens like "Trichy-ல்"
            flush()
            parts = re.findall(r"[\u0B80-\u0BFF]+|[A-Za-z0-9]+", tok)
            for p in parts:
                v = TAMIL_VOICE if _TAMIL_RE.search(p) else ENGLISH_VOICE
                if cur_voice != v:
                    flush()
                    cur_voice = v
                buf.append(p)
            continue

        if t_ta:
            v = TAMIL_VOICE
        elif t_en:
            v = ENGLISH_VOICE
        else:
            v = cur_voice or (TAMIL_VOICE if hint_language.lower().startswith("ta") else ENGLISH_VOICE)

        if cur_voice is None:
            cur_voice = v
        elif cur_voice != v:
            flush()
            cur_voice = v
        buf.append(tok)

    flush()
    return segments


async def synthesize_bilingual_mp3(text: str, language: str = "en") -> bytes:
    """Synthesize Tamil, English, or mixed Tamil+English text into a single MP3."""
    segments = split_bilingual_segments(text, language)
    if not segments:
        raise AppException("Text is empty for TTS.", status_code=400, error="Bad Request")

    audio_chunks: list[bytes] = []
    try:
        for seg_text, voice in segments:
            comm = edge_tts.Communicate(seg_text, voice)
            async for chunk in comm.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    audio_chunks.append(chunk["data"])
    except Exception as exc:
        logger.warning("edge-tts synthesis failed: %s", type(exc).__name__)
        raise AppException(
            f"TTS synthesis failed: {type(exc).__name__}",
            status_code=503,
            error="TTS Unavailable",
        )

    return b"".join(audio_chunks)
