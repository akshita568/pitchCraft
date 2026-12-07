"""Input validation, safe JSON helpers, and robots.txt compliance utilities."""

import re
from typing import Any, List
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def is_valid_email(value: str) -> bool:
    """Return True if value matches basic RFC-like email syntax."""
    return bool(value and EMAIL_REGEX.match(value.strip()))


def validate_http_url(url: str | None) -> str | None:
    """Validate optional HTTP/HTTPS URL and return normalized string."""
    if url is None:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must begin with http:// or https:// and include a valid host.")
    return cleaned


def normalize_string_list(items: Any) -> List[str]:
    """Safely normalize string or list inputs into deduplicated trimmed strings."""
    if items is None:
        return []
    if isinstance(items, str):
        raw_list = [part.strip() for part in items.split(",")]
    elif isinstance(items, list):
        raw_list = [str(part).strip() for part in items]
    else:
        return []

    seen = set()
    normalized: List[str] = []
    for val in raw_list:
        if val and val.lower() not in seen:
            seen.add(val.lower())
            normalized.append(val)
    return normalized


def check_robots_txt_allowed(url: str, user_agent: str = "LaunchReachBot") -> tuple[bool, str]:
    """Check whether robots.txt permits fetching the given URL.

    Never bypasses robots rules; returns (False, reason) if disallowed.
    """
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False, "Invalid HTTP/HTTPS URL."

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        with httpx.Client(timeout=3.0, follow_redirects=True) as client:
            resp = client.get(robots_url, headers={"User-Agent": user_agent})
            if resp.status_code == 404:
                return True, "No robots.txt found (HTTP 404); public path permitted."
            if resp.status_code >= 400:
                return False, f"Unable to verify robots.txt (HTTP {resp.status_code}); skipping fetch."

            rp = RobotFileParser()
            rp.parse(resp.text.splitlines())
            allowed = rp.can_fetch(user_agent, url)
            if not allowed:
                return False, f"Disallowed by {robots_url} for {user_agent}."
            return True, f"Allowed by {robots_url}."
    except httpx.RequestError as exc:
        return False, f"Could not reach {robots_url} ({type(exc).__name__}); skipping fetch."
