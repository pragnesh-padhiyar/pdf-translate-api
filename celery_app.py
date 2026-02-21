"""
Celery application factory — configures the task queue.

Usage:
  Start the worker:
    celery -A celery_app worker --loglevel=info --concurrency=1 --pool=solo

  --concurrency=1  →  one translation at a time (model is memory-heavy)
  --pool=solo      →  no fork (avoids CUDA/torch issues on some systems)
"""

from celery import Celery
from config import settings


def create_celery_app() -> Celery:
    """Create and configure the Celery application."""
    app = Celery(
        "pdf_translator",
        broker=settings.CELERY_BROKER_URL,
        backend=settings.CELERY_RESULT_BACKEND,
    )

    app.conf.update(
        # ---- Task routing ----
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],

        # ---- Reliability ----
        task_acks_late=True,             # ACK after task completes (not before)
        worker_prefetch_multiplier=1,    # Only fetch 1 task at a time
        task_reject_on_worker_lost=True, # Re-queue if worker crashes

        # ---- Timeouts ----
        task_soft_time_limit=3600,       # 1 hour soft limit (raises exception)
        task_time_limit=3900,            # 1h 5m hard kill limit

        # ---- Result expiry ----
        result_expires=86400,            # 24h result TTL in Redis

        # ---- Worker behavior ----
        worker_max_tasks_per_child=10,   # Restart worker after 10 tasks (prevent memory leaks)
        worker_hijack_root_logger=False, # Don't override our logging

        # ---- Autodiscovery ----
        include=["tasks"],
    )

    return app


# Module-level Celery instance — imported by tasks.py and main.py
celery = create_celery_app()
