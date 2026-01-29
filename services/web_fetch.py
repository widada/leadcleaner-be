"""
LeadCleaner AI - Web Fetch Service
Website crawling and content extraction.
"""

import asyncio
import re
from datetime import datetime
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.exceptions import WebFetchError
from db.repositories.web_snapshots import SyncWebSnapshotsRepository
from models.enums import CompanyRiskFlag
from models.web_snapshot import WebSnapshot, PageSnapshotDoc, WebSnapshotSignals
from models.lead_types import LeadWorkItem


# Patterns for detecting various page types
ABOUT_PATTERNS = [
    r"/about", r"/about-us", r"/company", r"/who-we-are", r"/our-story",
]
CAREERS_PATTERNS = [
    r"/careers", r"/jobs", r"/join-us", r"/work-with-us", r"/hiring",
]
CONTACT_PATTERNS = [
    r"/contact", r"/contact-us", r"/get-in-touch", r"/reach-us", r"/locations",
]

# Suspicious keywords for phishing/scam detection
SUSPICIOUS_KEYWORDS = [
    "verify your account", "confirm your identity", "update your payment",
    "suspended account", "unusual activity", "security alert",
    "click here immediately", "act now", "limited time",
    "you have won", "congratulations winner", "claim your prize",
]

# Parked domain indicators
PARKED_INDICATORS = [
    "domain for sale", "this domain is for sale", "buy this domain",
    "domain parking", "parked domain", "domain is parked",
    "coming soon", "under construction", "website coming",
]


