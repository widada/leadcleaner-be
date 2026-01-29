"""
LeadCleaner AI - Job Batch Model
Pydantic models for batch tracking (idempotency).
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from models.enums import BatchStatus


class BatchCounts(BaseModel):
    """Counts for a batch."""

    good: int = 0
    risky: int = 0
    trash: int = 0


class BatchCost(BaseModel):
    """Cost tracking for a batch."""

    nb_calls: int = 0
    ai_calls: int = 0
    web_fetch: int = 0


class BatchError(BaseModel):
    """Error information for a batch."""

    message: Optional[str] = None
    detail: Optional[str] = None


class JobBatch(BaseModel):
    """Job batch document model for MongoDB."""

    id: Optional[str] = Field(default=None, alias="_id")
    job_id: str
    batch_no: int

    start_row: int
    end_row: int

    status: BatchStatus = BatchStatus.QUEUED

    counts: BatchCounts = Field(default_factory=BatchCounts)
    cost: BatchCost = Field(default_factory=BatchCost)
    error: Optional[BatchError] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
