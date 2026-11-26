"""FastAPI API routes for Urban Air Quality Assistant."""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.config import get_settings
from app.models import AssistantPlan, UserProfile
from app.services.air_quality import get_air_quality
from app.services.assistant import generate_plan
from app.services.impact import calculate_impact_estimates

logger = logging.getLogger("app.routes")
api_router = APIRouter(prefix="/api", tags=["Urban Air Quality"])


class HealthResponse(BaseModel):
    """System health and runtime status model."""

    status: str = Field(default="healthy")
    version: str = Field(default="1.0.0")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    environment: str
    genai_enabled: bool


@api_router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Return application diagnostic status and GenAI readiness."""
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        environment=settings.app_env,
        genai_enabled=settings.has_gemini_key,
    )


@api_router.post("/plan", response_model=AssistantPlan)
async def create_plan(profile: UserProfile) -> AssistantPlan:
    """Generate tailored winter smog action plan and transparent impact estimates."""
    try:
        aq = await get_air_quality(profile.city, profile.manual_aqi_fallback)
        impact = calculate_impact_estimates(profile, aq)
        return generate_plan(profile, aq, impact)
    except Exception as exc:
        # Detailed server-side error log without PII or secrets
        logger.error(
            "Plan generation error: %s - %s",
            type(exc).__name__,
            str(exc)[:100],
        )
        # Generic client-facing error message
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to generate personalized plan at this time. Please check your inputs or try again later.",
        ) from None