class WebFetchService:
    """Service for fetching and analyzing company websites."""

    def __init__(self):
        self.timeout = settings.web_fetch_timeout
        self.max_pages = settings.web_max_pages
        self.max_text_length = 3000
        self.semaphore = asyncio.Semaphore(settings.web_fetch_concurrency)

    async def get_or_fetch_snapshot(
        self,
        root_domain: str,
        website_url: Optional[str] = None,
    ) -> WebSnapshot:
        """
        Get cached snapshot or fetch fresh one.

        Args:
            root_domain: Root domain for caching
            website_url: Full URL to fetch (optional)

        Returns:
            WebSnapshot with fetched data
        """
        # Check cache first (sync call, runs in thread)
        cached = await asyncio.to_thread(
            SyncWebSnapshotsRepository.get_fresh, root_domain
        )
        if cached:
            return cached

        # Fetch fresh
        snapshot = await self._fetch_website(root_domain, website_url)

        # Save to cache
        await asyncio.to_thread(SyncWebSnapshotsRepository.upsert, snapshot)

        return snapshot

    def get_or_fetch_snapshot_sync(
        self,
        root_domain: str,
        website_url: Optional[str] = None,
    ) -> WebSnapshot:
        """Synchronous version for Celery workers."""
        # Check cache
        cached = SyncWebSnapshotsRepository.get_fresh(root_domain)
        if cached:
            return cached

        # Fetch fresh (run async in sync context)
        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        snapshot = loop.run_until_complete(
            self._fetch_website(root_domain, website_url)
        )

        # Save to cache
        SyncWebSnapshotsRepository.upsert(snapshot)

        return snapshot

    async def _fetch_website(
        self,
        root_domain: str,
        website_url: Optional[str] = None,
    ) -> WebSnapshot:
        """Fetch website and extract content."""
        base_url = website_url or f"https://{root_domain}"

        snapshot = WebSnapshot(
            root_domain=root_domain,
            fetched_at=datetime.utcnow(),
            pages={},
            flags=[],
            signals=WebSnapshotSignals(),
        )

        async with self.semaphore:
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout,
                    follow_redirects=True,
                    verify=False,  # Some company sites have cert issues
                ) as client:
                    # Fetch homepage
                    home_page = await self._fetch_page(client, base_url)
                    snapshot.pages["home"] = home_page
                    snapshot.final_url = home_page.url
                    snapshot.http_status = home_page.status

                    if home_page.status and home_page.status >= 400:
                        snapshot.flags.append(CompanyRiskFlag.SITE_DOWN)
                        return snapshot

                    # Find additional pages from homepage
                    if home_page.text and self.max_pages > 1:
                        links = self._extract_internal_links(base_url, home_page.text)
                        additional_pages = self._categorize_links(links)

                        pages_fetched = 1
                        for page_type, url in additional_pages.items():
                            if pages_fetched >= self.max_pages:
                                break
                            if url:
                                page = await self._fetch_page(client, url)
                                snapshot.pages[page_type] = page
                                pages_fetched += 1

                    # Analyze content for flags
                    snapshot.flags = self._compute_flags(snapshot)
                    snapshot.signals = self._extract_signals(snapshot)

            except httpx.TimeoutException:
                snapshot.error = "Connection timeout"
                snapshot.flags.append(CompanyRiskFlag.SITE_DOWN)
            except httpx.RequestError as e:
                snapshot.error = f"Connection error: {str(e)[:100]}"
                snapshot.flags.append(CompanyRiskFlag.SITE_DOWN)
            except Exception as e:
                snapshot.error = f"Fetch error: {str(e)[:100]}"

        return snapshot

    async def _fetch_page(
        self,
        client: httpx.AsyncClient,
        url: str,
    ) -> PageSnapshotDoc:
        """Fetch a single page and extract content."""
        page = PageSnapshotDoc(url=url)

        try:
            response = await client.get(url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; LeadCleanerBot/1.0)",
                "Accept": "text/html,application/xhtml+xml",
            })

            page.status = response.status_code
            page.url = str(response.url)  # Final URL after redirects

            if response.status_code != 200:
                return page

            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type.lower():
                return page

            html = response.text
            soup = BeautifulSoup(html, "lxml")

            # Extract metadata
            page.title = self._extract_title(soup)
            page.meta = self._extract_meta_description(soup)
            page.h1 = self._extract_h1(soup)
            page.text = self._extract_text(soup)

        except Exception:
            pass  # Return partial page on error

        return page

    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract page title."""
        title_tag = soup.find("title")
        if title_tag and title_tag.string:
            return title_tag.string.strip()[:200]
        return None

    def _extract_meta_description(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract meta description."""
        meta = soup.find("meta", attrs={"name": "description"})
        if meta and meta.get("content"):
            return meta["content"].strip()[:500]
        return None

    def _extract_h1(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract first H1."""
        h1 = soup.find("h1")
        if h1:
            return h1.get_text(strip=True)[:200]
        return None

    def _extract_text(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract clean text content."""
        # Remove script, style, nav, footer
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()

        text = soup.get_text(separator=" ", strip=True)

        # Clean up whitespace
        text = re.sub(r"\s+", " ", text)

        # Truncate
        if len(text) > self.max_text_length:
            text = text[:self.max_text_length]

        return text if text else None

    def _extract_internal_links(self, base_url: str, html: str) -> list[str]:
        """Extract internal links from HTML."""
        soup = BeautifulSoup(html, "lxml")
        base_domain = urlparse(base_url).netloc

        links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]

            # Make absolute URL
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)

            # Only internal links
            if parsed.netloc == base_domain or not parsed.netloc:
                # Skip anchors, javascript, mailto
                if not parsed.scheme or parsed.scheme in ("http", "https"):
                    links.append(full_url)

        return list(set(links))

    def _categorize_links(self, links: list[str]) -> dict[str, Optional[str]]:
        """Categorize links into about/careers/contact."""
        result = {"about": None, "careers": None, "contact": None}

        for link in links:
            path = urlparse(link).path.lower()

            if not result["about"]:
                for pattern in ABOUT_PATTERNS:
                    if re.search(pattern, path):
                        result["about"] = link
                        break

            if not result["careers"]:
                for pattern in CAREERS_PATTERNS:
                    if re.search(pattern, path):
                        result["careers"] = link
                        break

            if not result["contact"]:
                for pattern in CONTACT_PATTERNS:
                    if re.search(pattern, path):
                        result["contact"] = link
                        break

        return result

    def _compute_flags(self, snapshot: WebSnapshot) -> list[CompanyRiskFlag]:
        """Compute risk flags from snapshot content."""
        flags = list(snapshot.flags)  # Keep existing flags

        # Combine all text
        all_text = ""
        for page_data in snapshot.pages.values():
            if page_data and page_data.text:
                all_text += " " + page_data.text.lower()

        if not all_text.strip():
            if CompanyRiskFlag.SITE_DOWN not in flags:
                flags.append(CompanyRiskFlag.THIN_CONTENT)
            return flags

        # Check for parked domain
        for indicator in PARKED_INDICATORS:
            if indicator in all_text:
                flags.append(CompanyRiskFlag.PARKED_DOMAIN)
                break

        # Check for suspicious keywords
        suspicious_count = 0
        for keyword in SUSPICIOUS_KEYWORDS:
            if keyword in all_text:
                suspicious_count += 1

        if suspicious_count >= 2:
            flags.append(CompanyRiskFlag.SUSPICIOUS_KEYWORDS)

        # Check for thin content
        if len(all_text.strip()) < 200:
            if CompanyRiskFlag.THIN_CONTENT not in flags:
                flags.append(CompanyRiskFlag.THIN_CONTENT)

        return list(set(flags))

    def _extract_signals(self, snapshot: WebSnapshot) -> WebSnapshotSignals:
        """Extract useful signals from snapshot."""
        signals = WebSnapshotSignals()

        all_text = ""
        for page_data in snapshot.pages.values():
            if page_data and page_data.text:
                all_text += " " + page_data.text

        if not all_text:
            return signals

        # Detect language (simple heuristic)
        # Could use langdetect library for better accuracy
        signals.language = "en"  # Default

        # Check for address patterns
        address_pattern = r"\d+\s+[\w\s]+(?:street|st|avenue|ave|road|rd|boulevard|blvd)"
        if re.search(address_pattern, all_text.lower()):
            signals.has_address = True

        # Check for phone patterns
        phone_pattern = r"[\+]?[\d\s\-\(\)]{10,}"
        if re.search(phone_pattern, all_text):
            signals.has_phone = True

        # Check for email
        email_pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
        if re.search(email_pattern, all_text):
            signals.has_contact_email = True

        return signals

    def compute_company_flags(
        self,
        snapshot: WebSnapshot,
        lead: LeadWorkItem,
    ) -> list[CompanyRiskFlag]:
        """
        Compute company-specific flags including brand impersonation check.

        Args:
            snapshot: WebSnapshot data
            lead: LeadWorkItem with company info

        Returns:
            List of risk flags
        """
        flags = list(snapshot.flags)

        # Check for brand impersonation
        if lead.input.company and snapshot.pages.get("home"):
            home_page = snapshot.pages["home"]
            company_lower = lead.input.company.lower()

            # Check if company name appears in website
            all_text = ""
            if home_page.title:
                all_text += " " + home_page.title.lower()
            if home_page.text:
                all_text += " " + home_page.text.lower()

            # Simple heuristic: if company name not found at all, might be mismatch
            # More sophisticated: check for well-known brand names
            well_known_brands = {
                "google", "microsoft", "apple", "amazon", "facebook", "meta",
                "netflix", "paypal", "ebay", "walmart", "target", "costco",
            }

            if company_lower in well_known_brands:
                # For well-known brands, domain should match
                domain_lower = lead.derived.root_domain.lower() if lead.derived.root_domain else ""
                if company_lower not in domain_lower:
                    flags.append(CompanyRiskFlag.BRAND_IMPERSONATION)

        return list(set(flags))


