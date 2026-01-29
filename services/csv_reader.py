"""
LeadCleaner AI - CSV Reader Service
CSV parsing, preview, and normalization.
"""

import csv
import re
from pathlib import Path
from typing import Any, Iterator, Optional
from urllib.parse import urlparse

import tldextract

from app.exceptions import InvalidCSVError
from models.lead_types import LeadInput, LeadDerived


# Common email provider domains (not company domains)
PROVIDER_DOMAINS = {
    "gmail.com", "googlemail.com",
    "yahoo.com", "yahoo.co.uk", "yahoo.fr", "yahoo.de",
    "hotmail.com", "outlook.com", "live.com", "msn.com",
    "aol.com",
    "icloud.com", "me.com", "mac.com",
    "protonmail.com", "proton.me",
    "zoho.com",
    "mail.com",
    "yandex.com", "yandex.ru",
    "gmx.com", "gmx.de",
    "fastmail.com",
    "tutanota.com",
}


class CSVReaderService:
    """Service for CSV reading and normalization."""

    def __init__(self):
        self.provider_domains = PROVIDER_DOMAINS

    def preview_csv(self, path: str, rows: int = 50) -> dict[str, Any]:
        """
        Preview CSV file columns and sample rows.

        Args:
            path: Path to CSV file
            rows: Number of sample rows to return

        Returns:
            Dict with 'columns' and 'sample' keys
        """
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                # Try to detect delimiter
                sample = f.read(8192)
                f.seek(0)

                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                except csv.Error:
                    dialect = csv.excel

                reader = csv.DictReader(f, dialect=dialect)

                if not reader.fieldnames:
                    raise InvalidCSVError("CSV has no headers")

                columns = list(reader.fieldnames)
                sample_rows = []

                for i, row in enumerate(reader):
                    if i >= rows:
                        break
                    sample_rows.append(dict(row))

                return {
                    "columns": columns,
                    "sample": sample_rows,
                }

        except UnicodeDecodeError:
            # Try with latin-1
            try:
                with open(path, "r", encoding="latin-1", newline="") as f:
                    reader = csv.DictReader(f)
                    if not reader.fieldnames:
                        raise InvalidCSVError("CSV has no headers")

                    columns = list(reader.fieldnames)
                    sample_rows = []

                    for i, row in enumerate(reader):
                        if i >= rows:
                            break
                        sample_rows.append(dict(row))

                    return {
                        "columns": columns,
                        "sample": sample_rows,
                    }
            except Exception as e:
                raise InvalidCSVError(f"Failed to read CSV: {str(e)}")

        except Exception as e:
            raise InvalidCSVError(f"Failed to read CSV: {str(e)}")

    def count_rows(self, path: str) -> int:
        """
        Count total data rows in CSV (excluding header).

        Args:
            path: Path to CSV file

        Returns:
            Number of data rows
        """
        try:
            count = 0
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                next(reader, None)  # Skip header
                for _ in reader:
                    count += 1
            return count
        except UnicodeDecodeError:
            with open(path, "r", encoding="latin-1", newline="") as f:
                reader = csv.reader(f)
                next(reader, None)
                count = sum(1 for _ in reader)
            return count
        except Exception as e:
            raise InvalidCSVError(f"Failed to count rows: {str(e)}")

    def read_range(
        self,
        path: str,
        start_row: int,
        end_row: int,
    ) -> Iterator[dict[str, Any]]:
        """
        Read a range of rows from CSV.

        Args:
            path: Path to CSV file
            start_row: Start row index (0-based, after header)
            end_row: End row index (inclusive)

        Yields:
            Dict for each row
        """
        try:
            encoding = "utf-8-sig"
            try:
                with open(path, "r", encoding=encoding, newline="") as f:
                    f.read(1024)
            except UnicodeDecodeError:
                encoding = "latin-1"

            with open(path, "r", encoding=encoding, newline="") as f:
                # Detect dialect
                sample = f.read(8192)
                f.seek(0)

                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                except csv.Error:
                    dialect = csv.excel

                reader = csv.DictReader(f, dialect=dialect)

                for i, row in enumerate(reader):
                    if i < start_row:
                        continue
                    if i > end_row:
                        break
                    yield dict(row)

        except Exception as e:
            raise InvalidCSVError(f"Failed to read CSV range: {str(e)}")

    def map_and_normalize(
        self,
        row: dict[str, Any],
        mapping: dict[str, str],
    ) -> tuple[LeadInput, LeadDerived]:
        """
        Map CSV columns to LeadInput and derive normalized fields.

        Args:
            row: Raw CSV row as dict
            mapping: Column mapping (field -> csv_column)

        Returns:
            Tuple of (LeadInput, LeadDerived)
        """
        # Extract mapped values
        email = self._get_mapped_value(row, mapping.get("email"))
        name = self._get_mapped_value(row, mapping.get("name"))
        company = self._get_mapped_value(row, mapping.get("company"))
        website = self._get_mapped_value(row, mapping.get("website"))
        job_title = self._get_mapped_value(row, mapping.get("job_title"))

        # Normalize email
        email = self._normalize_email(email)

        # Create input
        lead_input = LeadInput(
            email=email,
            name=self._normalize_string(name),
            company=self._normalize_string(company),
            website=self._normalize_url(website),
            job_title=self._normalize_string(job_title),
            raw_row=row,
        )

        # Derive fields
        email_domain = self._extract_email_domain(email)
        root_domain = self._extract_root_domain(email_domain) if email_domain else None

        # Determine website
        website_final = None
        if website:
            website_final = self._normalize_url(website)
        elif root_domain and root_domain not in self.provider_domains:
            website_final = f"https://{root_domain}"

        is_provider = root_domain in self.provider_domains if root_domain else False

        lead_derived = LeadDerived(
            email_domain=email_domain,
            root_domain=root_domain,
            website_final=website_final,
            is_provider_domain=is_provider,
        )

        return lead_input, lead_derived

    def _get_mapped_value(
        self,
        row: dict[str, Any],
        column: Optional[str],
    ) -> Optional[str]:
        """Get value from row using column name."""
        if not column:
            return None
        value = row.get(column)
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return str(value)

    def _normalize_string(self, value: Optional[str]) -> Optional[str]:
        """Normalize string (trim whitespace)."""
        if not value:
            return None
        value = value.strip()
        return value if value else None

    def _normalize_email(self, email: Optional[str]) -> Optional[str]:
        """Normalize email (lowercase, trim)."""
        if not email:
            return None
        email = email.strip().lower()
        return email if email else None

    def _normalize_url(self, url: Optional[str]) -> Optional[str]:
        """Normalize URL (add scheme if missing)."""
        if not url:
            return None

        url = url.strip()
        if not url:
            return None

        # Add scheme if missing
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        return url

    def _extract_email_domain(self, email: Optional[str]) -> Optional[str]:
        """Extract domain from email address."""
        if not email or "@" not in email:
            return None
        try:
            return email.split("@")[1].lower()
        except (IndexError, AttributeError):
            return None

    def _extract_root_domain(self, domain: Optional[str]) -> Optional[str]:
        """
        Extract root domain from full domain.
        e.g., 'mail.acme.com' -> 'acme.com'
        """
        if not domain:
            return None

        try:
            extracted = tldextract.extract(domain)
            if extracted.domain and extracted.suffix:
                return f"{extracted.domain}.{extracted.suffix}"
            return domain
        except Exception:
            return domain
