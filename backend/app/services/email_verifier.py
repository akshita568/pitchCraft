"""Multi-level email verification service with strict honesty guarantees."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import random
import socket
import struct
from typing import List, Optional

import httpx

from app.config import Settings, get_settings
from app.utils.validation import is_valid_email

VERIFICATION_SYNTAX_CHECKED = "syntax_checked"
VERIFICATION_MX_CHECKED = "mx_checked"
VERIFICATION_PROVIDER_VERIFIED = "provider_verified"
VERIFICATION_PUBLICLY_LISTED = "publicly_listed"
VERIFICATION_UNVERIFIED = "unverified"
VERIFICATION_INVALID = "invalid"

VALID_VERIFICATION_STATUSES = {
    VERIFICATION_SYNTAX_CHECKED,
    VERIFICATION_MX_CHECKED,
    VERIFICATION_PROVIDER_VERIFIED,
    VERIFICATION_PUBLICLY_LISTED,
    VERIFICATION_UNVERIFIED,
    VERIFICATION_INVALID,
}


@dataclass
class VerificationOutcome:
    """Structured result of running one or more verification checks on an email."""

    verification_status: str
    verification_method: str
    confidence_level: float
    details: str
    mx_hosts: List[str] = field(default_factory=list)
    provider_name: Optional[str] = None
    verified_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    provider_warning: Optional[str] = None


def validate_email_syntax(email: str | None) -> tuple[bool, str]:
    """Validate strict email syntax without overclaiming deliverability."""
    if not email or not isinstance(email, str):
        return False, "Email address is missing."

    cleaned = email.strip()
    if not is_valid_email(cleaned):
        return False, "Email address failed RFC-style syntax validation."

    local, domain = cleaned.rsplit("@", 1)
    if len(local) > 64 or len(domain) > 253 or ".." in cleaned:
        return False, "Email local part or domain length/format is invalid."

    labels = domain.split(".")
    if any(not lbl or lbl.startswith("-") or lbl.endswith("-") for lbl in labels):
        return False, "Email domain contains malformed DNS labels."

    return True, "Email matches valid syntax."


def _encode_dns_name(domain: str) -> bytes:
    encoded = bytearray()
    for label in domain.strip(".").split("."):
        raw = label.encode("ascii")
        encoded.append(len(raw))
        encoded.extend(raw)
    encoded.append(0)
    return bytes(encoded)


def _decode_dns_name(packet: bytes, offset: int) -> tuple[str, int]:
    labels: List[str] = []
    jumped = False
    original_next = offset
    seen_offsets: set[int] = set()

    while offset < len(packet):
        if offset in seen_offsets:
            break
        seen_offsets.add(offset)
        length = packet[offset]
        if length == 0:
            if not jumped:
                original_next = offset + 1
            break
        if (length & 0xC0) == 0xC0:
            if offset + 1 >= len(packet):
                break
            pointer = ((length & 0x3F) << 8) | packet[offset + 1]
            if not jumped:
                original_next = offset + 2
            jumped = True
            offset = pointer
            continue
        offset += 1
        labels.append(packet[offset : offset + length].decode("ascii", errors="replace"))
        offset += length

    return ".".join(labels), original_next


def _query_dns_mx_udp(domain: str, nameserver: str = "8.8.8.8", timeout: float = 2.5) -> tuple[Optional[bool], List[str], str]:
    """Perform a minimal RFC 1035 DNS MX query over UDP with zero external dependencies."""
    tx_id = random.randint(1, 65535)
    header = struct.pack("!HHHHHH", tx_id, 0x0100, 1, 0, 0, 0)
    question = header + _encode_dns_name(domain) + struct.pack("!HH", 15, 1)  # QTYPE=MX (15), IN (1)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(question, (nameserver, 53))
        data, _ = sock.recvfrom(4096)

    if len(data) < 12:
        return None, [], "Malformed DNS response header."

    resp_id, flags, qdcount, ancount, _nscount, _arcount = struct.unpack("!HHHHHH", data[:12])
    if resp_id != tx_id:
        return None, [], "Mismatched DNS transaction ID."

    rcode = flags & 0x0F
    if rcode == 3:
        return False, [], f"Domain '{domain}' does not exist (NXDOMAIN)."
    if rcode != 0:
        return None, [], f"DNS lookup returned error code {rcode}."

    offset = 12
    for _ in range(qdcount):
        _, offset = _decode_dns_name(data, offset)
        offset += 4

    mx_records: List[tuple[int, str]] = []
    for _ in range(ancount):
        _, offset = _decode_dns_name(data, offset)
        if offset + 10 > len(data):
            break
        rtype, _rclass, _ttl, rdlength = struct.unpack("!HHIH", data[offset : offset + 10])
        offset += 10
        if rtype == 15 and offset + 2 <= len(data):
            pref = struct.unpack("!H", data[offset : offset + 2])[0]
            exchange, _ = _decode_dns_name(data, offset + 2)
            if exchange:
                mx_records.append((pref, exchange.rstrip(".")))
        offset += rdlength

    mx_hosts = [host for _pref, host in sorted(mx_records, key=lambda item: item[0])]
    if mx_hosts:
        return True, mx_hosts, f"Resolved {len(mx_hosts)} MX record(s) for {domain}."
    return False, [], f"No MX records published for {domain}."


def resolve_mx_records(domain: str, timeout_seconds: float = 3.0) -> tuple[Optional[bool], List[str], str]:
    """Check MX records for a domain, optionally using dnspython or pure-Python UDP DNS.

    Returns (has_mx, mx_hosts, explanation) where has_mx is:
    - True: active MX records exist
    - False: authoritative result showing no MX records / nonexistent domain
    - None: DNS lookup timed out or network unavailable
    """
    cleaned_domain = domain.strip().lower()
    if not cleaned_domain:
        return False, [], "Domain name is empty."

    try:
        import dns.resolver  # type: ignore

        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout_seconds
        answers = resolver.resolve(cleaned_domain, "MX")
        hosts = [str(rdata.exchange).rstrip(".") for rdata in sorted(answers, key=lambda r: r.preference)]
        if hosts:
            return True, hosts, f"Resolved {len(hosts)} MX record(s) for {cleaned_domain}."
        return False, [], f"No MX records published for {cleaned_domain}."
    except ImportError:
        pass
    except Exception as exc:
        name = type(exc).__name__
        if name in {"NXDOMAIN", "NoAnswer"}:
            return False, [], f"No MX records published for {cleaned_domain} ({name})."
        return None, [], f"DNS MX check unavailable ({name}); skipping domain confirmation."

    for ns in ("8.8.8.8", "1.1.1.1"):
        try:
            return _query_dns_mx_udp(cleaned_domain, nameserver=ns, timeout=timeout_seconds)
        except OSError:
            continue

    return None, [], f"DNS MX lookup for {cleaned_domain} timed out or network is unreachable."


def verify_via_hunter(
    email: str,
    settings: Settings,
) -> tuple[Optional[VerificationOutcome], Optional[str]]:
    """Optionally verify an email using Hunter.io Email Verifier when HUNTER_API_KEY is set."""
    api_key = settings.hunter_api_key.strip()
    if not api_key:
        return None, None

    url = f"{settings.hunter_base_url.rstrip('/')}/email-verifier"
    try:
        with httpx.Client(timeout=settings.discovery_timeout_seconds) as client:
            resp = client.get(url, params={"email": email, "api_key": api_key})

        if resp.status_code in {401, 403}:
            return None, "Hunter.io verification rejected API credentials (HTTP 401/403)."
        if resp.status_code == 429:
            return None, "Hunter.io rate limit reached (HTTP 429). Try verification again later."
        if resp.status_code >= 400:
            return None, f"Hunter.io verification returned HTTP {resp.status_code}."

        payload = resp.json()
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            return None, "Hunter.io returned an unexpected response structure."

        hunter_status = str(data.get("status") or "").strip().lower()
        score_raw = data.get("score")
        score = float(score_raw) if isinstance(score_raw, (int, float)) else 70.0

        if hunter_status == "valid":
            return (
                VerificationOutcome(
                    verification_status=VERIFICATION_PROVIDER_VERIFIED,
                    verification_method="provider_verification",
                    confidence_level=max(0.0, min(100.0, score)),
                    details=f"Confirmed valid by Hunter.io verifier (score {round(score)}/100).",
                    provider_name="hunter_io",
                ),
                None,
            )
        if hunter_status in {"invalid", "disposable"}:
            return (
                VerificationOutcome(
                    verification_status=VERIFICATION_INVALID,
                    verification_method="provider_verification",
                    confidence_level=0.0,
                    details=f"Marked '{hunter_status}' by Hunter.io verifier.",
                    provider_name="hunter_io",
                ),
                None,
            )

        return (
            VerificationOutcome(
                verification_status=VERIFICATION_UNVERIFIED,
                verification_method="provider_verification",
                confidence_level=min(55.0, max(10.0, score)),
                details=(
                    f"Hunter.io returned inconclusive status '{hunter_status or 'unknown'}' "
                    "(not marked verified)."
                ),
                provider_name="hunter_io",
            ),
            None,
        )
    except httpx.TimeoutException:
        return None, "Hunter.io verification request timed out."
    except httpx.RequestError as exc:
        return None, f"Hunter.io network error during verification ({type(exc).__name__})."
    except (ValueError, KeyError, TypeError):
        return None, "Hunter.io returned malformed JSON during verification."


def verify_contact_email(
    email: str,
    *,
    source_type: str = "unknown",
    is_publicly_listed_official: bool = False,
    settings: Optional[Settings] = None,
    check_mx: bool = True,
    check_provider: bool = True,
    initial_confidence: float = 0.0,
) -> VerificationOutcome:
    """Run staged verification (syntax -> DNS MX -> optional provider) honestly.

    CRITICAL RULE:
    MX validation alone NEVER promotes an address to `provider_verified`.
    """
    cfg = settings or get_settings()
    cleaned = (email or "").strip().lower()

    syntax_ok, syntax_reason = validate_email_syntax(cleaned)
    if not syntax_ok:
        return VerificationOutcome(
            verification_status=VERIFICATION_INVALID,
            verification_method="syntax_check",
            confidence_level=0.0,
            details=syntax_reason,
            provider_name="local_validator",
        )

    domain = cleaned.rsplit("@", 1)[1]
    mx_hosts: List[str] = []
    status = VERIFICATION_PUBLICLY_LISTED if is_publicly_listed_official else VERIFICATION_SYNTAX_CHECKED
    method = "official_source_listing" if is_publicly_listed_official else "syntax_check"
    confidence = max(initial_confidence, 65.0 if is_publicly_listed_official else 30.0)
    notes: List[str] = [syntax_reason]
    provider_name = "official_source" if is_publicly_listed_official else "local_validator"
    warning: Optional[str] = None

    if check_mx:
        has_mx, resolved_hosts, mx_note = resolve_mx_records(
            domain, timeout_seconds=cfg.mx_lookup_timeout_seconds
        )
        notes.append(mx_note)
        mx_hosts = resolved_hosts
        if has_mx is False:
            return VerificationOutcome(
                verification_status=VERIFICATION_INVALID,
                verification_method="mx_lookup",
                confidence_level=0.0,
                details=" ".join(notes),
                mx_hosts=[],
                provider_name="local_dns",
            )
        if has_mx is True:
            # Preserve publicly_listed recognition OR record honest mx_checked without claiming mailbox existence
            if not is_publicly_listed_official:
                status = VERIFICATION_MX_CHECKED
                confidence = max(confidence, 55.0)
            else:
                confidence = max(confidence, 75.0)
            method = "mx_lookup"
            provider_name = "local_dns"
            notes.append(
                "Note: MX records confirm the domain can receive mail, not that this specific mailbox exists."
            )

    if check_provider and cfg.hunter_configured:
        provider_outcome, provider_warn = verify_via_hunter(cleaned, cfg)
        if provider_warn:
            warning = provider_warn
            notes.append(provider_warn)
        elif provider_outcome is not None:
            if provider_outcome.verification_status in {
                VERIFICATION_PROVIDER_VERIFIED,
                VERIFICATION_INVALID,
            }:
                provider_outcome.mx_hosts = mx_hosts
                if mx_hosts:
                    provider_outcome.details = f"{provider_outcome.details} (MX checked: {', '.join(mx_hosts[:2])})"
                return provider_outcome
            # Inconclusive provider result keeps publicly_listed or mx_checked if already established
            notes.append(provider_outcome.details)
            confidence = max(confidence, provider_outcome.confidence_level)
            provider_name = provider_outcome.provider_name or provider_name

    return VerificationOutcome(
        verification_status=status,
        verification_method=method,
        confidence_level=round(min(100.0, max(0.0, confidence)), 1),
        details=" ".join(notes),
        mx_hosts=mx_hosts,
        provider_name=provider_name,
        provider_warning=warning,
    )
