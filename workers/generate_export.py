"""
LeadCleaner AI - Generate Export Task
Generates CSV export files for job results.
"""

import csv
import io
import logging
from datetime import datetime, timezone
from typing import List, Optional

from workers.celery_app import celery_app
from db.mongo import SyncMongoClient
from db.repositories.jobs import JobsRepositorySync
from db.repositories.leads import LeadsRepositorySync
from db.repositories.exports import ExportsRepositorySync
from models.enums import JobStatus, LeadLabel, ExportStatus
from models.lead_types import LeadWorkItem
from services.storage.local import LocalStorageSync
from app.config import settings


logger = logging.getLogger(__name__)


# Export CSV columns
EXPORT_COLUMNS = [
    "email",
    "first_name",
    "last_name",
    "company",
    "job_title",
    "phone",
    "label",
    "score",
    "email_status",
    "is_decision_maker",
    "dm_confidence",
    "seniority",
    "department",
    "company_legitimate",
    "company_industry",
    "company_size",
    "company_description",
    "risk_flags",
    "reasoning",
]


@celery_app.task(bind=True, name="workers.generate_export")
def generate_export(
    self,
    job_id: str,
    export_id: str,
    label_filter: Optional[str] = None,
) -> dict:
    """
    Generate CSV export for job results.

    Args:
        job_id: Job ID to export
        export_id: Export record ID
        label_filter: Optional filter ("GOOD", "RISKY", "TRASH", or None for all)

    Returns:
        dict with export status and file path
    """
    logger.info(f"Generating export {export_id} for job {job_id}, filter={label_filter}")

    try:
        # Initialize clients
        mongo_client = SyncMongoClient()
        jobs_repo = JobsRepositorySync(mongo_client)
        leads_repo = LeadsRepositorySync(mongo_client)
        exports_repo = ExportsRepositorySync(mongo_client)
        storage = LocalStorageSync()

        # Get job
        job = jobs_repo.get_by_id(job_id)
        if not job:
            exports_repo.update_status(export_id, ExportStatus.FAILED, error="Job not found")
            return {"status": "error", "message": "Job not found"}

        # Check job status
        if job.status not in [JobStatus.COMPLETED, JobStatus.CANCELLED]:
            exports_repo.update_status(export_id, ExportStatus.FAILED, error="Job not completed")
            return {"status": "error", "message": "Job not completed"}

        # Update export status to processing
        exports_repo.update_status(export_id, ExportStatus.PROCESSING)

        # Get leads with optional filter
        label = None
        if label_filter:
            try:
                label = LeadLabel(label_filter.upper())
            except ValueError:
                pass

        leads = leads_repo.get_by_job_id(job_id, label=label)
        logger.info(f"Export {export_id}: Found {len(leads)} leads")

        # Generate CSV
        csv_content = _generate_csv(leads)

        # Generate filename
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filter_suffix = f"_{label_filter.lower()}" if label_filter else "_all"
        filename = f"export_{job_id[:8]}{filter_suffix}_{timestamp}.csv"

        # Save to storage
        file_path = storage.save_export(job.user_id, job_id, filename, csv_content)

        # Update export record
        exports_repo.update(export_id, {
            "status": ExportStatus.COMPLETED.value,
            "file_path": file_path,
            "row_count": len(leads),
            "completed_at": datetime.now(timezone.utc),
        })

        logger.info(f"Export {export_id} completed: {file_path}")

        return {
            "status": "completed",
            "export_id": export_id,
            "file_path": file_path,
            "row_count": len(leads),
        }

    except Exception as e:
        logger.exception(f"Error generating export {export_id}: {str(e)}")

        try:
            mongo_client = SyncMongoClient()
            exports_repo = ExportsRepositorySync(mongo_client)
            exports_repo.update_status(export_id, ExportStatus.FAILED, error=str(e))
        except Exception:
            pass

        return {"status": "error", "message": str(e)}


def _generate_csv(leads: List[LeadWorkItem]) -> str:
    """
    Generate CSV content from leads.

    Args:
        leads: List of LeadWorkItem

    Returns:
        CSV content as string
    """
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=EXPORT_COLUMNS)
    writer.writeheader()

    for lead in leads:
        row = _lead_to_row(lead)
        writer.writerow(row)

    return output.getvalue()


def _lead_to_row(lead: LeadWorkItem) -> dict:
    """
    Convert lead to CSV row dict.

    Args:
        lead: LeadWorkItem

    Returns:
        dict for CSV row
    """
    row = {
        "email": lead.input.email or "",
        "first_name": lead.input.first_name or "",
        "last_name": lead.input.last_name or "",
        "company": lead.input.company or "",
        "job_title": lead.input.job_title or "",
        "phone": lead.input.phone or "",
        "label": lead.label.value if lead.label else "",
        "score": "",
        "email_status": "",
        "is_decision_maker": "",
        "dm_confidence": "",
        "seniority": "",
        "department": "",
        "company_legitimate": "",
        "company_industry": "",
        "company_size": "",
        "company_description": "",
        "risk_flags": "",
        "reasoning": "",
    }

    derived = lead.derived
    if not derived:
        return row

    # Scoring
    if derived.scoring_result:
        row["score"] = derived.scoring_result.total_score

    # Email status
    if derived.neverbounce_result:
        row["email_status"] = derived.neverbounce_result.result.value
    elif derived.precheck_result:
        row["email_status"] = derived.precheck_result.status.value

    # AI Results
    ai = derived.ai_results
    if ai:
        # Decision Maker
        dm = ai.decision_maker
        if dm:
            row["is_decision_maker"] = "yes" if dm.is_decision_maker else "no"
            row["dm_confidence"] = f"{dm.confidence:.2f}" if dm.confidence else ""
            row["seniority"] = dm.seniority.value if dm.seniority else ""
            row["department"] = dm.department.value if dm.department else ""
            row["reasoning"] = dm.reasoning or ""

        # Company Reality
        company = ai.company_reality
        if company:
            row["company_legitimate"] = "yes" if company.is_legitimate else "no"
            row["company_industry"] = company.industry or ""
            row["company_size"] = company.estimated_size.value if company.estimated_size else ""

        # Enrichment
        enrich = ai.enrichment
        if enrich:
            row["company_description"] = enrich.company_description or ""

    # Risk flags
    if derived.company_risk_flags:
        row["risk_flags"] = ",".join(f.value for f in derived.company_risk_flags)

    return row
