"""
Job routes — PDF upload, job status, and download endpoints.

Architecture:
  - Upload persists the file and creates a job in Redis
  - Translation is dispatched via Celery (fully async)
  - Status polling reads from Redis (shared between API + worker)
  - Download serves the result file once complete

Endpoints:
  POST /api/upload           → Upload PDF, dispatch Celery task
  GET  /api/job/{job_id}     → Poll job status from Redis
  GET  /api/download/{job_id}→ Download the translated PDF
"""

import uuid
import shutil

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from config import settings
from job_store import create_job, get_job

router = APIRouter(prefix="/api", tags=["Jobs"])


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """
    Accept a PDF upload, persist it, create a job in Redis,
    and dispatch the translation pipeline via Celery.
    """
    # Validate file type
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    # Generate unique job id
    job_id = str(uuid.uuid4())

    # Persist uploaded file
    upload_path = settings.UPLOAD_DIR / f"{job_id}.pdf"
    with open(upload_path, "wb") as buf:
        shutil.copyfileobj(file.file, buf)

    file_size = upload_path.stat().st_size

    # Create job in Redis
    create_job(job_id=job_id, filename=file.filename)

    # Dispatch Celery task (non-blocking)
    try:
        from tasks import translate_pdf_task
        translate_pdf_task.delay(job_id)
    except Exception as exc:
        # If Celery/Redis is unavailable, fall back to sync error
        from job_store import update_job
        update_job(job_id, status="failed", error=f"Task dispatch failed: {exc}")
        raise HTTPException(
            status_code=503,
            detail=f"Task queue unavailable: {exc}. Ensure Redis is running.",
        )

    return JSONResponse(
        status_code=202,
        content={
            "job_id": job_id,
            "status": "queued",
            "message": f"File '{file.filename}' uploaded ({file_size / 1024:.0f} KB). Translation started.",
        },
    )


@router.get("/job/{job_id}")
async def get_job_status(job_id: str):
    """Return the current status of a translation job from Redis."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job.model_dump()


@router.get("/download/{job_id}")
async def download_result(job_id: str):
    """Download the translated PDF once the job is complete."""
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Job is not complete. Current status: {job.status}",
        )

    result_path = settings.RESULT_DIR / f"{job_id}.pdf"
    if not result_path.exists():
        raise HTTPException(status_code=404, detail="Result file not found.")

    download_name = f"translated_{job.filename}"
    return FileResponse(
        path=str(result_path),
        media_type="application/pdf",
        filename=download_name,
    )
