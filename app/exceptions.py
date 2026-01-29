"""
LeadCleaner AI - Custom Exceptions
Standardized exceptions for consistent error handling.
"""

from typing import Any, Optional


class LeadCleanerError(Exception):
    """Base exception for LeadCleaner application."""

    def __init__(
        self,
        message: str,
        code: str = "UNKNOWN_ERROR",
        detail: Optional[Any] = None,
    ):
        self.message = message
        self.code = code
        self.detail = detail
        super().__init__(self.message)

    def to_dict(self) -> dict:
        """Convert exception to dictionary for API response."""
        return {
            "code": self.code,
            "message": self.message,
            "detail": self.detail,
        }


# =============================================================================
# Storage Errors
# =============================================================================


class StorageError(LeadCleanerError):
    """Error related to file storage operations."""

    def __init__(
        self,
        message: str,
        code: str = "STORAGE_ERROR",
        detail: Optional[Any] = None,
    ):
        super().__init__(message, code, detail)


class FileNotFoundError(StorageError):
    """File not found in storage."""

    def __init__(self, path: str):
        super().__init__(
            message=f"File not found: {path}",
            code="FILE_NOT_FOUND",
            detail={"path": path},
        )


class FileUploadError(StorageError):
    """Error during file upload."""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, code="FILE_UPLOAD_ERROR", detail=detail)


class FileTooLargeError(StorageError):
    """Uploaded file exceeds size limit."""

    def __init__(self, size: int, max_size: int):
        super().__init__(
            message=f"File too large: {size} bytes (max: {max_size} bytes)",
            code="FILE_TOO_LARGE",
            detail={"size": size, "max_size": max_size},
        )


# =============================================================================
# Validation Errors
# =============================================================================


class ValidationError(LeadCleanerError):
    """Validation error for input data."""

    def __init__(
        self,
        message: str,
        code: str = "VALIDATION_ERROR",
        detail: Optional[Any] = None,
    ):
        super().__init__(message, code, detail)


class InvalidCSVError(ValidationError):
    """Invalid CSV file format."""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, code="INVALID_CSV", detail=detail)


class MappingError(ValidationError):
    """Error in column mapping configuration."""

    def __init__(self, message: str, detail: Optional[Any] = None):
        super().__init__(message, code="MAPPING_ERROR", detail=detail)


# =============================================================================
# External Service Errors
# =============================================================================


class ExternalServiceError(LeadCleanerError):
    """Error from external service (NeverBounce, OpenAI, etc.)."""

    def __init__(
        self,
        service: str,
        message: str,
        code: str = "EXTERNAL_SERVICE_ERROR",
        detail: Optional[Any] = None,
        retryable: bool = False,
    ):
        self.service = service
        self.retryable = retryable
        super().__init__(message, code, detail)

    def to_dict(self) -> dict:
        """Convert exception to dictionary."""
        d = super().to_dict()
        d["service"] = self.service
        d["retryable"] = self.retryable
        return d


class NeverBounceError(ExternalServiceError):
    """Error from NeverBounce API."""

    def __init__(
        self,
        message: str,
        code: str = "NEVERBOUNCE_ERROR",
        detail: Optional[Any] = None,
        retryable: bool = True,
    ):
        super().__init__(
            service="neverbounce",
            message=message,
            code=code,
            detail=detail,
            retryable=retryable,
        )


class OpenAIError(ExternalServiceError):
    """Error from OpenAI API."""

    def __init__(
        self,
        message: str,
        code: str = "OPENAI_ERROR",
        detail: Optional[Any] = None,
        retryable: bool = True,
    ):
        super().__init__(
            service="openai",
            message=message,
            code=code,
            detail=detail,
            retryable=retryable,
        )


class WebFetchError(ExternalServiceError):
    """Error during web page fetching."""

    def __init__(
        self,
        message: str,
        code: str = "WEB_FETCH_ERROR",
        detail: Optional[Any] = None,
        retryable: bool = True,
    ):
        super().__init__(
            service="web_fetch",
            message=message,
            code=code,
            detail=detail,
            retryable=retryable,
        )


# =============================================================================
# Auth & Authorization Errors
# =============================================================================


class AuthError(LeadCleanerError):
    """Authentication/authorization error."""

    def __init__(
        self,
        message: str,
        code: str = "AUTH_ERROR",
        detail: Optional[Any] = None,
    ):
        super().__init__(message, code, detail)


class InvalidAPIKeyError(AuthError):
    """Invalid or missing API key."""

    def __init__(self):
        super().__init__(
            message="Invalid or missing API key",
            code="INVALID_API_KEY",
        )


class InsufficientCreditsError(AuthError):
    """User has insufficient credits."""

    def __init__(self, required: int, available: int):
        super().__init__(
            message=f"Insufficient credits: required {required}, available {available}",
            code="INSUFFICIENT_CREDITS",
            detail={"required": required, "available": available},
        )


# =============================================================================
# Job Errors
# =============================================================================


class JobError(LeadCleanerError):
    """Error related to job processing."""

    def __init__(
        self,
        message: str,
        code: str = "JOB_ERROR",
        detail: Optional[Any] = None,
    ):
        super().__init__(message, code, detail)


class JobNotFoundError(JobError):
    """Job not found."""

    def __init__(self, job_id: str):
        super().__init__(
            message=f"Job not found: {job_id}",
            code="JOB_NOT_FOUND",
            detail={"job_id": job_id},
        )


class InvalidJobStatusError(JobError):
    """Job is not in valid status for requested operation."""

    def __init__(self, job_id: str, current_status: str, required_status: list[str]):
        super().__init__(
            message=f"Job {job_id} is in status '{current_status}', required: {required_status}",
            code="INVALID_JOB_STATUS",
            detail={
                "job_id": job_id,
                "current_status": current_status,
                "required_status": required_status,
            },
        )


# =============================================================================
# Database Errors
# =============================================================================


class DatabaseError(LeadCleanerError):
    """Database operation error."""

    def __init__(
        self,
        message: str,
        code: str = "DATABASE_ERROR",
        detail: Optional[Any] = None,
    ):
        super().__init__(message, code, detail)


class DuplicateKeyError(DatabaseError):
    """Duplicate key violation."""

    def __init__(self, collection: str, key: str):
        super().__init__(
            message=f"Duplicate key in {collection}: {key}",
            code="DUPLICATE_KEY",
            detail={"collection": collection, "key": key},
        )
