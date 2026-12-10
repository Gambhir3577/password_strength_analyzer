"""Cryptographic hashing, session tokens, CSRF protection, and rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta, timezone

from backend.config import settings


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return current UTC timestamp as ISO-8601 string."""
    return utc_now().isoformat()


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    iterations = settings.pbkdf2_iterations
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return f"pbkdf2_sha256${iterations}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algorithm, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(derived, expected)


def hash_token(token: str) -> str:
    """Hash an opaque session token before storing it in SQLite."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_session_token() -> str:
    """Generate a cryptographically secure URL-safe session token."""
    return secrets.token_urlsafe(32)


def sign_stateless_session(user_id: int, username: str, email: str, ttl_seconds: int) -> str:
    """Create an HMAC-SHA256 signed session token for stateless serverless environments (e.g. Vercel)."""
    exp = int(time.time()) + ttl_seconds
    payload_obj = {"uid": user_id, "u": username, "e": email, "exp": exp}
    payload_b64 = base64.urlsafe_b64encode(
        json.dumps(payload_obj, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    sig = hmac.new(
        settings.secret_key.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"sv1.{payload_b64}.{sig}"


def verify_stateless_session(token: str) -> dict[str, object] | None:
    """Verify an HMAC-signed stateless session token and return user claims if valid."""
    if not token.startswith("sv1."):
        return None
    parts = token.split(".", 2)
    if len(parts) != 3:
        return None
    _, payload_b64, provided_sig = parts
    expected_sig = hmac.new(
        settings.secret_key.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None
    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(claims.get("exp", 0)) < int(time.time()):
            return None
        return {
            "id": int(claims["uid"]),
            "username": str(claims["u"]),
            "email": str(claims["e"]),
            "created_at": "",
            "last_login_at": "",
        }
    except (ValueError, KeyError, TypeError):
        return None


def fingerprint_password(user_id: int, password: str) -> str:
    """Compute a keyed HMAC-SHA256 fingerprint for reuse detection without storing plaintext."""
    key = settings.secret_key.encode("utf-8")
    message = f"{user_id}:{password}".encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def mask_password_preview(password: str) -> str:
    """Return a non-recoverable masked preview for UI history display."""
    length = len(password)
    if length == 0:
        return ""
    if length <= 4:
        return "•" * length
    if length <= 7:
        return f"{password[0]}{'•' * (length - 2)}{password[-1]}"
    visible_tail = password[-1]
    visible_head = password[0]
    dots = "•" * min(length - 2, 10)
    return f"{visible_head}{dots}{visible_tail}"


def generate_csrf_token() -> str:
    """Create a stateless HMAC-signed CSRF token with an embedded timestamp."""
    timestamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    payload = f"{timestamp}.{nonce}"
    sig = hmac.new(
        settings.secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{sig}"


def verify_csrf_token(token: str | None) -> bool:
    """Verify a stateless HMAC-signed CSRF token and check its TTL."""
    if not token or not isinstance(token, str):
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    timestamp_str, nonce, provided_sig = parts
    if not timestamp_str.isdigit() or not nonce:
        return False

    payload = f"{timestamp_str}.{nonce}"
    expected_sig = hmac.new(
        settings.secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return False

    age = int(time.time()) - int(timestamp_str)
    return 0 <= age <= settings.csrf_ttl_seconds


def is_login_rate_limited(conn, identifier: str, ip_address: str) -> tuple[bool, int]:
    """Check whether login attempts for identifier or IP exceed the lockout threshold.

    Returns (is_limited, retry_after_seconds).
    """
    cutoff = (utc_now() - timedelta(seconds=settings.lockout_window_seconds)).isoformat()
    norm_id = identifier.strip().lower()
    rows = conn.execute(
        """
        SELECT attempted_at FROM login_attempts
        WHERE success = 0
          AND attempted_at >= ?
          AND (identifier = ? OR ip_address = ?)
        ORDER BY attempted_at DESC
        """,
        (cutoff, norm_id, ip_address),
    ).fetchall()

    if len(rows) < settings.max_login_attempts:
        return False, 0

    oldest_in_window = datetime.fromisoformat(rows[settings.max_login_attempts - 1]["attempted_at"])
    unlock_at = oldest_in_window + timedelta(seconds=settings.lockout_window_seconds)
    remaining = max(1, int((unlock_at - utc_now()).total_seconds()))
    return True, remaining


def record_login_attempt(conn, identifier: str, ip_address: str, success: bool) -> None:
    """Persist a login attempt for rate-limiting and audit visibility."""
    norm_id = identifier.strip().lower()
    if success:
        conn.execute(
            "DELETE FROM login_attempts WHERE identifier = ? AND success = 0",
            (norm_id,),
        )
    conn.execute(
        """
        INSERT INTO login_attempts(identifier, ip_address, success, attempted_at)
        VALUES (?, ?, ?, ?)
        """,
        (norm_id, ip_address, 1 if success else 0, utc_now_iso()),
    )
    conn.commit()
