"""
LeadCleaner AI - Jobs Router
Job management endpoints.
"""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile, Query, HTTPException

from app.dependencies import get_current_user
from app.exceptions import (
    InvalidCSVError,
    JobNotFoundError,
    InvalidJobStatusError,
    InsufficientCreditsError,
)
from db.repositories.jobs import JobsRepository
from db.repositories.users import UsersRepository
from models.job import (
    Job,
    JobStatus,
    JobFile,
    JobMapping,
    JobOptions,
    JobCreateResponse,
    JobPreviewResponse,
    JobMappingRequest,
    JobMappingResponse,
    JobStartResponse,
    JobDetailResponse,
    JobListItem,
    JobListResponse,
)
from models.user import User
from models.enums import JobStatus as JobStatusEnum
from services.storage.local import get_storage_service
from services.csv_reader import CSVReaderService

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.post("/", response_model=JobCreateResponse, status_code=201)
async def create_job(
    file: UploadFile = File(...),
    job_name: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
):
    """
    Create a new job by uploading a CSV file.
    Returns job_id for subsequent operations.
    """
    # Validate file type
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise InvalidCSVError("File must be a CSV")

    if file.content_type and file.content_type not in ["text/csv", "application/csv", "application/vnd.ms-excel"]:
        # Allow common CSV content types
        pass

    # Save file
    storage = get_storage_service()
    job_file = await storage.save_upload(
        file=file.file,
        filename=file.filename,
        content_type=file.content_type or "text/csv",
    )

    # Create job
    job = await JobsRepository.create(
        user_id=current_user.user_id,
        job_name=job_name,
        file=job_file,
    )

    return JobCreateResponse(
        job_id=job.id,
        status=job.status,
        file=job.file,
    )


@router.get("/{job_id}/preview", response_model=JobPreviewResponse)
async def preview_job(
    job_id: str,
    rows: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
):
    """
    Preview CSV columns and sample rows for mapping configuration.
    """
    job = await JobsRepository.get_by_id(job_id, current_user.user_id)
    if not job:
        raise JobNotFoundError(job_id)

    if not job.file:
        raise InvalidCSVError("Job has no file")

    # Get preview
    storage = get_storage_service()
    file_path = await storage.get_local_path(job.file)

    csv_service = CSVReaderService()
    preview = csv_service.preview_csv(file_path, rows)

    return JobPreviewResponse(
        job_id=job_id,
        columns=preview["columns"],
        sample=preview["sample"],
    )


@router.post("/{job_id}/mapping", response_model=JobMappingResponse)
async def set_mapping(
    job_id: str,
    request: JobMappingRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Set column mapping and processing options for a job.
    Transitions job from 'draft' to 'ready'.
    """
    job = await JobsRepository.get_by_id(job_id, current_user.user_id)
    if not job:
        raise JobNotFoundError(job_id)

    if job.status != JobStatusEnum.DRAFT:
        raise InvalidJobStatusError(job_id, job.status.value, [JobStatusEnum.DRAFT.value])

    # Validate mapping - email is required
    if not request.mapping.email:
        raise InvalidCSVError("Email column mapping is required")

    # Set mapping
    success = await JobsRepository.set_mapping(
        job_id=job_id,
        mapping=request.mapping,
        options=request.options,
    )

    if not success:
        raise InvalidJobStatusError(job_id, job.status.value, [JobStatusEnum.DRAFT.value])

    return JobMappingResponse(
        job_id=job_id,
        status=JobStatusEnum.READY,
    )


@router.post("/{job_id}/start", response_model=JobStartResponse)
async def start_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
):
    """
    Start processing a job.
    Transitions job from 'ready' to 'queued' and enqueues Celery task.
    """
    job = await JobsRepository.get_by_id(job_id, current_user.user_id)
    if not job:
        raise JobNotFoundError(job_id)

    if job.status != JobStatusEnum.READY:
        raise InvalidJobStatusError(job_id, job.status.value, [JobStatusEnum.READY.value])

    # Check credits (rough estimate based on file size)
    # For MVP, assume 1 credit per lead
    storage = get_storage_service()
    file_path = await storage.get_local_path(job.file)
    csv_service = CSVReaderService()
    total_rows = csv_service.count_rows(file_path)

    if current_user.credits_balance < total_rows:
        raise InsufficientCreditsError(total_rows, current_user.credits_balance)

    # Set status to queued
    success = await JobsRepository.set_status(
        job_id=job_id,
        new_status=JobStatusEnum.QUEUED,
        required_status=[JobStatusEnum.READY],
    )

    if not success:
        raise InvalidJobStatusError(job_id, job.status.value, [JobStatusEnum.READY.value])

    # Enqueue Celery task
    from workers.process_job import process_job
    process_job.delay(job_id)

    return JobStartResponse(
        job_id=job_id,
        status=JobStatusEnum.QUEUED,
    )


@router.get("/", response_model=JobListResponse)
async def list_jobs(
    status: Optional[str] = Query(None),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
):
    """
    List jobs for the current user.
    """
    status_enum = None
    if status:
        try:
            status_enum = JobStatusEnum(status)
        except ValueError:
            pass

    jobs, next_cursor = await JobsRepository.list_by_user(
        user_id=current_user.user_id,
        status=status_enum,
        limit=limit,
        cursor=cursor,
    )

    items = [
        JobListItem(
            job_id=job.id,
            job_name=job.job_name,
            status=job.status,
            progress=job.progress,
            created_at=job.created_at,
        )
        for job in jobs
    ]

    return JobListResponse(items=items, next_cursor=next_cursor)


@router.get("/{job_id}", response_model=JobDetailResponse)
async def get_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
):
    """
    Get detailed job information.
    """
    job = await JobsRepository.get_by_id(job_id, current_user.user_id)
    if not job:
        raise JobNotFoundError(job_id)

    return JobDetailResponse(
        job_id=job.id,
        job_name=job.job_name,
        status=job.status,
        mapping=job.mapping,
        options=job.options,
        progress=job.progress,
        cost=job.cost,
        error=job.error,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post("/{job_id}/cancel", response_model=JobStartResponse)
async def cancel_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
):
    """
    Cancel a job.
    Only works for jobs in 'queued' or 'processing' status.
    """
    job = await JobsRepository.get_by_id(job_id, current_user.user_id)
    if not job:
        raise JobNotFoundError(job_id)

    if job.status not in [JobStatusEnum.QUEUED, JobStatusEnum.PROCESSING]:
        raise InvalidJobStatusError(
            job_id,
            job.status.value,
            [JobStatusEnum.QUEUED.value, JobStatusEnum.PROCESSING.value],
        )

    success = await JobsRepository.set_status(
        job_id=job_id,
        new_status=JobStatusEnum.CANCELED,
        required_status=[JobStatusEnum.QUEUED, JobStatusEnum.PROCESSING],
    )

    if not success:
        raise InvalidJobStatusError(
            job_id,
            job.status.value,
            [JobStatusEnum.QUEUED.value, JobStatusEnum.PROCESSING.value],
        )

    return JobStartResponse(
        job_id=job_id,
        status=JobStatusEnum.CANCELED,
    )
