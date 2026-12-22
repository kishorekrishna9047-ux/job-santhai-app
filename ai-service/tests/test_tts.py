from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.tts_service import ENGLISH_VOICE, TAMIL_VOICE, split_bilingual_segments

client = TestClient(app)


def test_split_bilingual_segments_preserves_complete_mixed_sentence():
    sentence = "வணக்கம் Hariharan! உங்களுக்கு Trichy-ல் Driver jobs கிடைத்துள்ளன."
    segments = split_bilingual_segments(sentence, "ta")

    reconstructed = " ".join(s for s, _ in segments)
    for word in ["வணக்கம்", "Hariharan!", "உங்களுக்கு", "Trichy", "Driver jobs", "கிடைத்துள்ளன."]:
        assert word in reconstructed

    voices = [v for _, v in segments]
    assert TAMIL_VOICE in voices
    assert ENGLISH_VOICE in voices


def test_voice_tts_endpoint_returns_mp3():
    with patch(
        "app.api.routes.voice.synthesize_bilingual_mp3",
        new=AsyncMock(return_value=b"ID3_FAKE_MP3_BYTES"),
    ):
        res = client.post(
            "/api/ai/voice/tts",
            json={
                "text": "வணக்கம் Hariharan! நான் உங்கள் JobSanthai AI உதவியாளர்.",
                "language": "ta",
            },
        )
    assert res.status_code == 200
    assert res.headers["content-type"] == "audio/mpeg"
    assert res.content == b"ID3_FAKE_MP3_BYTES"
