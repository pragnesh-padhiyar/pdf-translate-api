"""
Translation route — POST /translate-text

Direct text translation endpoint for translating plain English text
to Gujarati without needing a PDF upload. Useful for:
  - Testing the model
  - Frontend live-preview features
  - Smaller ad-hoc translations
"""

import time
from fastapi import APIRouter
from pydantic import BaseModel, Field

from pipeline.translator import translate_text

router = APIRouter(tags=["Translation"])


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class TranslateTextRequest(BaseModel):
    """Request body for text translation."""
    text: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="English text to translate (max 5000 chars).",
        examples=["Hello, how are you?"],
    )


class TranslateTextResponse(BaseModel):
    """Response body with the translated Gujarati text."""
    success: bool
    source_text: str
    translated_text: str
    source_language: str
    target_language: str
    processing_time_ms: float


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------

@router.post("/translate-text", response_model=TranslateTextResponse)
async def translate_text_endpoint(body: TranslateTextRequest):
    """
    POST /translate-text — Translate a plain English string to Gujarati.

    The model is lazily loaded on first request. Subsequent calls are fast.
    """
    start = time.time()

    translated = translate_text(body.text)

    elapsed_ms = round((time.time() - start) * 1000, 2)

    return TranslateTextResponse(
        success=True,
        source_text=body.text,
        translated_text=translated,
        source_language="English (eng_Latn)",
        target_language="Gujarati (guj_Gujr)",
        processing_time_ms=elapsed_ms,
    )
