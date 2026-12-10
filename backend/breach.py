"""Have I Been Pwned (HIBP) k-anonymity breach check helper.

Privacy guarantee:
- Only the first 5 hexadecimal characters of the SHA-1 digest (the k-anonymity
  prefix) are ever sent to the HIBP Pwned Passwords range API.
- The plaintext password and the remaining 35 hash characters never leave
  the caller.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

HIBP_RANGE_URL = "https://api.pwnedpasswords.com/range/{prefix}"
PREFIX_RE = re.compile(r"^[0-9A-Fa-f]{5}$")


def sha1_prefix_suffix(password: str) -> tuple[str, str]:
    """Return uppercase (5-char prefix, 35-char suffix) SHA-1 digest parts."""
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
    return digest[:5], digest[5:]


def parse_range_response(body: str) -> dict[str, int]:
    """Parse HIBP 'SUFFIX:COUNT' lines into a dictionary keyed by uppercase suffix."""
    counts: dict[str, int] = {}
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line or ":" not in line:
            continue
        suffix, count_str = line.split(":", 1)
        try:
            count = int(count_str.strip())
        except ValueError:
            continue
        if count > 0:
            counts[suffix.strip().upper()] = count
    return counts


def fetch_hibp_range(prefix: str, timeout: float = 4.0) -> str:
    """Query the HIBP Pwned Passwords range API for a 5-char SHA-1 prefix."""
    if not PREFIX_RE.match(prefix):
        raise ValueError("Prefix must be exactly 5 hexadecimal characters.")

    url = HIBP_RANGE_URL.format(prefix=prefix.upper())
    req = Request(
        url,
        headers={
            "User-Agent": "CipherVault-PasswordStrengthAnalyzer/2.0",
            "Add-Padding": "true",
        },
        method="GET",
    )
    with urlopen(req, timeout=timeout) as resp:  # nosec - HTTPS fixed HIBP range endpoint
        return resp.read().decode("utf-8", errors="replace")


def check_password_breach(password: str, timeout: float = 4.0) -> dict[str, Any]:
    """Check whether a password appears in known breaches using k-anonymity."""
    prefix, suffix = sha1_prefix_suffix(password)
    try:
        raw = fetch_hibp_range(prefix, timeout=timeout)
        suffix_map = parse_range_response(raw)
        count = suffix_map.get(suffix, 0)
        return {
            "checked": True,
            "breached": count > 0,
            "count": count,
            "prefix": prefix,
            "error": None,
        }
    except (URLError, TimeoutError, OSError) as exc:
        return {
            "checked": False,
            "breached": False,
            "count": 0,
            "prefix": prefix,
            "error": f"Breach service unreachable ({exc})",
        }
