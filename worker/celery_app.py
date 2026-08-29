"""Celery application used by both the API (producer) and the worker (consumer)."""

from celery import Celery

from api.config import get_settings

settings = get_settings()

celery_app = Celery(
    "judge",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    # One execution at a time per worker so concurrent runs don't skew timings.
    worker_concurrency=1,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_default_queue="judge",
)
