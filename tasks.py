"""
Celery tasks — Async translation via the pipeline manager.

Dispatches the translation pipeline as a Celery task, reporting
progress to Redis via job_store so the FastAPI server can poll status.

Usage:
  from tasks import translate_pdf_task
  translate_pdf_task.delay(job_id)   # non-blocking dispatch
"""

import time
from celery_app import celery
from job_store import update_job
from pipeline.manager import run_pipeline


# ---------------------------------------------------------------------------
# Celery task
# ---------------------------------------------------------------------------


@celery.task(
    name="translate_pdf",
    bind=True,
    max_retries=2,
    default_retry_delay=30,
    acks_late=True,
)
def translate_pdf_task(self, job_id: str) -> dict:
    """
    Execute the full translation pipeline as a Celery task.

    Updates job status in Redis at each stage so the API can poll.
    Returns a summary dict on success, raises on failure.
    """
    update_job(job_id, status="processing", started_at=time.time(), progress=5, message="Starting pipeline…")

    def _on_progress(**kwargs):
        """Proxy progress from pipeline → Redis."""
        update_job(job_id, **kwargs)

    result = run_pipeline(job_id=job_id, on_progress=_on_progress)

    if result.success:
        update_job(
            job_id,
            status="completed",
            completed_at=time.time(),
        )
        return {
            "job_id": job_id,
            "status": "completed",
            **result.to_dict(),
        }
    else:
        update_job(
            job_id,
            status="failed",
        )
        raise RuntimeError(f"Pipeline failed: {result.error}")
