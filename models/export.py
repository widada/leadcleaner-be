"""
LeadCleaner AI - Export Model
Pydantic models for export jobs.
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from models.enums import ExportStatus, LeadLabel


class ExportFilter(BaseModel):
    """Filter configuration for export."""

    label: Optional[Literal["GOOD", "RISKY", "TRASH", "ALL"]] = "GOOD"
    selected_ids: Optional[list[str]] = None
    columns: Optional[list[str]] = None


class ExportFile(BaseModel):
    """File information for export."""

    storage: Literal["local", "s3"] = "local"
    path: Optional[str] = None
    size_bytes: Optional[int] = None


class ExportError(BaseModel):
    """Error information for export."""

    message: Optional[str] = None


class Export(BaseModel):
    """Export document model for MongoDB."""

    id: Optional[str] = Field(default=None, alias="_id")
    user_id: str
    job_id: str

    filter: ExportFilter = Field(default_factory=ExportFilter)
    status: ExportStatus = ExportStatus.QUEUED

    file: ExportFile = Field(default_factory=ExportFile)
    error: Optional[ExportError] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


# =============================================================================
# API Request/Response Schemas
# =============================================================================


class ExportCreateRequest(BaseModel):
    """Request for creating an export."""

    label: Optional[Literal["GOOD", "RISKY", "TRASH", "ALL"]] = "GOOD"
    selected_ids: Optional[list[str]] = None
    columns: Optional[list[str]] = None


class ExportCreateResponse(BaseModel):
    """Response for export creation."""

    export_id: str
    status: ExportStatus


class ExportStatusResponse(BaseModel):
    """Response for export status."""

    export_id: str
    status: ExportStatus
    download_url: Optional[str] = None
    size_bytes: Optional[int] = None
