"""
Health route — POST /health

Returns service status, model readiness, and system diagnostics.
Used by the frontend to verify backend connectivity and readiness.
"""

import time
import platform

from fastapi import APIRouter
from pydantic import BaseModel

from config import settings
from pipeline.translator import is_model_loaded, get_model_info

router = APIRouter(tags=["Health"])


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class HealthRequest(BaseModel):
    """Optional request body — can include a client timestamp for latency calc."""
    client_timestamp: float | None = None


class ModelStatus(BaseModel):
    loaded: bool
    model_name: str
    src_lang: str
    tgt_lang: str


class SystemInfo(BaseModel):
    platform: str
    python_version: str
    machine: str


class HealthResponse(BaseModel):
    status: str  # "ok" | "degraded"
    service: str
    version: str
    timestamp: float
    model: ModelStatus
    system: SystemInfo
    latency_ms: float | None = None


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------

@router.post("/health", response_model=HealthResponse)
async def health_check(body: HealthRequest = HealthRequest()):
    """
    POST /health — Returns service health with model and system diagnostics.

    If the translation model is not yet loaded, status is "degraded"
    (the server is up but not ready to translate).
    """
    now = time.time()

    model_loaded = is_model_loaded()
    model_info = get_model_info()

    # Calculate round-trip latency if the client sent a timestamp
    latency_ms = None
    if body.client_timestamp is not None:
        latency_ms = round((now - body.client_timestamp) * 1000, 2)

    return HealthResponse(
        status="ok" if model_loaded else "degraded",
        service="pdf-translator-ai",
        version="0.2.0",
        timestamp=now,
        model=ModelStatus(
            loaded=model_loaded,
            model_name=model_info["model_name"],
            src_lang=model_info["src_lang"],
            tgt_lang=model_info["tgt_lang"],
        ),
        system=SystemInfo(
            platform=platform.system(),
            python_version=platform.python_version(),
            machine=platform.machine(),
        ),
        latency_ms=latency_ms,
    )
