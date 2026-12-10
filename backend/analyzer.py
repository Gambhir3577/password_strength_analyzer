"""Core password strength analysis engine and CSPRNG generator.

Provides entropy calculation in bits, multi-tier crack-time estimation
(online throttled, offline fast-hash, and GPU cluster), pattern detection
(keyboard walks, repeats, sequences, dates/years, leetspeak), common password
dictionary checks, custom policy validation, and optional zxcvbn integration.
"""

from __future__ import annotations

import math
import re
import secrets
import string
from typing import Any

# Optional zxcvbn integration: used as an auxiliary signal if installed.
try:
    from zxcvbn import zxcvbn as _zxcvbn_eval  # type: ignore

    ZXCVBN_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    _zxcvbn_eval = None
    ZXCVBN_AVAILABLE = False

COMMON_PASSWORDS = frozenset(
    {
        "password", "password1", "password123", "password!", "123456",
        "1234567", "12345678", "123456789", "1234567890", "12345", "1234",
        "111111", "000000", "654321", "qwerty", "qwerty123", "qwertyuiop",
        "abc123", "admin", "admin123", "administrator", "root", "toor",
        "letmein", "welcome", "welcome1", "monkey", "dragon", "baseball",
        "football", "iloveyou", "trustno1", "sunshine", "princess", "charlie",
        "donald", "shadow", "master", "michael", "jennifer", "superman",
        "batman", "ashley", "bailey", "access", "flower", "starwars",
        "harley", "ginger", "buster", "soccer", "killer", "pepper", "cheese",
        "secret", "zaq12wsx", "1q2w3e4r", "1qaz2wsx", "asdfgh", "asdfghjkl",
        "zxcvbn", "zxcvbnm", "test123", "guest", "changeme", "pass123",
        "login", "ninja", "freedom", "mustang", "summer", "winter", "spring",
        "autumn", "coffee", "computer", "internet", "security", "hacker",
        "matrix", "hunter2", "qazwsx", "lovely", "nicole", "daniel",
    }
)

KEYBOARD_ROWS = (
    "qwertyuiop",
    "asdfghjkl",
    "zxcvbnm",
    "1234567890",
    "1qaz2wsx3edc4rfv5tgb6yhn7ujm8ik9ol0p",
    "qazwsxedcrfvtgbyhnujmikolp",
)

LEET_TRANS_TABLE = str.maketrans(
    {
        "@": "a",
        "4": "a",
        "8": "b",
        "3": "e",
        "1": "i",
        "!": "i",
        "|": "l",
        "0": "o",
        "$": "s",
        "5": "s",
        "7": "t",
        "+": "t",
        "2": "z",
    }
)

# Alternate leet mapping where '1' -> 'l' instead of 'i'
LEET_TRANS_ALT = str.maketrans(
    {
        "@": "a",
        "4": "a",
        "8": "b",
        "3": "e",
        "1": "l",
        "!": "i",
        "0": "o",
        "$": "s",
        "5": "s",
        "7": "t",
        "+": "t",
        "2": "z",
    }
)

PASSPHRASE_WORDS = (
    "anchor", "apricot", "aurora", "badger", "bamboo", "beacon", "binary",
    "breeze", "canyon", "carbon", "castle", "cedar", "cipher", "citadel",
    "cobalt", "comet", "compass", "copper", "coral", "cosmos", "crimson",
    "crystal", "cypress", "dagger", "delta", "desert", "diamond", "dolphin",
    "dynamo", "eclipse", "emerald", "enigma", "equinox", "falcon", "feather",
    "fjord", "flint", "forest", "fossil", "galaxy", "garnet", "gazelle",
    "glacier", "granite", "harbor", "harvest", "hazard", "helium", "horizon",
    "indigo", "island", "ivory", "jackal", "jasper", "jigsaw", "juniper",
    "kestrel", "kinetic", "kingdom", "lantern", "lattice", "laurel", "legend",
    "leopard", "liberty", "lotus", "lunar", "magnet", "marble", "meadow",
    "mercury", "meteor", "mirage", "monarch", "monolith", "mosaic", "nebula",
    "nectar", "nickel", "nimbus", "nomad", "nordic", "obsidian", "ocean",
    "octave", "odyssey", "onyx", "opal", "oracle", "orbit", "orchid",
    "osprey", "oxford", "oxygen", "panther", "paradox", "pebble", "pelican",
    "pendulum", "phantom", "phoenix", "photon", "pioneer", "planet", "plasma",
    "platinum", "polar", "portal", "prism", "pulsar", "pyramid", "python",
    "quantum", "quartz", "quiver", "radium", "raptor", "raven", "reactor",
    "redwood", "relic", "ripple", "rocket", "rubicon", "saffron", "sapphire",
    "saturn", "scarlet", "scepter", "sentinel", "sequoia", "shadow", "shield",
    "sierra", "signal", "silver", "solstice", "sonar", "spectrum", "sphinx",
    "spiral", "spruce", "starlight", "stealth", "sterling", "summit", "sundial",
    "tangent", "tempest", "terra", "thistle", "thunder", "timber", "titan",
    "topaz", "tornado", "torrent", "trident", "trilogy", "tundra", "turbine",
    "twilight", "typhoon", "umbra", "unicorn", "utopia", "valkyrie", "valley",
    "vanguard", "vector", "velvet", "venture", "verdict", "vertex", "vesper",
    "vortex", "voyager", "walnut", "warden", "whisper", "willow", "winter",
    "wizard", "zenith", "zephyr", "zodiac",
)

