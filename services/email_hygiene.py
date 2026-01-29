"""
LeadCleaner AI - Email Hygiene Service
Pre-check validation and NeverBounce integration.
"""

import re
from datetime import datetime
from typing import Optional

import dns.resolver
from email_validator import validate_email, EmailNotValidError

from app.config import settings
from app.exceptions import NeverBounceError
from models.enums import EmailPrecheckStatus, NeverBounceStatus
from models.lead_types import (
    LeadWorkItem,
    PrecheckResult,
    NeverBounceResult,
)


# Role-based email prefixes
ROLE_PREFIXES = {
    "info", "contact", "hello", "support", "help", "sales", "admin",
    "office", "team", "service", "billing", "accounts", "hr",
    "careers", "jobs", "press", "media", "marketing", "legal",
    "compliance", "privacy", "security", "abuse", "postmaster",
    "webmaster", "hostmaster", "noreply", "no-reply", "donotreply",
    "feedback", "enquiries", "enquiry", "general", "reception",
}

# Disposable email domains (subset - full list should be loaded from file)
DISPOSABLE_DOMAINS = {
    "tempmail.com", "throwaway.email", "guerrillamail.com", "mailinator.com",
    "10minutemail.com", "temp-mail.org", "fakeinbox.com", "trashmail.com",
    "dispostable.com", "sharklasers.com", "guerrillamail.info", "grr.la",
    "spam4.me", "binkmail.com", "safetymail.info", "mailnesia.com",
    "tempr.email", "discard.email", "discardmail.com", "spamgourmet.com",
    "mytrashmail.com", "mt2009.com", "thankyou2010.com", "spam.la",
    "dodgeit.com", "mintemail.com", "tempinbox.com", "emailondeck.com",
    "getnada.com", "mohmal.com", "yopmail.com", "maildrop.cc",
}


class EmailHygieneService:
    """Service for email validation and hygiene checks."""

    def __init__(self):
        self.role_prefixes = ROLE_PREFIXES
        self.disposable_domains = DISPOSABLE_DOMAINS
        self._load_external_lists()

    def _load_external_lists(self):
        """Load disposable domains from external file if available."""
        try:
            from pathlib import Path
            disposable_path = Path("data/disposable_domains.txt")
            if disposable_path.exists():
                with open(disposable_path, "r") as f:
                    for line in f:
                        domain = line.strip().lower()
                        if domain and not domain.startswith("#"):
                            self.disposable_domains.add(domain)
        except Exception:
            pass  # Use default list

    def precheck(
        self,
        lead: LeadWorkItem,
        use_mx_check: bool = False,
    ) -> PrecheckResult:
        """
        Perform pre-check validation on email.

        Args:
            lead: LeadWorkItem with input and derived data
            use_mx_check: Whether to perform MX record check

        Returns:
            PrecheckResult with status and flags
        """
        email = lead.input.email
        root_domain = lead.derived.root_domain
        reasons = []

        # Check for missing email
        if not email:
            return PrecheckResult(
                status=EmailPrecheckStatus.FAIL_MISSING_EMAIL,
                is_role_email=False,
                is_disposable=False,
                mx_ok=None,
                reasons=["Email address is missing"],
            )

        # Check syntax
        if not self._is_valid_syntax(email):
            return PrecheckResult(
                status=EmailPrecheckStatus.FAIL_SYNTAX,
                is_role_email=False,
                is_disposable=False,
                mx_ok=None,
                reasons=["Invalid email syntax"],
            )

        # Check for disposable domain
        is_disposable = self._is_disposable_domain(root_domain)
        if is_disposable:
            return PrecheckResult(
                status=EmailPrecheckStatus.FAIL_DISPOSABLE,
                is_role_email=False,
                is_disposable=True,
                mx_ok=None,
                reasons=["Disposable email domain"],
            )

        # Check for role-based email
        is_role = self._is_role_email(email)
        if is_role:
            reasons.append("Role-based email address")

        # Check if provider domain (gmail, etc.) - skip web fetch later
        is_provider = lead.derived.is_provider_domain
        if is_provider:
            return PrecheckResult(
                status=EmailPrecheckStatus.SKIP_PROVIDER_DOMAIN,
                is_role_email=is_role,
                is_disposable=False,
                mx_ok=None,
                reasons=reasons + ["Provider domain - no company website"],
            )

        # Optional MX check
        mx_ok = None
        if use_mx_check:
            mx_ok = self._check_mx_record(root_domain)
            if mx_ok is False:
                reasons.append("No MX records found")

        return PrecheckResult(
            status=EmailPrecheckStatus.PASS,
            is_role_email=is_role,
            is_disposable=False,
            mx_ok=mx_ok,
            reasons=reasons,
        )

    def _is_valid_syntax(self, email: str) -> bool:
        """Check if email has valid syntax."""
        try:
            validate_email(email, check_deliverability=False)
            return True
        except EmailNotValidError:
            return False

    def _is_disposable_domain(self, domain: Optional[str]) -> bool:
        """Check if domain is a disposable email provider."""
        if not domain:
            return False
        return domain.lower() in self.disposable_domains

    def _is_role_email(self, email: str) -> bool:
        """Check if email is a role-based address."""
        if not email or "@" not in email:
            return False

        local_part = email.split("@")[0].lower()

        # Check exact match
        if local_part in self.role_prefixes:
            return True

        # Check prefix patterns
        for prefix in self.role_prefixes:
            if local_part.startswith(f"{prefix}.") or local_part.startswith(f"{prefix}_"):
                return True

        return False

    def _check_mx_record(self, domain: Optional[str]) -> Optional[bool]:
        """Check if domain has MX records."""
        if not domain:
            return None

        try:
            dns.resolver.resolve(domain, "MX", lifetime=5)
            return True
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
            return False
        except Exception:
            return None  # Unknown on error

    def apply_hygiene_gate(
        self,
        lead: LeadWorkItem,
    ) -> dict:
        """
        Determine if lead should continue processing or be marked as TRASH.

        Args:
            lead: LeadWorkItem with precheck and neverbounce results

        Returns:
            Dict with 'should_continue' and 'hard_trash' flags
        """
        # Check precheck status
        if lead.precheck:
            status = lead.precheck.status
            if status in [
                EmailPrecheckStatus.FAIL_SYNTAX,
                EmailPrecheckStatus.FAIL_DISPOSABLE,
                EmailPrecheckStatus.FAIL_MISSING_EMAIL,
            ]:
                return {"should_continue": False, "hard_trash": True}

        # Check NeverBounce status
        if lead.neverbounce:
            nb_status = lead.neverbounce.status
            if nb_status in [NeverBounceStatus.INVALID, NeverBounceStatus.DISPOSABLE]:
                return {"should_continue": False, "hard_trash": True}

        return {"should_continue": True, "hard_trash": False}


