"""
Pipeline Manager — Pure orchestration logic for the translation pipeline.

This module contains only the pipeline execution logic. It is decoupled
from all job storage concerns — progress is reported via a callback function
that the caller provides (Celery task, BackgroundTasks, or tests).

Pipeline stages:
  1. EXTRACT  — pull text from each PDF page
  2. CHUNK    — segment text into token-safe semantic chunks
  3. TRANSLATE — English → Gujarati via IndicTrans2
  4. MERGE    — build the output Gujarati PDF
"""

import time
import traceback
from typing import Callable, Optional
from pathlib import Path

from config import settings
from pipeline.extractor import extract_text_from_pdf, get_extraction_summary
from pipeline.chunker import chunk_pages, get_chunk_stats
from pipeline.translator import translate_chunks
from pipeline.pdf_builder import build_translated_pdf


# Type alias for the progress callback
ProgressCallback = Callable[..., None]


class PipelineResult:
    """Result of a pipeline execution."""

    def __init__(self):
        self.success: bool = False
        self.total_pages: int = 0
        self.pages_with_text: int = 0
        self.total_chunks: int = 0
        self.elapsed_seconds: float = 0
        self.output_file_size: int = 0
        self.error: Optional[str] = None
        self.timings: dict = {}

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "total_pages": self.total_pages,
            "pages_with_text": self.pages_with_text,
            "total_chunks": self.total_chunks,
            "elapsed_seconds": self.elapsed_seconds,
            "output_file_size": self.output_file_size,
            "error": self.error,
            "timings": self.timings,
        }


def run_pipeline(
    job_id: str,
    on_progress: Optional[ProgressCallback] = None,
) -> PipelineResult:
    """
    Execute the full translation pipeline for a given job.

    Parameters
    ----------
    job_id : str
        The job ID — corresponds to {job_id}.pdf in uploads/results.
    on_progress : callable, optional
        Called with keyword arguments to report progress:
            on_progress(progress=50, message="Translating…", **extra_fields)
        If None, progress is silently ignored.

    Returns
    -------
    PipelineResult — contains success/failure status and metrics.
    """
    result = PipelineResult()
    input_path = settings.UPLOAD_DIR / f"{job_id}.pdf"
    output_path = settings.RESULT_DIR / f"{job_id}.pdf"

    def _report(**kwargs):
        if on_progress:
            on_progress(**kwargs)

    job_start = time.time()

    try:
        # ==============================================================
        # STAGE 1: EXTRACT
        # ==============================================================
        _report(progress=10, message="Extracting text from PDF…")
        t0 = time.time()

        pages = extract_text_from_pdf(str(input_path))

        extract_time = round(time.time() - t0, 2)
        ext_stats = get_extraction_summary(pages)
        result.total_pages = ext_stats["total_pages"]
        result.pages_with_text = ext_stats["text_pages"]

        _report(
            progress=18,
            total_pages=ext_stats["total_pages"],
            pages_with_text=ext_stats["text_pages"],
            message=(
                f"Extracted {ext_stats['total_pages']} pages "
                f"({ext_stats['text_pages']} with text, "
                f"{ext_stats['ocr_pages']} via OCR) "
                f"in {extract_time}s"
            ),
        )
        print(f"[Pipeline] Stage 1 EXTRACT done in {extract_time}s")

        # ==============================================================
        # STAGE 2: CHUNK
        # ==============================================================
        _report(progress=20, message="Chunking text for translation…")
        t0 = time.time()

        chunks = chunk_pages(pages)

        chunk_time = round(time.time() - t0, 2)
        c_stats = get_chunk_stats(chunks)
        result.total_chunks = c_stats["non_empty_chunks"]

        _report(
            progress=24,
            total_chunks=c_stats["non_empty_chunks"],
            message=(
                f"Created {c_stats['non_empty_chunks']} chunks "
                f"(avg {c_stats['avg_chars_per_chunk']} chars) "
                f"in {chunk_time}s"
            ),
        )
        print(f"[Pipeline] Stage 2 CHUNK done in {chunk_time}s")

        # ==============================================================
        # STAGE 3: TRANSLATE
        # ==============================================================
        _report(progress=25, message="Translating…")
        t0 = time.time()
        total_to_translate = c_stats["non_empty_chunks"]

        def _on_translate_progress(pct: float) -> None:
            translated_count = int(pct * total_to_translate)
            progress_val = 25 + int(pct * 55)
            pct_display = int(pct * 100)
            _report(
                processed_chunks=translated_count,
                progress=progress_val,
                message=f"Translating… {pct_display}% ({translated_count}/{total_to_translate} chunks)",
            )

        translated = translate_chunks(chunks, progress_callback=_on_translate_progress)

        translate_time = round(time.time() - t0, 2)
        _report(
            processed_chunks=total_to_translate,
            progress=82,
            message=f"Translation complete — {total_to_translate} chunks in {translate_time}s",
        )
        print(f"[Pipeline] Stage 3 TRANSLATE done in {translate_time}s")

        # ==============================================================
        # STAGE 4: MERGE
        # ==============================================================
        _report(progress=85, message="Generating Gujarati PDF…")
        t0 = time.time()

        build_translated_pdf(translated, str(output_path))

        merge_time = round(time.time() - t0, 2)
        out_size = Path(output_path).stat().st_size if Path(output_path).exists() else 0
        result.output_file_size = out_size

        _report(
            progress=95,
            output_file_size=out_size,
            message=f"PDF generated ({_format_bytes(out_size)}) in {merge_time}s",
        )
        print(f"[Pipeline] Stage 4 MERGE done in {merge_time}s")

        # ==============================================================
        # DONE
        # ==============================================================
        total_time = round(time.time() - job_start, 2)
        result.success = True
        result.elapsed_seconds = total_time
        result.timings = {
            "extract": extract_time,
            "chunk": chunk_time,
            "translate": translate_time,
            "merge": merge_time,
        }

        _report(
            progress=100,
            elapsed_seconds=total_time,
            message=f"Translation complete! {ext_stats['total_pages']} pages in {total_time}s",
        )
        print(
            f"[Pipeline] ✅ Job {job_id} COMPLETED in {total_time}s "
            f"(extract={extract_time}s, chunk={chunk_time}s, "
            f"translate={translate_time}s, merge={merge_time}s)"
        )

    except Exception as exc:
        tb = traceback.format_exc()
        total_time = round(time.time() - job_start, 2)
        result.elapsed_seconds = total_time
        result.error = str(exc)

        _report(
            elapsed_seconds=total_time,
            message="Translation failed.",
            error=str(exc),
        )
        print(f"[Pipeline] ❌ Job {job_id} FAILED after {total_time}s\n{tb}")

    return result


def _format_bytes(size: int) -> str:
    """Format byte count as human-readable string."""
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"
