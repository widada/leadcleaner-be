"""
LeadCleaner AI - Lead Types
Pydantic models for lead processing pipeline.
"""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from models.enums import (
    BusinessType,
    CompanyRiskFlag,
    EmailPrecheckStatus,
    LeadLabel,
    NeverBounceStatus,
    Seniority,
    Department,
    YesNoUnknown,
    SizeRange,
)


# =============================================================================
# Input & Derived Types
# =============================================================================


class LeadInput(BaseModel):
    """Raw input data from CSV row."""

    email: Optional[str] = None
    name: Optional[str] = None
    company: Optional[str] = None
    website: Optional[str] = None
    job_title: Optional[str] = None
    raw_row: Optional[dict[str, Any]] = Field(default=None, description="Original CSV row data")


class LeadDerived(BaseModel):
    """Derived/normalized data from input."""

    email_domain: Optional[str] = None
    root_domain: Optional[str] = None
    website_final: Optional[str] = None
    is_provider_domain: bool = False


# =============================================================================
# Pre-check Results
# =============================================================================


class PrecheckResult(BaseModel):
    """Result of email pre-check validation."""

    status: EmailPrecheckStatus
    is_role_email: bool = False
    is_disposable: bool = False
    mx_ok: Optional[bool] = None
    reasons: list[str] = Field(default_factory=list)


# =============================================================================
# NeverBounce Result
# =============================================================================


class NeverBounceResult(BaseModel):
    """Result from NeverBounce verification."""

    status: NeverBounceStatus = NeverBounceStatus.UNKNOWN
    checked_at: Optional[datetime] = None
    raw: Optional[dict[str, Any]] = None


# =============================================================================
# Web Snapshot Types
# =============================================================================


class PageSnapshot(BaseModel):
    """Snapshot of a single web page."""

    url: Optional[str] = None
    status: Optional[int] = None
    title: Optional[str] = None
    meta: Optional[str] = None
    h1: Optional[str] = None
    text: Optional[str] = Field(default=None, max_length=3500)


class WebSnapshotData(BaseModel):
    """Cached web snapshot for a domain."""

    root_domain: str
    fetched_at: datetime
    final_url: Optional[str] = None
    http_status: Optional[int] = None
    error: Optional[str] = None

    pages: dict[str, PageSnapshot] = Field(default_factory=dict)  # home, about, careers, contact

    flags: list[CompanyRiskFlag] = Field(default_factory=list)
    signals: dict[str, Any] = Field(default_factory=dict)


# =============================================================================
# AI Agent Results
# =============================================================================


class DecisionMakerResult(BaseModel):
    """Result from Decision Maker AI agent."""

    status: YesNoUnknown = YesNoUnknown.UNKNOWN
    seniority: Seniority = Seniority.UNKNOWN
    department: Department = Department.UNKNOWN
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reason: str = Field(default="", max_length=240)

    class Config:
        extra = "forbid"


class CompanyRealityResult(BaseModel):
    """Result from Company Reality AI agent."""

    status: YesNoUnknown = YesNoUnknown.UNKNOWN
    risk_flags: list[CompanyRiskFlag] = Field(default_factory=list, max_length=8)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reason: str = Field(default="", max_length=240)

    class Config:
        extra = "forbid"


class EnrichmentResult(BaseModel):
    """Result from Enrichment AI agent."""

    industry: str = Field(default="unknown", max_length=80)
    size_range: SizeRange = SizeRange.UNKNOWN
    business_type: BusinessType = BusinessType.UNKNOWN
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    class Config:
        extra = "forbid"


class AIResults(BaseModel):
    """Combined AI results for a lead."""

    decision_maker: Optional[DecisionMakerResult] = None
    company_real: Optional[CompanyRealityResult] = None
    enrichment: Optional[EnrichmentResult] = None


# =============================================================================
# Scoring Result
# =============================================================================


class ScoreBreakdown(BaseModel):
    """Breakdown of score components."""

    deliverability: float = 0.0
    decision_maker: float = 0.0
    company_real: float = 0.0
    enrichment: float = 0.0
    penalty: float = 0.0


class ScoringResult(BaseModel):
    """Final scoring result for a lead."""

    score: float = Field(ge=0.0, le=100.0)
    label: LeadLabel
    breakdown: ScoreBreakdown
    reasons: list[str] = Field(default_factory=list)


# =============================================================================
# Web Reference (stored in lead)
# =============================================================================


class WebReference(BaseModel):
    """Reference to web snapshot stored in lead."""

    snapshot_id: Optional[str] = None
    flags: list[CompanyRiskFlag] = Field(default_factory=list)
    fetched_at: Optional[datetime] = None


# =============================================================================
# Lead Work Item (pipeline object)
# =============================================================================


class LeadWorkItem(BaseModel):
    """Complete lead object used during processing pipeline."""

    job_id: str
    user_id: str

    input: LeadInput
    derived: LeadDerived = Field(default_factory=LeadDerived)

    precheck: Optional[PrecheckResult] = None
    neverbounce: Optional[NeverBounceResult] = None
    web: Optional[WebReference] = None
    ai: Optional[AIResults] = None
    scoring: Optional[ScoringResult] = None

    # Processing state
    is_final: bool = False
    final_label: Optional[LeadLabel] = None  # Set early if TRASH


class ProcessingStep(BaseModel):
    """Current processing step for a lead."""

    step: str
    is_final: bool = False
    updated_at: datetime = Field(default_factory=datetime.utcnow)
