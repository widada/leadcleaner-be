"""
LeadCleaner AI - Finalize Job Task
Callback task that runs after all batches complete.
"""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any

from workers.celery_app import celery_app
from db.mongo import SyncMongoClient
from db.repositories.jobs import JobsRepositorySync
from db.repositories.leads import LeadsRepositorySync
from models.enums import JobStatus, LeadLabel


logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="workers.finalize_job")
def finalize_job(self, batch_results: List[Dict[str, Any]], job_id: str) -> dict:
    """
    Finalize job after all batches complete.

    This is the chord callback that receives results from all batch tasks.

    1. Aggregate results from all batches
    2. Calculate final counts
    3. Update job status to COMPLETED

    Args:
        batch_results: List of results from process_batch tasks
        job_id: Job ID

    Returns:
        dict with final job status
    """
    logger.info(f"Finalizing job {job_id}")

    try:
        # Initialize clients
        mongo_client = SyncMongoClient()
        jobs_repo = JobsRepositorySync(mongo_client)
        leads_repo = LeadsRepositorySync(mongo_client)

        # Get job
        job = jobs_repo.get_by_id(job_id)
        if not job:
            logger.error(f"Job not found: {job_id}")
            return {"status": "error", "message": "Job not found"}

        # Check if job was cancelled
        if job.status == JobStatus.CANCELLED:
            logger.info(f"Job {job_id} was cancelled")
            return {"status": "cancelled", "job_id": job_id}

        # Aggregate batch results
        total_processed = 0
        total_failed = 0
        aggregated_results = {
            LeadLabel.GOOD.value: 0,
            LeadLabel.RISKY.value: 0,
            LeadLabel.TRASH.value: 0,
        }

        for batch_result in batch_results:
            if isinstance(batch_result, dict):
                total_processed += batch_result.get("processed", 0)
                total_failed += batch_result.get("failed", 0)

                results = batch_result.get("results", {})
                for label, count in results.items():
                    if label in aggregated_results:
                        aggregated_results[label] += count

        # Get actual counts from leads collection for accuracy
        lead_counts = leads_repo.count_by_label(job_id)

        # Use actual counts if available, otherwise use aggregated
        final_counts = {
            LeadLabel.GOOD.value: lead_counts.get(LeadLabel.GOOD.value, aggregated_results[LeadLabel.GOOD.value]),
            LeadLabel.RISKY.value: lead_counts.get(LeadLabel.RISKY.value, aggregated_results[LeadLabel.RISKY.value]),
            LeadLabel.TRASH.value: lead_counts.get(LeadLabel.TRASH.value, aggregated_results[LeadLabel.TRASH.value]),
        }

        # Calculate totals
        total_leads = sum(final_counts.values())

        # Update job with final results
        jobs_repo.update(job_id, {
            "status": JobStatus.COMPLETED.value,
            "processed_leads": total_leads,
            "results": {
                "good": final_counts[LeadLabel.GOOD.value],
                "risky": final_counts[LeadLabel.RISKY.value],
                "trash": final_counts[LeadLabel.TRASH.value],
            },
            "completed_at": datetime.now(timezone.utc),
        })

        logger.info(
            f"Job {job_id} completed: {total_leads} leads - "
            f"GOOD: {final_counts[LeadLabel.GOOD.value]}, "
            f"RISKY: {final_counts[LeadLabel.RISKY.value]}, "
            f"TRASH: {final_counts[LeadLabel.TRASH.value]}"
        )

        return {
            "status": "completed",
            "job_id": job_id,
            "total_leads": total_leads,
            "results": final_counts,
        }

    except Exception as e:
        logger.exception(f"Error finalizing job {job_id}: {str(e)}")

        # Mark job as failed
        try:
            mongo_client = SyncMongoClient()
            jobs_repo = JobsRepositorySync(mongo_client)
            jobs_repo.update_status(job_id, JobStatus.FAILED, error=str(e))
        except Exception:
            pass

        return {"status": "error", "message": str(e)}
