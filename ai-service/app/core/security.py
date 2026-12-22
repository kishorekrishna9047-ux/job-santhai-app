"""Shared JWT authentication helper compatible with Java Spring Boot tokens."""

from dataclasses import dataclass
from typing import Optional

import jwt
from fastapi import Header

from app.core.config import get_settings
from app.core.exceptions import AppException


@dataclass
class AuthenticatedUser:
    user_id: Optional[int]
    email: Optional[str]
    bearer_token: Optional[str]


def resolve_optional_user(
    authorization: Optional[str] = Header(default=None),
) -> Optional[AuthenticatedUser]:
    """Decode Bearer JWT issued by Java Spring Boot if present."""
    if not authorization:
        return None
    if not authorization.lower().startswith("bearer "):
        raise AppException("Invalid Authorization header format", status_code=401, error="Unauthorized")

    token = authorization[7:].strip()
    if not token:
        return None

    settings = get_settings()
    secret = settings.JWT_SECRET.strip()
    if not secret or secret == "change-me-to-match-spring-boot-jwt-secret":
        # Decode claims without signature verification only if shared secret is not configured
        payload = jwt.decode(token, options={"verify_signature": False})
    else:
        try:
            # Java jjwt Keys.hmacShaKeyFor selects HS256 (32-47B), HS384 (48-63B), or HS512 (64B+)
            allowed_algs = list(dict.fromkeys([settings.JWT_ALGORITHM, "HS256", "HS384", "HS512"]))
            payload = jwt.decode(
                token,
                secret,
                algorithms=allowed_algs,
            )
        except jwt.ExpiredSignatureError:
            raise AppException("JWT token has expired", status_code=401, error="Unauthorized")
        except jwt.InvalidTokenError:
            raise AppException("Invalid JWT token", status_code=401, error="Unauthorized")

    user_id = payload.get("userId")
    email = payload.get("sub")
    return AuthenticatedUser(
        user_id=int(user_id) if user_id is not None else None,
        email=str(email) if email else None,
        bearer_token=token,
    )
