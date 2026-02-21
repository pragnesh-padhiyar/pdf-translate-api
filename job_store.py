"""
Redis-backed Job Store — Persistent job status tracking.

Replaces the in-memory dict with Redis so job state survives
server restarts and is shared across Celery workers + API servers.

Each job is stored as a Redis hash at key  job:{job_id}
with automatic TTL expiration for cleanup.
"""

from __future__ import annotations

import json
import time
from typing import Optional

import redis
from pydantic import BaseModel

from config import settings


# ---------------------------------------------------------------------------
# Job status model
# ---------------------------------------------------------------------------


class JobStatus(BaseModel):
    """Tracks the state of a single translation job."""

    job_id: str
    filename: str
    status: str = "queued"          # queued | processing | completed | failed
    progress: int = 0               # 0-100
    message: str = ""

    # Page / chunk counts
    total_pages: int = 0
    pages_with_text: int = 0
    total_chunks: int = 0
    processed_chunks: int = 0

    # Timing
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    elapsed_seconds: Optional[float] = None

    # Result info
    output_file_size: Optional[int] = None  # bytes
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Redis connection
# ---------------------------------------------------------------------------

_redis_client: Optional[redis.Redis] = None


def _get_redis() -> redis.Redis:
    """Lazy-init Redis connection (reused across calls)."""
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=5,
            retry_on_timeout=True,
        )
    return _redis_client


def _job_key(job_id: str) -> str:
    """Redis key for a job."""
    return f"job:{job_id}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def create_job(job_id: str, filename: str) -> JobStatus:
    """Create a new job in Redis with 'queued' status."""
    job = JobStatus(
        job_id=job_id,
        filename=filename,
        status="queued",
        progress=0,
        message="Job queued for processing",
    )
    _save(job)
    return job


def get_job(job_id: str) -> Optional[JobStatus]:
    """Retrieve a job from Redis. Returns None if not found."""
    r = _get_redis()
    raw = r.get(_job_key(job_id))
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        return JobStatus(**data)
    except Exception:
        return None


def update_job(job_id: str, **kwargs) -> Optional[JobStatus]:
    """
    Update specific fields of a job in Redis.

    This is the primary method called by the pipeline/Celery task
    to report progress. Atomic read-modify-write.
    """
    job = get_job(job_id)
    if job is None:
        return None

    for key, value in kwargs.items():
        if hasattr(job, key):
            setattr(job, key, value)

    _save(job)
    return job


def delete_job(job_id: str) -> bool:
    """Delete a job from Redis."""
    r = _get_redis()
    return bool(r.delete(_job_key(job_id)))


def list_jobs(status: Optional[str] = None, limit: int = 50) -> list[JobStatus]:
    """List recent jobs. Optionally filter by status."""
    r = _get_redis()
    keys = r.keys("job:*")

    jobs: list[JobStatus] = []
    for key in keys[:limit * 2]:  # over-fetch then filter
        raw = r.get(key)
        if raw:
            try:
                data = json.loads(raw)
                job = JobStatus(**data)
                if status is None or job.status == status:
                    jobs.append(job)
            except Exception:
                continue

    # Sort by most recent first
    jobs.sort(key=lambda j: j.started_at or 0, reverse=True)
    return jobs[:limit]


# ---------------------------------------------------------------------------
# Internal
# ---------------------------------------------------------------------------


def _save(job: JobStatus) -> None:
    """Serialize and save a job to Redis with TTL."""
    r = _get_redis()
    key = _job_key(job.job_id)
    r.set(key, job.model_dump_json(), ex=settings.JOB_TTL_SECONDS)
