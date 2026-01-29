"""
LeadCleaner AI - Job Model
Pydantic models for job data.
"""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from models.enums import JobStatus


# =============================================================================
# Job Sub-models
# =============================================================================


class JobFile(BaseModel):
    """File information for a job."""

    storage: Literal["local", "s3"] = "local"
    path: str
    original_name: str
    mime_type: str = "text/csv"
    size_bytes: int = 0


class JobMapping(BaseModel):
    """Column mapping configuration."""

    email: str  # Required
    name: Optional[str] = None
    company: Optional[str] = None
    website: Optional[str] = None
    job_title: Optional[str] = None


class JobOptions(BaseModel):
    """Processing options for a job."""

    use_neverbounce: bool = True
    use_mx_check: bool = False
    enable_web_fetch: bool = True
    enable_ai: bool = True
    max_pages: int = Field(default=4, ge=1, le=10)
    chunk_size: int = Field(default=300, ge=50, le=1000)
    locale_hint: Optional[str] = None


class JobProgress(BaseModel):
    """Progress tracking for a job."""

    total_rows: int = 0
    processed_rows: int = 0
    good_count: int = 0
    risky_count: int = 0
    trash_count: int = 0
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class JobCost(BaseModel):
    """Cost tracking for a job."""

    credits_reserved: int = 0
    credits_charged: int = 0
    neverbounce_calls: int = 0
    openai_calls: int = 0
    web_fetch_count: int = 0


class JobError(BaseModel):
    """Error information for a job."""

    code: Optional[str] = None
    message: Optional[str] = None
    detail: Optional[Any] = None


class JobMeta(BaseModel):
    """Metadata for batch tracking."""

    batch_count: int = 0
    batch_done: int = 0
    batch_failed: int = 0


# =============================================================================
# Main Job Model
# =============================================================================


class Job(BaseModel):
    """Job document model."""

    id: Optional[str] = Field(default=None, alias="_id")
    user_id: str
    job_name: Optional[str] = None

    status: JobStatus = JobStatus.DRAFT

    file: Optional[JobFile] = None
    mapping: Optional[JobMapping] = None
    options: JobOptions = Field(default_factory=JobOptions)

    progress: JobProgress = Field(default_factory=JobProgress)
    cost: JobCost = Field(default_factory=JobCost)
    error: Optional[JobError] = None
    meta: JobMeta = Field(default_factory=JobMeta)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


# =============================================================================
# API Request/Response Schemas
# =============================================================================


class JobCreateResponse(BaseModel):
    """Response for job creation."""

    job_id: str
    status: JobStatus
    file: Optional[JobFile] = None


class JobPreviewResponse(BaseModel):
    """Response for job preview."""

    job_id: str
    columns: list[str]
    sample: list[dict[str, Any]]


class JobMappingRequest(BaseModel):
    """Request for setting job mapping."""

    mapping: JobMapping
    options: Optional[JobOptions] = None


class JobMappingResponse(BaseModel):
    """Response for job mapping."""

    job_id: str
    status: JobStatus


class JobStartResponse(BaseModel):
    """Response for starting a job."""

    job_id: str
    status: JobStatus


class JobDetailResponse(BaseModel):
    """Detailed job information."""

    job_id: str
    job_name: Optional[str]
    status: JobStatus
    mapping: Optional[JobMapping]
    options: JobOptions
    progress: JobProgress
    cost: JobCost
    error: Optional[JobError]
    created_at: datetime
    updated_at: datetime


class JobListItem(BaseModel):
    """Job item for list response."""

    job_id: str
    job_name: Optional[str]
    status: JobStatus
    progress: JobProgress
    created_at: datetime


class JobListResponse(BaseModel):
    """Response for job list."""

    items: list[JobListItem]
    next_cursor: Optional[str] = None
