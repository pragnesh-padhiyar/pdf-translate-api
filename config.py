"""
Centralized configuration for the AI translation service.
All settings are read from environment variables with sensible defaults.
"""

import os
from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # --- Paths ---
    BASE_DIR: Path = Path(__file__).resolve().parent
    UPLOAD_DIR: Path = Path(__file__).resolve().parent / "storage" / "uploads"
    RESULT_DIR: Path = Path(__file__).resolve().parent / "storage" / "results"
    MODEL_DIR: Path = Path(__file__).resolve().parent / "models"
    FONT_DIR: Path = Path(__file__).resolve().parent / "fonts"

    # --- Server ---
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    WORKERS: int = 1
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:3001"]

    # --- Translation ---
    MODEL_NAME: str = "ai4bharat/indictrans2-en-indic-dist-200M"
    SRC_LANG: str = "eng_Latn"
    TGT_LANG: str = "guj_Gujr"
    MAX_BATCH_SIZE: int = 8
    MAX_SEQ_LENGTH: int = 256
    TORCH_NUM_THREADS: int = 4  # CPU parallelism for torch inference

    # --- Processing ---
    PAGES_PER_BATCH: int = 20
    MAX_CHUNK_CHARS: int = 1000
    OCR_LANGUAGE: str = "eng+guj"
    OCR_DPI: int = 300

    # --- Redis / Celery ---
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"
    JOB_TTL_SECONDS: int = 86400  # 24h — auto-expire completed jobs in Redis

    # --- Gujarati Font ---
    GUJARATI_FONT_FILE: str = "NotoSansGujarati-Regular.ttf"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

# Ensure storage directories exist
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.RESULT_DIR.mkdir(parents=True, exist_ok=True)
settings.MODEL_DIR.mkdir(parents=True, exist_ok=True)
settings.FONT_DIR.mkdir(parents=True, exist_ok=True)
