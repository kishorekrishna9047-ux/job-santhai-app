import jwt as pyjwt
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


def test_hs384_java_jjwt_token_accepted_by_fastapi():
    secret = get_settings().JWT_SECRET or "x" * 48
    # Java jjwt signs 48-byte secrets using HS384 by default
    token = pyjwt.encode({"sub": "demo@example.com", "userId": 42}, secret, algorithm="HS384")
    res = client.get("/api/ai/agent/auth-check", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["authenticated"] is True
    assert data["user_id"] == 42
    assert data["email"] == "demo@example.com"


def test_invalid_jwt_returns_401():
    res = client.get("/api/ai/agent/auth-check", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert res.status_code == 401
