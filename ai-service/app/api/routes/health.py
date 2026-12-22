from datetime import datetime, timezone
from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.db.session import check_db_connection
from app.services.qwen_service import qwen_service

router = APIRouter(tags=["Health"])


@router.get("/health", summary="AI Service Health Check")
async def health_check(settings: Settings = Depends(get_settings)) -> dict:
    """Return service health, version, and environment status."""
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/db", summary="MySQL Database Connectivity Check")
async def db_health_check() -> dict:
    """Verify connectivity to the shared MySQL database."""
    connected, detail = check_db_connection()
    return {
        "status": "ok" if connected else "error",
        "database": "mysql",
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/llm", summary="Ollama Qwen2.5-7B Connectivity Check")
async def llm_health_check() -> dict:
    """Verify connectivity to local Ollama server and configured Qwen model."""
    info = await qwen_service.check_ollama_health()
    info["timestamp"] = datetime.now(timezone.utc).isoformat()
    return info
