"""
LeadCleaner AI - Exports Router
API endpoints for generating and downloading exports.
"""

from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.dependencies import get_current_user
from db.repositories.jobs import JobsRepository
from db.repositories.exports import ExportsRepository
from models.enums import JobStatus, ExportStatus, LeadLabel
from models.user import UserInDB
from services.storage.local import LocalStorage


router = APIRouter(prefix="/api/exports", tags=["exports"])


class ExportRequest(BaseModel):
    """Request to create an export."""
    label_filter: Optional[str] = None  # "GOOD", "RISKY", "TRASH", or None for all


@router.post("/{job_id}")
async def create_export(
    job_id: str,
    request: ExportRequest,
    current_user: UserInDB = Depends(get_current_user),
    jobs_repo: JobsRepository = Depends(JobsRepository),
    exports_repo: ExportsRepository = Depends(ExportsRepository),
):
    """
    Request export generation for a job.

    Queues an export task that will generate a CSV file.

    Args:
        job_id: Job ID to export
        request: Export options (label filter)

    Returns:
        Export record with ID to check status
    """
    # Verify job ownership
    job = await jobs_repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Check job status
    if job.status not in [JobStatus.COMPLETED, JobStatus.CANCELLED]:
        raise HTTPException(
            status_code=400,
            detail=f"Job must be completed to export. Current status: {job.status.value}"
        )

    # Validate label filter
    label_filter = None
    if request.label_filter:
        try:
            label_filter = LeadLabel(request.label_filter.upper()).value
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid label_filter. Must be one of: GOOD, RISKY, TRASH"
            )

    # Create export record
    export_id = await exports_repo.create(
        job_id=job_id,
        user_id=current_user.id,
        label_filter=label_filter,
    )

    # Queue export task
    from workers.generate_export import generate_export
    generate_export.delay(job_id, export_id, label_filter)

    return {
        "export_id": export_id,
        "job_id": job_id,
        "label_filter": label_filter,
        "status": ExportStatus.PENDING.value,
        "message": "Export queued for processing",
    }


@router.get("/{job_id}")
async def list_exports(
    job_id: str,
    current_user: UserInDB = Depends(get_current_user),
    jobs_repo: JobsRepository = Depends(JobsRepository),
    exports_repo: ExportsRepository = Depends(ExportsRepository),
):
    """
    List all exports for a job.

    Returns list of export records with status and download info.
    """
    # Verify job ownership
    job = await jobs_repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Get exports
    exports = await exports_repo.get_by_job_id(job_id)

    return {
        "job_id": job_id,
        "exports": [_format_export(exp) for exp in exports],
    }


@router.get("/{job_id}/{export_id}")
async def get_export_status(
    job_id: str,
    export_id: str,
    current_user: UserInDB = Depends(get_current_user),
    jobs_repo: JobsRepository = Depends(JobsRepository),
    exports_repo: ExportsRepository = Depends(ExportsRepository),
):
    """
    Get status of a specific export.

    Returns export record with status and download URL if ready.
    """
    # Verify job ownership
    job = await jobs_repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Get export
    export = await exports_repo.get_by_id(export_id)
    if not export:
        raise HTTPException(status_code=404, detail="Export not found")

    if export.job_id != job_id:
        raise HTTPException(status_code=404, detail="Export not found for this job")

    return _format_export(export)


@router.get("/{job_id}/{export_id}/download")
async def download_export(
    job_id: str,
    export_id: str,
    current_user: UserInDB = Depends(get_current_user),
    jobs_repo: JobsRepository = Depends(JobsRepository),
    exports_repo: ExportsRepository = Depends(ExportsRepository),
):
    """
    Download export file.

    Returns the CSV file for download.
    """
    # Verify job ownership
    job = await jobs_repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Get export
    export = await exports_repo.get_by_id(export_id)
    if not export:
        raise HTTPException(status_code=404, detail="Export not found")

    if export.job_id != job_id:
        raise HTTPException(status_code=404, detail="Export not found for this job")

    # Check status
    if export.status != ExportStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"Export not ready. Status: {export.status.value}"
        )

    if not export.file_path:
        raise HTTPException(status_code=400, detail="Export file not found")

    # Get file path
    storage = LocalStorage()
    file_path = storage.get_export_path(export.file_path)

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Export file not found on disk")

    # Generate filename for download
    filter_suffix = f"_{export.label_filter.lower()}" if export.label_filter else "_all"
    filename = f"leads{filter_suffix}_{job_id[:8]}.csv"

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="text/csv",
    )


def _format_export(export) -> dict:
    """Format export for response."""
    status = export.status if hasattr(export, 'status') else export.get("status")
    if hasattr(status, 'value'):
        status = status.value

    return {
        "export_id": str(export.id) if hasattr(export, 'id') else str(export.get("_id")),
        "job_id": export.job_id if hasattr(export, 'job_id') else export.get("job_id"),
        "label_filter": export.label_filter if hasattr(export, 'label_filter') else export.get("label_filter"),
        "status": status,
        "row_count": export.row_count if hasattr(export, 'row_count') else export.get("row_count"),
        "error": export.error if hasattr(export, 'error') else export.get("error"),
        "created_at": _format_datetime(export.created_at if hasattr(export, 'created_at') else export.get("created_at")),
        "completed_at": _format_datetime(export.completed_at if hasattr(export, 'completed_at') else export.get("completed_at")),
        "download_url": f"/api/exports/{export.job_id}/{str(export.id)}/download" if status == ExportStatus.COMPLETED.value else None,
    }


def _format_datetime(dt) -> Optional[str]:
    """Format datetime for response."""
    if not dt:
        return None
    if hasattr(dt, 'isoformat'):
        return dt.isoformat()
    return str(dt)