SPECIAL_CHARS = "!@#$%^&*()-_=+[]{};:,.<>?/|~"
AMBIGUOUS_CHARS = set("Il1O0oB8S5Z2")
_SYS_RNG = secrets.SystemRandom()

DEFAULT_POLICY: dict[str, Any] = {
    "min_length": 12,
    "require_upper": True,
    "require_lower": True,
    "require_digit": True,
    "require_special": True,
    "disallow_common": True,
    "disallow_patterns": True,
}


def has_sequential_chars(password: str, min_run: int = 4) -> bool:
    """Detect ascending or descending alphanumeric sequences of length >= min_run."""
    lower = password.lower()
    if len(lower) < min_run:
        return False
    asc = 1
    desc = 1
    for i in range(1, len(lower)):
        prev_c, curr_c = lower[i - 1], lower[i]
        if prev_c.isalnum() and curr_c.isalnum():
            diff = ord(curr_c) - ord(prev_c)
            if diff == 1:
                asc += 1
                desc = 1
            elif diff == -1:
                desc += 1
                asc = 1
            else:
                asc = 1
                desc = 1
        else:
            asc = 1
            desc = 1
        if asc >= min_run or desc >= min_run:
            return True
    return False


def has_keyboard_walk(password: str, min_run: int = 4) -> bool:
    """Detect adjacent keyboard row or diagonal walks (forward or reversed)."""
    lower = password.lower()
    for row in KEYBOARD_ROWS:
        for seq in (row, row[::-1]):
            if len(seq) < min_run:
                continue
            for i in range(len(seq) - min_run + 1):
                if seq[i : i + min_run] in lower:
                    return True
    return False


def has_repeated_pattern(password: str) -> bool:
    """Detect repeated single characters ('aaa') or repeated substrings ('abcabc')."""
    if re.search(r"(.)\1{2,}", password):
        return True
    if re.search(r"(.{2,6})\1+", password):
        return True
    return False


