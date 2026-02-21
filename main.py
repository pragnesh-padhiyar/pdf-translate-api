"""
FastAPI application — AI Translation Service.

Entry point that assembles the application from modular route modules.

Route modules:
  routes/health.py     → POST /health
  routes/translate.py  → POST /translate-text
  routes/jobs.py       → POST /api/upload, GET /api/job/{id}, GET /api/download/{id}
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from routes.health import router as health_router
from routes.translate import router as translate_router
from routes.jobs import router as jobs_router

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="PDF Translator — English → Gujarati",
    version="0.2.0",
    description="Translate large PDFs from English to Gujarati using IndicTrans2",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Register route modules
# ---------------------------------------------------------------------------

app.include_router(health_router)
app.include_router(translate_router)
app.include_router(jobs_router)

# ---------------------------------------------------------------------------
# Entrypoint (for direct execution)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
    )
