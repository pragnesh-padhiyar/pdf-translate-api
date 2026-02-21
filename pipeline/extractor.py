"""
PDF Text Extractor — Page-wise structured text extraction using pdfplumber.

Strategy:
  1. Open PDF with pdfplumber (handles digital/native PDFs).
  2. Extract text from each page with layout-aware settings.
  3. Clean and normalize extracted text (collapse whitespace, strip noise).
  4. Detect empty/blank pages safely — mark them but never crash.
  5. Fall back to Tesseract OCR for scanned/image-based pages.
  6. Return structured per-page data with metadata.

Output contract (consumed by chunker.py and manager.py):
  [
    {
      "page": 1,
      "text": "extracted text…",
      "method": "pdfplumber" | "ocr" | "empty",
      "char_count": 452,
      "word_count": 78,
      "line_count": 12,
      "has_text": True,
    },
    ...
  ]
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Optional

import pdfplumber

from config import settings


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Minimum characters for a page to be considered "has text".
# Pages below this threshold are sent to OCR fallback.
_MIN_TEXT_LENGTH = 20

# Regex patterns for text cleaning
_MULTI_SPACE = re.compile(r"[ \t]+")          # collapse horizontal whitespace
_MULTI_NEWLINE = re.compile(r"\n{3,}")         # collapse 3+ newlines → 2
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # strip control chars


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_text_from_pdf(pdf_path: str) -> list[dict]:
    """
    Extract text from every page of a PDF file.

    Parameters
    ----------
    pdf_path : str
        Absolute path to the input PDF file.

    Returns
    -------
    list[dict]
        One dict per page with keys:
        - page (int): 1-indexed page number
        - text (str): cleaned extracted text
        - method (str): "pdfplumber" | "ocr" | "empty"
        - char_count (int): number of characters
        - word_count (int): number of whitespace-delimited words
        - line_count (int): number of non-empty lines
        - has_text (bool): whether the page has meaningful text

    Raises
    ------
    FileNotFoundError
        If the PDF file does not exist.
    ValueError
        If the file is not a valid PDF.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")
    if not path.suffix.lower() == ".pdf":
        raise ValueError(f"Not a PDF file: {pdf_path}")

    start_time = time.time()
    pages: list[dict] = []

    print(f"[Extractor] Opening: {path.name}")

    try:
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
            print(f"[Extractor] Total pages: {total_pages}")

            for idx, page in enumerate(pdf.pages, start=1):
                page_data = _extract_single_page(page, idx)
                pages.append(page_data)

                # Progress log every 50 pages for large PDFs
                if idx % 50 == 0 or idx == total_pages:
                    print(f"[Extractor] Processed {idx}/{total_pages} pages")

    except Exception as exc:
        # If pdfplumber can't open the file at all, wrap with context
        raise ValueError(f"Failed to open PDF: {exc}") from exc

    elapsed = round(time.time() - start_time, 2)
    stats = _compute_stats(pages)

    print(
        f"[Extractor] Done in {elapsed}s — "
        f"{stats['total_pages']} pages, "
        f"{stats['text_pages']} with text, "
        f"{stats['empty_pages']} empty, "
        f"{stats['ocr_pages']} via OCR"
    )

    return pages


def get_extraction_summary(pages: list[dict]) -> dict:
    """
    Compute summary statistics from extraction results.

    Useful for the pipeline manager to report progress details.
    """
    return _compute_stats(pages)


# ---------------------------------------------------------------------------
# Single-page extraction
# ---------------------------------------------------------------------------


