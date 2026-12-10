"""Unit tests for the core password strength scoring, pattern, and policy engine."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.analyzer import (  # noqa: E402
    AMBIGUOUS_CHARS,
    analyze_password,
    detect_leetspeak_common,
    estimate_crack_times,
    evaluate_policy,
    generate_password,
    has_date_or_year,
    has_keyboard_walk,
    has_repeated_pattern,
    has_sequential_chars,
)


def test_entropy_and_three_tier_crack_times():
    weak = analyze_password("abc")
    strong = analyze_password("V9!kP#7mQ$2xL@8wR4")

    assert weak["entropy_bits"] < 20
    assert strong["entropy_bits"] > 70
    assert strong["pool_entropy_bits"] >= strong["entropy_bits"]

    times = strong["crack_times"]
    assert set(times.keys()) == {"online_throttled", "offline_fast_hash", "gpu_cluster"}
    assert estimate_crack_times(0)["gpu_cluster"] == "Instant"
    assert estimate_crack_times(80)["online_throttled"] == "Centuries+"


def test_leetspeak_detection():
    assert detect_leetspeak_common("P@ssw0rd!") == "password"
    assert detect_leetspeak_common("l3tm31n") == "letmein"
    assert detect_leetspeak_common("4dm1n123") in ("admin", "admin123")
    assert detect_leetspeak_common("K9#mV!2qR8$z") is None

    res = analyze_password("P@ssw0rd!")
    assert res["flags"]["has_leetspeak"] is True
    assert res["score_100"] <= 25
    assert any("leetspeak" in w.lower() for w in res["warnings"])


def test_pattern_detectors_sequences_walks_repeats_dates():
    assert has_sequential_chars("ab1234xy") is True
    assert has_sequential_chars("zyxw99") is True
    assert has_sequential_chars("a1c3e5") is False

    assert has_keyboard_walk("myQwertypass") is True
    assert has_keyboard_walk("1qaz2wsx!") is True
    assert has_keyboard_walk("R9$mP2#kL") is False

    assert has_repeated_pattern("aaabbb12") is True
    assert has_repeated_pattern("abcabc99") is True
    assert has_repeated_pattern("V9!kP#7mQ") is False

    assert has_date_or_year("Summer2026!") is True
    assert has_date_or_year("pass12/05/1998") is True
    assert has_date_or_year("V9!kP#7mQ") is False


def test_identity_overlap_and_common_password_penalties():
    common = analyze_password("qwerty")
    assert common["flags"]["is_common"] is True
    assert common["score_5"] == 0

    personal = analyze_password("Alex_Super!99", username="alex", email="alex@domain.com")
    assert personal["flags"]["contains_identity"] is True
    assert any("username or email" in w.lower() for w in personal["warnings"])


def test_custom_policy_evaluation():
    strict_policy = {
        "min_length": 16,
        "require_upper": True,
        "require_lower": True,
        "require_digit": True,
        "require_special": True,
        "disallow_common": True,
        "disallow_patterns": True,
    }
    short_pw = analyze_password("Abc!9xYz12", policy=strict_policy)
    assert short_pw["policy_result"]["compliant"] is False
    assert any("16 characters" in v for v in short_pw["policy_result"]["violations"])

    nist_policy = {
        "min_length": 12,
        "require_upper": False,
        "require_lower": False,
        "require_digit": False,
        "require_special": False,
        "disallow_common": True,
        "disallow_patterns": True,
    }
    passphrase = analyze_password("correct-horse-battery-staple", policy=nist_policy)
    assert passphrase["policy_result"]["compliant"] is True


def test_generator_options_and_ambiguous_exclusion():
    gen = generate_password(length=24, exclude_ambiguous=True, mode="random")
    assert len(gen["password"]) == 24
    assert not any(ch in AMBIGUOUS_CHARS for ch in gen["password"])

    phrase = generate_password(mode="passphrase", word_count=5, separator=".")
    assert phrase["mode"] == "passphrase"
    assert phrase["password"].count(".") == 5
