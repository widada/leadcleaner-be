"""
LeadCleaner AI - Celery Application
Celery worker configuration.
"""

from celery import Celery

from app.config import settings

# Create Celery app
celery_app = Celery(
    "leadcleaner",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "workers.process_job",
        "workers.process_batch",
        "workers.finalize_job",
        "workers.generate_export",
    ],
)

# Celery configuration
celery_app.conf.update(
    # Task settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,

    # Task execution
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_track_started=True,

    # Worker settings
    worker_prefetch_multiplier=1,
    worker_concurrency=settings.worker_concurrency,

    # Result backend
    result_expires=3600,  # 1 hour

    # Task routing
    task_routes={
        "workers.process_job.*": {"queue": "jobs"},
        "workers.process_batch.*": {"queue": "batches"},
        "workers.finalize_job.*": {"queue": "jobs"},
        "workers.generate_export.*": {"queue": "exports"},
    },

    # Default queue
    task_default_queue="default",

    # Retry settings
    task_default_retry_delay=30,
    task_max_retries=3,
)

# Beat schedule (for periodic tasks if needed)
celery_app.conf.beat_schedule = {}
