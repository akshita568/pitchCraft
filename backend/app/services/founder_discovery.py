"""Modular discovery of Indian startups and permitted public official founder contacts."""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
import re
import time
from typing import List, Optional, Sequence
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.models.founder import Founder
from app.models.startup import Startup
from app.utils.validation import check_robots_txt_allowed, is_valid_email

PROHIBITED_HOSTS = (
    "linkedin.com",
    "lnkd.in",
    "facebook.com",
    "instagram.com",
    "x.com",
    "twitter.com",
)

IGNORED_EMAIL_PREFIXES = (
    "noreply@",
    "no-reply@",
    "donotreply@",
    "mailer-daemon@",
    "postmaster@",
    "abuse@",
    "privacy@",
    "legal@",
    "wix@",
    "sentry@",
)

IGNORED_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "sentry.io",
    "wixpress.com",
    "w3.org",
    "schema.org",
}

EMAIL_FIND_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
OFFICIAL_PATHS = ("", "/contact", "/contact-us", "/about", "/about-us", "/team", "/founders")
USER_AGENT = "PitchCraftDiscoveryBot/1.0 (+https://pitchcraft.local/respects-robots)"


@dataclass
class DiscoveredContactCandidate:
    """Candidate professional email extracted from a verified permitted public source."""

    email: str
    source_url: str
    source_type: str
    confidence_level: float
    matched_founder_name: bool
    context_note: str
    verification_hint: str = "publicly_listed"


@dataclass
class PageDiscoveryOutcome:
    """Result of scanning official company pages cleanly while respecting robots.txt and rate limits."""

    candidates: List[DiscoveredContactCandidate] = field(default_factory=list)
    pages_checked: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    blocked_reason: Optional[str] = None