def has_date_or_year(password: str) -> bool:
    """Detect common years (1950–2039) or formatted dates (dd/mm/yyyy, mmddyyyy)."""
    if re.search(r"(?:19[5-9]\d|20[0-3]\d)", password):
        return True
    if re.search(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b", password):
        return True
    return False


def detect_leetspeak_common(password: str) -> str | None:
    """Return the matched common word if leetspeak normalization exposes a weak base."""
    lower = password.lower()
    trimmed = re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", lower)
    stripped = re.sub(r"[^a-z0-9@!$+|]", "", lower)
    alpha_stem = re.sub(r"[^a-z@!$+|0134578]+$", "", re.sub(r"\d+$", "", trimmed))

    raw_variants = {lower, trimmed, stripped, alpha_stem}
    expanded: set[str] = set()
    for variant in raw_variants:
        if not variant:
            continue
        for table in (LEET_TRANS_TABLE, LEET_TRANS_ALT):
            translated = variant.translate(table)
            expanded.add(translated)
            expanded.add(re.sub(r"[^a-z]+$", "", translated))
            expanded.add(re.sub(r"^[^a-z]+", "", translated))

    for word in expanded:
        if word in COMMON_PASSWORDS and word != lower:
            return word
    return None


def format_duration(seconds: float) -> str:
    """Format a duration in seconds into a human-readable crack-time label."""
    if seconds < 1:
        return "Instant"
    if seconds < 60:
        return f"{int(seconds)} seconds"
    minutes = seconds / 60
    if minutes < 60:
        return f"{int(minutes)} minutes"
    hours = minutes / 60
    if hours < 24:
        return f"{int(hours)} hours"
    days = hours / 24
    if days < 30:
        return f"{int(days)} days"
    months = days / 30.44
    if months < 12:
        return f"{int(months)} months"
    years = days / 365.25
    if years < 1000:
        return f"{int(years):,} years"
    if years < 1_000_000:
        return f"{years / 1000:,.1f}k years"
    if years < 1_000_000_000:
        return f"{years / 1_000_000:,.1f}M years"
    if years < 1_000_000_000_000:
        return f"{years / 1_000_000_000:,.1f}B years"
    return "Centuries+"


def estimate_crack_times(entropy_bits: float) -> dict[str, str]:
    """Estimate crack times across online, offline fast-hash, and GPU cluster attacks.

    Assumes average keyspace exhaustion of 2^(entropy - 1) guesses:
    - Online throttled: 100 guesses/second (rate-limited login)
    - Offline fast-hash: 10^10 guesses/second (MD5/SHA-1/NTLM single node)
    - GPU cluster: 10^11 guesses/second (multi-GPU cracking rig)
    """
    if entropy_bits <= 0:
        return {
            "online_throttled": "Instant",
            "offline_fast_hash": "Instant",
            "gpu_cluster": "Instant",
        }
    avg_guesses = 2.0 ** max(0.0, entropy_bits - 1.0)
    return {
        "online_throttled": format_duration(avg_guesses / 100.0),
        "offline_fast_hash": format_duration(avg_guesses / 1e10),
        "gpu_cluster": format_duration(avg_guesses / 1e11),
    }


def evaluate_policy(
    password: str,
    flags: dict[str, bool],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate password compliance against a configurable policy."""
    cfg = {**DEFAULT_POLICY, **(policy or {})}
    min_len = max(4, min(64, int(cfg.get("min_length", 12))))

    checks: list[dict[str, Any]] = [
        {
            "rule": "min_length",
            "label": f"Minimum length ({min_len} characters)",
            "passed": len(password) >= min_len,
        }
    ]
    if cfg.get("require_upper", True):
        checks.append({"rule": "require_upper", "label": "Uppercase letter required", "passed": flags["has_upper"]})
    if cfg.get("require_lower", True):
        checks.append({"rule": "require_lower", "label": "Lowercase letter required", "passed": flags["has_lower"]})
    if cfg.get("require_digit", True):
        checks.append({"rule": "require_digit", "label": "Number required", "passed": flags["has_digit"]})
    if cfg.get("require_special", True):
        checks.append({"rule": "require_special", "label": "Special symbol required", "passed": flags["has_special"]})
    if cfg.get("disallow_common", True):
        checks.append(
            {
                "rule": "disallow_common",
                "label": "No common or leetspeak-common passwords",
                "passed": not (flags["is_common"] or flags["has_leetspeak"]),
            }
        )
    if cfg.get("disallow_patterns", True):
        checks.append(
            {
                "rule": "disallow_patterns",
                "label": "No keyboard walks, sequences, or repeats",
                "passed": not (flags["has_sequence"] or flags["has_keyboard_walk"] or flags["has_repeats"]),
            }
        )

    violations = [c["label"] for c in checks if not c["passed"]]
    return {
        "compliant": len(violations) == 0,
        "checks": checks,
        "violations": violations,
        "policy": cfg,
    }


def analyze_password(
    password: str,
    username: str = "",
    email: str = "",
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform comprehensive, non-logging password strength analysis."""
    length = len(password)
    has_upper = bool(re.search(r"[A-Z]", password))
    has_lower = bool(re.search(r"[a-z]", password))
    has_digit = bool(re.search(r"\d", password))
    has_special = bool(re.search(r"[^A-Za-z0-9]", password))

    charset_size = (
        (26 if has_lower else 0)
        + (26 if has_upper else 0)
        + (10 if has_digit else 0)
        + (32 if has_special else 0)
    )

    unique_chars = len(set(password))
    diversity_ratio = (unique_chars / length) if length > 0 else 0.0
    pool_entropy = length * math.log2(charset_size) if charset_size > 0 and length > 0 else 0.0
    effective_entropy = pool_entropy * (0.55 + 0.45 * diversity_ratio) if length > 0 else 0.0

    lower_pw = password.lower()
    is_common = lower_pw in COMMON_PASSWORDS
    leet_base = detect_leetspeak_common(password)
    has_leet = leet_base is not None
    has_seq = has_sequential_chars(password)
    has_walk = has_keyboard_walk(password)
    has_repeat = has_repeated_pattern(password)
    has_date = has_date_or_year(password)

    contains_identity = False
    identity_tokens = []
    if username and len(username.strip()) >= 3:
        identity_tokens.append(username.strip().lower())
    if email and "@" in email:
        local = email.split("@", 1)[0].strip().lower()
        if len(local) >= 3:
            identity_tokens.append(local)
    for tok in identity_tokens:
        if tok in lower_pw:
            contains_identity = True
            break

    # Base points from length, character classes, and character diversity
    score_100 = 0
    if length >= 16:
        score_100 += 35
    elif length >= 12:
        score_100 += 28
    elif length >= 8:
        score_100 += 16
    elif length >= 5:
        score_100 += 6

    if has_upper:
        score_100 += 13
    if has_lower:
        score_100 += 12
    if has_digit:
        score_100 += 13
    if has_special:
        score_100 += 15

    if unique_chars >= 10:
        score_100 += 12
    elif unique_chars >= 6:
        score_100 += 6

    warnings: list[str] = []
    feedback: list[str] = []

    if is_common:
        score_100 = min(score_100, 8)
        effective_entropy = min(effective_entropy, 6.0)
        warnings.append("Exact match for a top commonly breached password.")
        feedback.append("Replace this immediately — attackers try this in the first second.")

    if has_leet:
        score_100 = max(0, min(score_100, 28) - 10)
        effective_entropy = min(effective_entropy, 22.0)
        warnings.append(f"Predictable leetspeak substitution of common word '{leet_base}'.")
        feedback.append("Cracking rules automatically test '@' for 'a', '0' for 'o', and '3' for 'e'.")

    if contains_identity:
        score_100 = max(0, score_100 - 25)
        warnings.append("Contains part of your username or email address.")
        feedback.append("Remove personal identifiers such as your username or email.")

    if has_seq:
        score_100 = max(0, score_100 - 15)
        effective_entropy *= 0.78
        warnings.append("Contains sequential characters (e.g., 1234 or abcd).")
        feedback.append("Break up predictable alphabetical or numerical sequences.")

    if has_walk:
        score_100 = max(0, score_100 - 15)
        effective_entropy *= 0.78
        warnings.append("Contains a keyboard walk pattern (e.g., qwerty or asdf).")
        feedback.append("Avoid adjacent keyboard row or diagonal patterns.")

    if has_repeat:
        score_100 = max(0, score_100 - 12)
        effective_entropy *= 0.75
        warnings.append("Contains repeated characters or chunks (e.g., aaa or abcabc).")
        feedback.append("Avoid repeating characters or short substrings.")

    if has_date:
        score_100 = max(0, score_100 - 10)
        warnings.append("Includes a date or year pattern (e.g., 1998 or 2026).")
        feedback.append("Avoid birth years or calendar dates, which are easy to guess.")

    # Optional zxcvbn integration if package is installed
    zxcvbn_result = None
    if ZXCVBN_AVAILABLE and _zxcvbn_eval is not None and password:
        zx = _zxcvbn_eval(password, user_inputs=identity_tokens)
        zxcvbn_result = {
            "score": zx["score"],
            "guesses_log10": round(zx["guesses_log10"], 2),
        }
        if zx["score"] <= 1:
            score_100 = min(score_100, 32)

    if length < 8:
        feedback.append("Use at least 12 characters (8 minimum).")
    elif length < 12:
        feedback.append("Extend to 12–16+ characters to resist offline GPU cracking.")

    if not has_upper:
        feedback.append("Add uppercase letters (A–Z).")
    if not has_lower:
        feedback.append("Add lowercase letters (a–z).")
    if not has_digit:
        feedback.append("Add numbers (0–9).")
    if not has_special:
        feedback.append("Add special symbols (e.g., !@#$%^&*).")

    score_100 = max(0, min(100, int(score_100)))

    if is_common or score_100 < 22:
        score_5 = 1 if length > 0 and not is_common else 0
        label = "Very Weak"
    elif score_100 < 45:
        score_5 = 2
        label = "Weak"
    elif score_100 < 68:
        score_5 = 3
        label = "Fair"
    elif score_100 < 86:
        score_5 = 4
        label = "Strong"
    else:
        score_5 = 5
        label = "Very Strong"

    if not feedback and not warnings:
        feedback.append("High entropy and character diversity — strong resistance against GPU and dictionary attacks.")

    flags = {
        "has_upper": has_upper,
        "has_lower": has_lower,
        "has_digit": has_digit,
        "has_special": has_special,
        "is_common": is_common,
        "has_leetspeak": has_leet,
        "has_sequence": has_seq,
        "has_keyboard_walk": has_walk,
        "has_repeats": has_repeat,
        "has_date": has_date,
        "contains_identity": contains_identity,
    }

    criteria = [
        {"id": "length_8", "label": "At least 8 characters", "passed": length >= 8},
        {"id": "length_12", "label": "12+ characters recommended", "passed": length >= 12},
        {"id": "uppercase", "label": "Uppercase letters (A–Z)", "passed": has_upper},
        {"id": "lowercase", "label": "Lowercase letters (a–z)", "passed": has_lower},
        {"id": "digits", "label": "Numbers (0–9)", "passed": has_digit},
        {"id": "special", "label": "Special symbols (!@#$...)", "passed": has_special},
        {"id": "no_common", "label": "Not a common or leetspeak password", "passed": not (is_common or has_leet)},
        {
            "id": "no_patterns",
            "label": "No walks, sequences, repeats, or dates",
            "passed": not (has_seq or has_walk or has_repeat or has_date),
        },
    ]

    crack_times = estimate_crack_times(effective_entropy)
    policy_eval = evaluate_policy(password, flags, policy)

    return {
        "length": length,
        "unique_chars": unique_chars,
        "charset_size": charset_size,
        "pool_entropy_bits": round(pool_entropy, 1),
        "entropy_bits": round(effective_entropy, 1),
        "crack_time": crack_times["offline_fast_hash"],
        "crack_times": crack_times,
        "score_5": score_5,
        "score_100": score_100,
        "label": label,
        "leet_base": leet_base,
        "criteria": criteria,
        "warnings": warnings,
        "feedback": feedback,
        "flags": flags,
        "policy_result": policy_eval,
        "zxcvbn": zxcvbn_result,
    }


def generate_password(
    length: int = 16,
    use_upper: bool = True,
    use_lower: bool = True,
    use_digits: bool = True,
    use_special: bool = True,
    exclude_ambiguous: bool = False,
    mode: str = "random",
    word_count: int = 4,
    separator: str = "-",
) -> dict[str, Any]:
    """Generate a cryptographically secure random password or Diceware-style passphrase."""
    if mode == "passphrase":
        count = max(3, min(8, int(word_count)))
        sep = separator if separator in ("-", ".", "_", " ") else "-"
        words = [secrets.choice(PASSPHRASE_WORDS).capitalize() for _ in range(count)]
        digit_suffix = str(secrets.randbelow(90) + 10)
        generated = sep.join(words) + sep + digit_suffix
        analysis = analyze_password(generated)
        return {"password": generated, "mode": "passphrase", "analysis": analysis}

    length = max(8, min(64, int(length)))
    pools: list[str] = []

    def _filter(chars: str) -> str:
        if not exclude_ambiguous:
            return chars
        filtered = "".join(c for c in chars if c not in AMBIGUOUS_CHARS)
        return filtered or chars

    if use_upper:
        pools.append(_filter(string.ascii_uppercase))
    if use_lower:
        pools.append(_filter(string.ascii_lowercase))
    if use_digits:
        pools.append(_filter(string.digits))
    if use_special:
        pools.append(_filter(SPECIAL_CHARS))

    if not pools:
        pools = [_filter(string.ascii_lowercase), _filter(string.digits)]

    combined_pool = "".join(pools)
    chars = [secrets.choice(pool) for pool in pools]
    while len(chars) < length:
        chars.append(secrets.choice(combined_pool))
    chars = chars[:length]
    _SYS_RNG.shuffle(chars)
    generated = "".join(chars)
    analysis = analyze_password(generated)
    return {"password": generated, "mode": "random", "analysis": analysis}