class NeverBounceService:
    """Service for NeverBounce email verification."""

    def __init__(self):
        self.api_key = settings.neverbounce_api_key
        self.base_url = "https://api.neverbounce.com/v4"

    async def verify_single(self, email: str) -> NeverBounceResult:
        """
        Verify a single email address.

        Args:
            email: Email address to verify

        Returns:
            NeverBounceResult
        """
        if not self.api_key or self.api_key == "your_neverbounce_api_key_here":
            # Return unknown if no API key configured
            return NeverBounceResult(
                status=NeverBounceStatus.UNKNOWN,
                checked_at=datetime.utcnow(),
                raw={"error": "API key not configured"},
            )

        import httpx

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/single/check",
                    params={
                        "key": self.api_key,
                        "email": email,
                    },
                )

                if response.status_code != 200:
                    raise NeverBounceError(
                        f"API error: {response.status_code}",
                        retryable=response.status_code >= 500,
                    )

                data = response.json()
                status = self._normalize_status(data.get("result"))

                return NeverBounceResult(
                    status=status,
                    checked_at=datetime.utcnow(),
                    raw=data,
                )

        except httpx.TimeoutException:
            raise NeverBounceError("Request timeout", retryable=True)
        except httpx.RequestError as e:
            raise NeverBounceError(f"Request error: {str(e)}", retryable=True)

    def verify_single_sync(self, email: str) -> NeverBounceResult:
        """Synchronous version for Celery workers."""
        if not self.api_key or self.api_key == "your_neverbounce_api_key_here":
            return NeverBounceResult(
                status=NeverBounceStatus.UNKNOWN,
                checked_at=datetime.utcnow(),
                raw={"error": "API key not configured"},
            )

        import httpx

        try:
            with httpx.Client(timeout=30) as client:
                response = client.get(
                    f"{self.base_url}/single/check",
                    params={
                        "key": self.api_key,
                        "email": email,
                    },
                )

                if response.status_code != 200:
                    raise NeverBounceError(
                        f"API error: {response.status_code}",
                        retryable=response.status_code >= 500,
                    )

                data = response.json()
                status = self._normalize_status(data.get("result"))

                return NeverBounceResult(
                    status=status,
                    checked_at=datetime.utcnow(),
                    raw=data,
                )

        except httpx.TimeoutException:
            raise NeverBounceError("Request timeout", retryable=True)
        except httpx.RequestError as e:
            raise NeverBounceError(f"Request error: {str(e)}", retryable=True)

    def verify_bulk_sync(self, emails: list[str]) -> dict[str, NeverBounceResult]:
        """
        Verify multiple emails (sync version for Celery).
        For MVP, iterates single checks. Can be optimized with NB bulk API later.

        Args:
            emails: List of email addresses

        Returns:
            Dict mapping email to NeverBounceResult
        """
        results = {}

        for email in emails:
            try:
                results[email] = self.verify_single_sync(email)
            except NeverBounceError:
                # On error, mark as unknown
                results[email] = NeverBounceResult(
                    status=NeverBounceStatus.UNKNOWN,
                    checked_at=datetime.utcnow(),
                    raw={"error": "Verification failed"},
                )

        return results

    def _normalize_status(self, result: Optional[str]) -> NeverBounceStatus:
        """Normalize NeverBounce result to our enum."""
        if not result:
            return NeverBounceStatus.UNKNOWN

        mapping = {
            "valid": NeverBounceStatus.VALID,
            "invalid": NeverBounceStatus.INVALID,
            "disposable": NeverBounceStatus.DISPOSABLE,
            "catchall": NeverBounceStatus.CATCH_ALL,
            "unknown": NeverBounceStatus.UNKNOWN,
        }

        return mapping.get(result.lower(), NeverBounceStatus.UNKNOWN)


# Service instances
def get_email_hygiene_service() -> EmailHygieneService:
    """Get email hygiene service instance."""
    return EmailHygieneService()


def get_neverbounce_service() -> NeverBounceService:
    """Get NeverBounce service instance."""
    return NeverBounceService()
