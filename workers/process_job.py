"""
LeadCleaner AI - Process Job Task
Main task that orchestrates job processing using chord pattern.
"""

import logging
from datetime import datetime, timezone
from typing import List

from celery import chord

from workers.celery_app import celery_app
from db.mongo import SyncMongoClient, Collections
from db.repositories.jobs import JobsRepositorySync
from db.repositories.job_batches import JobBatchesRepositorySync
from db.repositories.leads import LeadsRepositorySync
from models.enums import JobStatus, LeadLabel
from models.lead_types import LeadInput, LeadDerived, LeadWorkItem
from services.storage.local import LocalStorageSync
from services.csv_reader import CSVReaderService
from app.config import settings


logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="workers.process_job")
def process_job(self, job_id: str) -> dict:
    """
    Main job processing task.

    1. Load job from DB
    2. Read CSV and create lead documents
    3. Split into batches
    4. Launch chord: process_batch tasks -> finalize_job

    Args:
        job_id: Job ID to process

    Returns:
        dict with status and message
    """
    logger.info(f"Starting job processing: {job_id}")

    try:
        # Initialize sync clients
        mongo_client = SyncMongoClient()
        jobs_repo = JobsRepositorySync(mongo_client)
        batches_repo = JobBatchesRepositorySync(mongo_client)
        leads_repo = LeadsRepositorySync(mongo_client)
        storage = LocalStorageSync()
        csv_reader = CSVReaderService()

        # Get job
        job = jobs_repo.get_by_id(job_id)
        if not job:
            logger.error(f"Job not found: {job_id}")
            return {"status": "error", "message": "Job not found"}

        # Check job status
        if job.status != JobStatus.QUEUED:
            logger.warning(f"Job {job_id} not in QUEUED state: {job.status}")
            return {"status": "skipped", "message": f"Job status is {job.status}"}

        # Update status to RUNNING
        jobs_repo.update_status(job_id, JobStatus.RUNNING)

        # Download CSV file
        logger.info(f"Downloading CSV for job {job_id}: {job.file_path}")
        csv_content = storage.download_csv(job.file_path)

        # Read and map leads
        if not job.mapping:
            logger.error(f"Job {job_id} has no column mapping")
            jobs_repo.update_status(job_id, JobStatus.FAILED, error="No column mapping configured")
            return {"status": "error", "message": "No column mapping"}

        # Parse CSV with mapping
        leads_data = csv_reader.map_and_normalize(csv_content, job.mapping)
        total_leads = len(leads_data)

        logger.info(f"Job {job_id}: {total_leads} leads to process")

        if total_leads == 0:
            jobs_repo.update_status(job_id, JobStatus.COMPLETED)
            return {"status": "completed", "message": "No leads to process"}

        # Update job counts
        jobs_repo.update(job_id, {
            "total_leads": total_leads,
            "processed_leads": 0,
        })

        # Create lead documents
        lead_ids = []
        for idx, lead_dict in enumerate(leads_data):
            lead_input = LeadInput(**lead_dict)
            lead_item = LeadWorkItem(
                job_id=job_id,
                user_id=job.user_id,
                row_index=idx,
                input=lead_input,
                derived=LeadDerived(),
            )

            # Insert lead (skip duplicates)
            lead_id = leads_repo.create(lead_item)
            if lead_id:
                lead_ids.append(lead_id)

        logger.info(f"Job {job_id}: Created {len(lead_ids)} lead documents")

        # Split into batches
        batch_size = settings.batch_size
        batches = []
        for i in range(0, len(lead_ids), batch_size):
            batch_lead_ids = lead_ids[i:i + batch_size]
            batch_number = i // batch_size + 1

            # Create batch record
            batch_id = batches_repo.create(
                job_id=job_id,
                batch_number=batch_number,
                lead_ids=batch_lead_ids,
            )
            batches.append((batch_id, batch_lead_ids))

        logger.info(f"Job {job_id}: Created {len(batches)} batches")

        # Launch chord: process_batch tasks -> finalize_job
        if batches:
            from workers.process_batch import process_batch
            from workers.finalize_job import finalize_job

            batch_tasks = [
                process_batch.s(job_id, batch_id, batch_lead_ids)
                for batch_id, batch_lead_ids in batches
            ]

            callback = finalize_job.s(job_id)
            job_chord = chord(batch_tasks, callback)
            job_chord.apply_async()

            logger.info(f"Job {job_id}: Launched chord with {len(batches)} batch tasks")

        return {
            "status": "running",
            "message": f"Processing {total_leads} leads in {len(batches)} batches",
            "total_leads": total_leads,
            "batch_count": len(batches),
        }

    except Exception as e:
        logger.exception(f"Error processing job {job_id}: {str(e)}")

        # Mark job as failed
        try:
            mongo_client = SyncMongoClient()
            jobs_repo = JobsRepositorySync(mongo_client)
            jobs_repo.update_status(job_id, JobStatus.FAILED, error=str(e))
        except Exception:
            pass

        return {"status": "error", "message": str(e)}