# Service factory
def get_web_fetch_service() -> WebFetchService:
    """Get web fetch service instance."""
    return WebFetchService()


class WebFetchServiceSync:
    """Synchronous web fetch service for Celery workers."""

    def __init__(self, snapshots_repo=None):
        self.snapshots_repo = snapshots_repo
        self.timeout = settings.web_fetch_timeout
        self.max_pages = settings.web_max_pages
        self.max_text_length = 3000

    def get_or_fetch_snapshot(self, root_domain: str, website_url: str = None):
        """
        Get cached snapshot or fetch fresh one.

        Args:
            root_domain: Root domain for caching
            website_url: Full URL to fetch (optional)

        Returns:
            Snapshot data object or None
        """
        # Check cache first
        if self.snapshots_repo:
            cached = self.snapshots_repo.get_fresh(root_domain)
            if cached:
                return cached

        # Fetch fresh using httpx sync client
        snapshot_data = self._fetch_website_sync(root_domain, website_url)

        # Save to cache
        if self.snapshots_repo and snapshot_data:
            self.snapshots_repo.upsert(snapshot_data)

        # Return as object
        from db.repositories.web_snapshots import _SnapshotData, _doc_to_snapshot
        return _doc_to_snapshot(snapshot_data) if snapshot_data else None

    def _fetch_website_sync(self, root_domain: str, website_url: str = None) -> dict:
        """Fetch website synchronously."""
        import httpx

        base_url = website_url or f"https://{root_domain}"

        snapshot_data = {
            "root_domain": root_domain,
            "fetched_at": datetime.now(),
            "main_page": None,
            "about_page": None,
            "contact_page": None,
            "careers_page": None,
            "flags": [],
            "error": None,
        }

        try:
            with httpx.Client(
                timeout=self.timeout,
                follow_redirects=True,
                verify=False,
            ) as client:
                # Fetch homepage
                response = client.get(base_url, headers={
                    "User-Agent": "Mozilla/5.0 (compatible; LeadCleanerBot/1.0)",
                    "Accept": "text/html,application/xhtml+xml",
                })

                if response.status_code >= 400:
                    snapshot_data["flags"].append(CompanyRiskFlag.SITE_DOWN.value)
                    snapshot_data["error"] = f"HTTP {response.status_code}"
                    return snapshot_data

                # Parse homepage
                snapshot_data["main_page"] = self._parse_page(response)

                # Extract links for other pages
                soup = BeautifulSoup(response.text, "html.parser")
                links = self._extract_links_sync(base_url, soup)

                # Fetch about, contact, careers pages
                if links.get("about"):
                    try:
                        resp = client.get(links["about"])
                        if resp.status_code == 200:
                            snapshot_data["about_page"] = self._parse_page(resp)
                    except Exception:
                        pass

                if links.get("contact"):
                    try:
                        resp = client.get(links["contact"])
                        if resp.status_code == 200:
                            snapshot_data["contact_page"] = self._parse_page(resp)
                    except Exception:
                        pass

                if links.get("careers"):
                    try:
                        resp = client.get(links["careers"])
                        if resp.status_code == 200:
                            snapshot_data["careers_page"] = self._parse_page(resp)
                    except Exception:
                        pass

                # Compute flags
                snapshot_data["flags"] = self._compute_flags_sync(snapshot_data)

        except httpx.TimeoutException:
            snapshot_data["error"] = "Connection timeout"
            snapshot_data["flags"].append(CompanyRiskFlag.SITE_DOWN.value)
        except Exception as e:
            snapshot_data["error"] = str(e)[:200]
            snapshot_data["flags"].append(CompanyRiskFlag.SITE_DOWN.value)

        return snapshot_data

    def _parse_page(self, response) -> dict:
        """Parse HTML response into page data."""
        soup = BeautifulSoup(response.text, "html.parser")

        # Extract title
        title = ""
        title_tag = soup.find("title")
        if title_tag:
            title = title_tag.get_text(strip=True)[:200]

        # Extract meta description
        meta_desc = ""
        meta_tag = soup.find("meta", attrs={"name": "description"})
        if meta_tag and meta_tag.get("content"):
            meta_desc = meta_tag["content"][:500]

        # Extract H1s
        h1_texts = []
        for h1 in soup.find_all("h1", limit=5):
            text = h1.get_text(strip=True)
            if text:
                h1_texts.append(text[:100])

        # Extract text content
        # Remove script/style elements
        for element in soup(["script", "style", "nav", "footer", "header"]):
            element.decompose()

        text_content = soup.get_text(separator=" ", strip=True)
        text_content = re.sub(r"\s+", " ", text_content)[:self.max_text_length]

        return {
            "title": title,
            "meta_description": meta_desc,
            "h1_texts": h1_texts,
            "text_content": text_content,
        }

    def _extract_links_sync(self, base_url: str, soup) -> dict:
        """Extract categorized internal links."""
        links = {"about": None, "contact": None, "careers": None}

        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            full_url = urljoin(base_url, href)

            # Only internal links
            if urlparse(base_url).netloc not in full_url:
                continue

            href_lower = href.lower()

            # Check patterns
            for pattern in ABOUT_PATTERNS:
                if re.search(pattern, href_lower) and not links["about"]:
                    links["about"] = full_url

            for pattern in CONTACT_PATTERNS:
                if re.search(pattern, href_lower) and not links["contact"]:
                    links["contact"] = full_url

            for pattern in CAREERS_PATTERNS:
                if re.search(pattern, href_lower) and not links["careers"]:
                    links["careers"] = full_url

        return links

    def _compute_flags_sync(self, snapshot_data: dict) -> list:
        """Compute risk flags from snapshot data."""
        flags = list(snapshot_data.get("flags", []))

        main_page = snapshot_data.get("main_page")
        if not main_page:
            return flags

        text_content = main_page.get("text_content", "").lower()

        # Check for thin content
        if len(text_content) < 200:
            if CompanyRiskFlag.THIN_CONTENT.value not in flags:
                flags.append(CompanyRiskFlag.THIN_CONTENT.value)

        # Check for parked domain
        for indicator in PARKED_INDICATORS:
            if indicator in text_content:
                if CompanyRiskFlag.PARKED_DOMAIN.value not in flags:
                    flags.append(CompanyRiskFlag.PARKED_DOMAIN.value)
                break

        # Check for suspicious keywords
        suspicious_count = 0
        for keyword in SUSPICIOUS_KEYWORDS:
            if keyword in text_content:
                suspicious_count += 1

        if suspicious_count >= 2:
            if CompanyRiskFlag.SUSPICIOUS_KEYWORDS.value not in flags:
                flags.append(CompanyRiskFlag.SUSPICIOUS_KEYWORDS.value)

        return flags