class _LinkAndTextExtractor(HTMLParser):
    """Lightweight stdlib HTML parser capturing visible text and mailto links."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.text_chunks: List[str] = []
        self.mailto_links: List[tuple[str, str]] = []
        self._current_mailto: Optional[str] = None
        self._current_anchor_text: List[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in {"script", "style", "noscript"}:
            self._skip_depth += 1
            return
        if lower == "a":
            href = dict(attrs).get("href") or ""
            if href.lower().startswith("mailto:"):
                raw_addr = href[7:].split("?", 1)[0].strip()
                self._current_mailto = raw_addr
                self._current_anchor_text = []

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in {"script", "style", "noscript"} and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if lower == "a" and self._current_mailto is not None:
            self.mailto_links.append(
                (self._current_mailto, " ".join(self._current_anchor_text).strip())
            )
            self._current_mailto = None
            self._current_anchor_text = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = " ".join(data.split())
        if cleaned:
            self.text_chunks.append(cleaned)
            if self._current_mailto is not None:
                self._current_anchor_text.append(cleaned)


def is_prohibited_scraping_host(url: str) -> bool:
    """Return True for LinkedIn or restricted social hosts we explicitly refuse to scrape."""
    host = (urlparse(url).hostname or "").lower()
    return any(host == blocked or host.endswith(f".{blocked}") for blocked in PROHIBITED_HOSTS)


def extract_domain_from_url(url: str | None) -> Optional[str]:
    """Extract clean root host without www. prefix from an HTTP/HTTPS URL."""
    if not url:
        return None
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host or None


def build_official_candidate_urls(
    website_url: str | None,
    extra_source_url: str | None = None,
) -> List[str]:
    """Build deduplicated permitted official startup URLs for public contact inspection."""
    urls: List[str] = []
    seen: set[str] = set()

    if website_url:
        parsed = urlparse(website_url.strip())
        if parsed.scheme in {"http", "https"} and parsed.netloc and not is_prohibited_scraping_host(website_url):
            base = f"{parsed.scheme}://{parsed.netloc}"
            for suffix in OFFICIAL_PATHS:
                candidate = urljoin(base, suffix) if suffix else website_url.strip().rstrip("/")
                if candidate not in seen:
                    seen.add(candidate)
                    urls.append(candidate)

    if extra_source_url:
        parsed = urlparse(extra_source_url.strip())
        if (
            parsed.scheme in {"http", "https"}
            and parsed.netloc
            and not is_prohibited_scraping_host(extra_source_url)
            and extra_source_url.strip() not in seen
        ):
            seen.add(extra_source_url.strip())
            urls.append(extra_source_url.strip())

    return urls


def search_indian_startups(
    db: Session,
    *,
    q: Optional[str] = None,
    industry: Optional[str] = None,
    location: Optional[str] = None,
    stage: Optional[str] = None,
) -> List[Startup]:
    """Modular query for Indian startups filtered by industry, location, stage, and keywords."""
    stmt = (
        select(Startup)
        .options(selectinload(Startup.founders))
        .order_by(Startup.is_demo.asc(), Startup.name.asc())
    )
    if industry and industry.strip():
        stmt = stmt.where(Startup.industry.ilike(f"%{industry.strip()}%"))
    if location and location.strip():
        stmt = stmt.where(Startup.headquarters.ilike(f"%{location.strip()}%"))
    if stage and stage.strip():
        stmt = stmt.where(Startup.stage.ilike(f"%{stage.strip()}%"))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        founder_subquery = select(Founder.startup_id).where(
            or_(Founder.full_name.ilike(pattern), Founder.role.ilike(pattern))
        )
        stmt = stmt.where(
            or_(
                Startup.name.ilike(pattern),
                Startup.industry.ilike(pattern),
                Startup.headquarters.ilike(pattern),
                Startup.description.ilike(pattern),
                Startup.stage.ilike(pattern),
                Startup.id.in_(founder_subquery),
            )
        )
    return list(db.scalars(stmt).all())


def _founder_name_tokens(founder_name: str) -> List[str]:
    return [tok.lower() for tok in re.split(r"\s+", founder_name.strip()) if len(tok) >= 2]


def _extract_public_emails_from_html(
    html_text: str,
    *,
    page_url: str,
    founder_name: str,
    company_domain: Optional[str],
) -> List[DiscoveredContactCandidate]:
    """Extract only emails actually present in public page HTML/mailto (never guessed)."""
    parser = _LinkAndTextExtractor()
    parser.feed(html_text)
    full_text = " ".join(parser.text_chunks)
    tokens = _founder_name_tokens(founder_name)
    first_token = tokens[0] if tokens else ""
    last_token = tokens[-1] if len(tokens) > 1 else ""

    found_by_email: dict[str, DiscoveredContactCandidate] = {}

    def _is_usable_email(addr: str) -> bool:
        low = addr.lower().strip()
        if not is_valid_email(low):
            return False
        if low.startswith(IGNORED_EMAIL_PREFIXES):
            return False
        domain = low.rsplit("@", 1)[1]
        if domain in IGNORED_DOMAINS:
            return False
        if any(domain.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".svg", ".webp", ".css", ".js")):
            return False
        return True

    def _matches_founder_context(addr: str, anchor_text: str = "") -> bool:
        low_addr = addr.lower()
        local_part = low_addr.split("@", 1)[0]
        if first_token and first_token in local_part:
            return True
        if last_token and last_token in local_part:
            return True
        anchor_low = anchor_text.lower()
        if first_token and first_token in anchor_low:
            return True
        # Inspect text window around occurrence
        idx = full_text.lower().find(low_addr)
        if idx != -1:
            window = full_text[max(0, idx - 160) : idx + len(low_addr) + 160].lower()
            if first_token and first_token in window and (not last_token or last_token in window):
                return True
        return False

    for raw_addr, anchor_text in parser.mailto_links:
        if not _is_usable_email(raw_addr):
            continue
        low_addr = raw_addr.lower().strip()
        founder_linked = _matches_founder_context(low_addr, anchor_text)
        on_company_domain = bool(company_domain and low_addr.endswith(f"@{company_domain}"))
        if not founder_linked and not on_company_domain:
            continue
        confidence = 85.0 if founder_linked else 65.0
        found_by_email[low_addr] = DiscoveredContactCandidate(
            email=low_addr,
            source_url=page_url,
            source_type="official_website",
            confidence_level=confidence,
            matched_founder_name=founder_linked,
            context_note=(
                f"Public mailto link associated with {founder_name} on official page."
                if founder_linked
                else f"Public mailto link listed on official company page ({company_domain})."
            ),
        )

    for match in EMAIL_FIND_RE.finditer(full_text):
        raw_addr = match.group(0)
        if not _is_usable_email(raw_addr):
            continue
        low_addr = raw_addr.lower().strip()
        if low_addr in found_by_email:
            continue
        founder_linked = _matches_founder_context(low_addr)
        if not founder_linked:
            # Only collect founder-specific mentions from plain text to avoid misattributing generic support@ addresses
            continue
        found_by_email[low_addr] = DiscoveredContactCandidate(
            email=low_addr,
            source_url=page_url,
            source_type="official_website",
            confidence_level=78.0,
            matched_founder_name=True,
            context_note=f"Email listed near {founder_name}'s name on permitted public page.",
        )

    return list(found_by_email.values())


def discover_public_website_contacts(
    *,
    founder_name: str,
    website_url: Optional[str],
    source_url: Optional[str] = None,
    settings: Optional[Settings] = None,
    candidate_urls: Optional[Sequence[str]] = None,
) -> PageDiscoveryOutcome:
    """Inspect official company pages politely to extract publicly listed founder contacts.

    - Explicitly blocks LinkedIn and restricted hosts.
    - Checks robots.txt before fetching.
    - Respects rate limits and request timeouts without raising.
    """
    cfg = settings or get_settings()
    outcome = PageDiscoveryOutcome()

    targets = (
        list(candidate_urls)
        if candidate_urls is not None
        else build_official_candidate_urls(website_url, source_url)
    )
    if not targets:
        outcome.warnings.append("No permitted official company website or public source URL is listed.")
        return outcome

    company_domain = extract_domain_from_url(website_url or source_url)
    robots_cache: dict[str, tuple[bool, str]] = {}
    seen_emails: set[str] = set()

    with httpx.Client(
        timeout=cfg.discovery_timeout_seconds,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        for index, url in enumerate(targets[:5]):
            if is_prohibited_scraping_host(url):
                outcome.warnings.append(f"Skipped restricted domain URL ({urlparse(url).hostname}).")
                continue

            host = urlparse(url).netloc
            if host not in robots_cache:
                robots_cache[host] = check_robots_txt_allowed(url, user_agent=USER_AGENT)
            allowed, robots_reason = robots_cache[host]
            if not allowed:
                outcome.warnings.append(robots_reason)
                continue

            if index > 0 and cfg.discovery_rate_limit_seconds > 0:
                time.sleep(min(cfg.discovery_rate_limit_seconds, 0.25))

            try:
                resp = client.get(url)
                outcome.pages_checked.append(url)
                if resp.status_code == 429:
                    outcome.warnings.append(f"Rate limited by {host} (HTTP 429); stopped further page checks.")
                    break
                if resp.status_code >= 400:
                    continue
                content_type = resp.headers.get("content-type", "").lower()
                if "html" not in content_type and "text" not in content_type:
                    continue

                extracted = _extract_public_emails_from_html(
                    resp.text,
                    page_url=str(resp.url),
                    founder_name=founder_name,
                    company_domain=company_domain,
                )
                for item in extracted:
                    if item.email not in seen_emails:
                        seen_emails.add(item.email)
                        outcome.candidates.append(item)
            except httpx.TimeoutException:
                outcome.warnings.append(f"Timed out connecting to {host}.")
            except httpx.RequestError as exc:
                outcome.warnings.append(f"Network error checking {url} ({type(exc).__name__}).")

    return outcome
