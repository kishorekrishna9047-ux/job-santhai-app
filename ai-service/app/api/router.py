from fastapi import APIRouter

from app.api.routes import agent, dashboard, health, jobs, llm, nlp, voice

api_router = APIRouter(prefix="/api/ai")
api_router.include_router(health.router)
api_router.include_router(nlp.router)
api_router.include_router(llm.router)
api_router.include_router(agent.router)
api_router.include_router(jobs.router)
api_router.include_router(voice.router)
api_router.include_router(dashboard.router)
