"""Symmetric encryption-at-rest for OAuth tokens and HMAC-signed OAuth state helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import time
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.config import Settings, get_settings


def _resolve_master_secret(settings: Optional[Settings] = None) -> bytes:
    """Resolve 32-byte encryption secret from environment settings (or local dev fallback file)."""
    cfg = settings or get_settings()
    raw = (cfg.oauth_token_encryption_key or "").strip()
    if raw:
        return hashlib.sha256(raw.encode("utf-8")).digest()

    if cfg.app_env.strip().lower() == "production":
        raise RuntimeError(
            "OAUTH_TOKEN_ENCRYPTION_KEY must be set in production so OAuth tokens do not rely on ephemeral disk keys."
        )

    key_path = Path(__file__).resolve().parent.parent.parent / "data" / ".pitchcraft_secret.key"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if key_path.exists():
        saved = key_path.read_text(encoding="utf-8").strip()
        if saved:
            return hashlib.sha256(saved.encode("utf-8")).digest()

    generated = secrets.token_urlsafe(48)
    key_path.write_text(generated, encoding="utf-8")
    return hashlib.sha256(generated.encode("utf-8")).digest()


def _fernet_for_settings(settings: Optional[Settings] = None) -> Fernet:
    digest = _resolve_master_secret(settings)
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_secret(plaintext: Optional[str], settings: Optional[Settings] = None) -> Optional[str]:
    """Encrypt an OAuth access or refresh token for safe database storage at rest."""
    if not plaintext:
        return None
    f = _fernet_for_settings(settings)
    return f.encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: Optional[str], settings: Optional[Settings] = None) -> Optional[str]:
    """Decrypt a stored OAuth token, returning None if ciphertext is invalid or empty."""
    if not ciphertext:
        return None
    f = _fernet_for_settings(settings)
    try:
        return f.decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return None


def sign_oauth_state(
    provider: str,
    settings: Optional[Settings] = None,
    ttl_seconds: int = 600,
) -> str:
    """Create a short-lived HMAC-signed CSRF state token for OAuth 2.0 redirects."""
    payload = {
        "provider": provider,
        "nonce": secrets.token_urlsafe(16),
        "exp": int(time.time()) + ttl_seconds,
    }
    raw_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    sig = hmac.new(_resolve_master_secret(settings), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw_b64}.{sig}"


def verify_oauth_state(
    state: str,
    expected_provider: str,
    settings: Optional[Settings] = None,
) -> tuple[bool, str]:
    """Verify HMAC signature, provider match, and expiry of an OAuth callback state."""
    if not state or "." not in state:
        return False, "Missing or malformed OAuth state parameter."
    raw_b64, sig = state.rsplit(".", 1)
    expected_sig = hmac.new(
        _resolve_master_secret(settings), raw_b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return False, "Invalid OAuth state signature (CSRF verification failed)."
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw_b64.encode("ascii")).decode("utf-8"))
    except Exception:
        return False, "Unreadable OAuth state payload."
    if payload.get("provider") != expected_provider:
        return False, "OAuth state provider mismatch."
    if int(payload.get("exp", 0)) < int(time.time()):
        return False, "OAuth authorization session expired. Please reconnect again."
    return True, "ok"
