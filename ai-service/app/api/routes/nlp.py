from fastapi import APIRouter

from app.schemas.nlp import NLPParseRequest, NLPParseResponse
from app.services.nlp_service import nlp_service

router = APIRouter(prefix="/nlp", tags=["NLP"])


@router.post("/parse", response_model=NLPParseResponse, summary="Parse Job Query (EN/TA/Tanglish)")
async def parse_job_query(payload: NLPParseRequest) -> dict:
    """Classify job-domain intent, detect language, and extract structured job entities."""
    return nlp_service.parse_query(payload.text)


@router.get("/info", summary="NLP Model Metadata")
async def get_nlp_info() -> dict:
    """Return trained NLP model classes and validation accuracy metadata."""
    return nlp_service.get_model_info()