def _extract_single_page(page, page_number: int) -> dict:
    """
    Extract and clean text from a single pdfplumber page object.
    Falls back to OCR if too little text is found.
    Never raises — returns an empty-page dict on any error.
    """
    try:
        # --- Attempt 1: pdfplumber native extraction ---
        raw_text = page.extract_text(
            x_tolerance=3,
            y_tolerance=3,
        ) or ""

        cleaned = _clean_text(raw_text)

        if len(cleaned) >= _MIN_TEXT_LENGTH:
            return _build_page_dict(page_number, cleaned, method="pdfplumber")

        # --- Attempt 2: pdfplumber with layout mode ---
        # Some PDFs need different extraction settings
        raw_text_layout = page.extract_text(
            layout=True,
            x_tolerance=2,
            y_tolerance=2,
        ) or ""

        cleaned_layout = _clean_text(raw_text_layout)

        if len(cleaned_layout) >= _MIN_TEXT_LENGTH:
            return _build_page_dict(page_number, cleaned_layout, method="pdfplumber")

        # --- Attempt 3: OCR fallback ---
        ocr_text = _ocr_page(page)

        if ocr_text and len(ocr_text) >= _MIN_TEXT_LENGTH:
            return _build_page_dict(page_number, ocr_text, method="ocr")

        # --- Page is truly empty / blank ---
        return _build_page_dict(page_number, "", method="empty")

    except Exception as exc:
        # Never let a single page crash the entire extraction
        print(f"[Extractor] Error on page {page_number}: {exc}")
        return _build_page_dict(page_number, "", method="empty")


# ---------------------------------------------------------------------------
# OCR fallback
# ---------------------------------------------------------------------------


def _ocr_page(page) -> str:
    """
    Render the pdfplumber page to an image and run Tesseract OCR.

    Returns empty string if Tesseract is not installed or OCR fails.
    """
    try:
        import pytesseract

        # Render page to PIL Image at configured DPI
        img = page.to_image(resolution=settings.OCR_DPI).original

        ocr_raw = pytesseract.image_to_string(
            img,
            lang=settings.OCR_LANGUAGE,
        )

        return _clean_text(ocr_raw)

    except ImportError:
        # pytesseract not installed — skip OCR silently
        return ""

    except Exception as exc:
        print(f"[Extractor/OCR] Failed: {exc}")
        return ""


# ---------------------------------------------------------------------------
# Text cleaning
# ---------------------------------------------------------------------------


def _clean_text(raw: str) -> str:
    """
    Normalize extracted text:
      - Strip control characters
      - Collapse multiple spaces/tabs into single space
      - Collapse 3+ consecutive newlines into double-newline
      - Strip leading/trailing whitespace per line
      - Strip leading/trailing whitespace overall
    """
    if not raw:
        return ""

    text = _CONTROL_CHARS.sub("", raw)

    # Clean each line individually, then rejoin
    lines = text.split("\n")
    cleaned_lines = []
    for line in lines:
        line = _MULTI_SPACE.sub(" ", line).strip()
        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)

    # Collapse excessive blank lines
    text = _MULTI_NEWLINE.sub("\n\n", text)

    return text.strip()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_page_dict(page_number: int, text: str, method: str) -> dict:
    """Build the structured page dict with computed metadata."""
    non_empty_lines = [ln for ln in text.split("\n") if ln.strip()] if text else []

    return {
        "page": page_number,
        "text": text,
        "method": method,
        "char_count": len(text),
        "word_count": len(text.split()) if text else 0,
        "line_count": len(non_empty_lines),
        "has_text": bool(text.strip()),
    }


def _compute_stats(pages: list[dict]) -> dict:
    """Aggregate statistics across all extracted pages."""
    total = len(pages)
    text_pages = sum(1 for p in pages if p["has_text"])
    empty_pages = sum(1 for p in pages if not p["has_text"])
    ocr_pages = sum(1 for p in pages if p["method"] == "ocr")
    total_chars = sum(p["char_count"] for p in pages)
    total_words = sum(p["word_count"] for p in pages)

    return {
        "total_pages": total,
        "text_pages": text_pages,
        "empty_pages": empty_pages,
        "ocr_pages": ocr_pages,
        "total_characters": total_chars,
        "total_words": total_words,
    }
