"""
LeadCleaner AI - Enumerations
All status enums and categorical values.
"""

from enum import Enum


# =============================================================================
# Job & Processing Status
# =============================================================================


class JobStatus(str, Enum):
    """Status of a processing job."""

    DRAFT = "draft"  # File uploaded, not yet mapped
    READY = "ready"  # Mapping complete, ready to start
    QUEUED = "queued"  # Enqueued to worker
    PROCESSING = "processing"  # Worker is processing
    COMPLETED = "completed"  # Successfully finished
    FAILED = "failed"  # Fatal error
    CANCELED = "canceled"  # User canceled


class LeadLabel(str, Enum):
    """Final classification label for a lead."""

    GOOD = "GOOD"
    RISKY = "RISKY"
    TRASH = "TRASH"


class ExportStatus(str, Enum):
    """Status of an export job."""

    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class BatchStatus(str, Enum):
    """Status of a processing batch."""

    QUEUED = "queued"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


# =============================================================================
# Email Hygiene Status
# =============================================================================


class EmailPrecheckStatus(str, Enum):
    """Result of email pre-check validation."""

    PASS = "pass"
    FAIL_SYNTAX = "fail_syntax"
    FAIL_DISPOSABLE = "fail_disposable"
    FAIL_MISSING_EMAIL = "fail_missing_email"
    SKIP_PROVIDER_DOMAIN = "skip_provider_domain"


class NeverBounceStatus(str, Enum):
    """Normalized NeverBounce verification status."""

    VALID = "valid"
    INVALID = "invalid"
    CATCH_ALL = "catch_all"
    DISPOSABLE = "disposable"
    UNKNOWN = "unknown"
    RISKY = "risky"


# =============================================================================
# AI Agent Enums
# =============================================================================


class YesNoUnknown(str, Enum):
    """Generic yes/no/unknown status."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class CompanyRealStatus(str, Enum):
    """Status of company reality check."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class DecisionMakerStatus(str, Enum):
    """Status of decision maker classification."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class Seniority(str, Enum):
    """Seniority level of a contact."""

    C_LEVEL = "c-level"
    VP = "vp"
    DIRECTOR = "director"
    MANAGER = "manager"
    INDIVIDUAL = "individual"
    UNKNOWN = "unknown"


class Department(str, Enum):
    """Functional department."""

    SALES = "sales"
    MARKETING = "marketing"
    OPERATIONS = "ops"
    IT = "it"
    FINANCE = "finance"
    HR = "hr"
    LEGAL = "legal"
    PRODUCT = "product"
    ENGINEERING = "engineering"
    CUSTOMER_SUCCESS = "customer_success"
    PROCUREMENT = "procurement"
    UNKNOWN = "unknown"


class BusinessType(str, Enum):
    """Business model type."""

    B2B = "B2B"
    B2C = "B2C"
    UNKNOWN = "unknown"


class SizeRange(str, Enum):
    """Company employee size range."""

    R_1_10 = "1-10"
    R_11_50 = "11-50"
    R_51_200 = "51-200"
    R_201_500 = "201-500"
    R_501_1000 = "501-1000"
    R_1000_PLUS = "1000+"
    UNKNOWN = "unknown"


class CompanyRiskFlag(str, Enum):
    """Risk flags for company reality check."""

    SITE_DOWN = "site_down"
    PARKED_DOMAIN = "parked_domain"
    THIN_CONTENT = "thin_content"
    SUSPICIOUS_KEYWORDS = "suspicious_keywords"
    BRAND_IMPERSONATION = "brand_impersonation"
    MISMATCH_COMPANY_DOMAIN = "mismatch_company_domain"
    PHISHING_LIKE = "phishing_like"
    UNKNOWN = "unknown"
