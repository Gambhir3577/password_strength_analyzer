"""Unit tests for HIBP k-anonymity breach checking (network calls mocked)."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.breach import check_password_breach, parse_range_response, sha1_prefix_suffix  # noqa: E402


def test_sha1_prefix_suffix_split():
    # SHA-1("password") == 5BAA61E4C9B93F3F0682250B6CF8331B7EE68FD8
    prefix, suffix = sha1_prefix_suffix("password")
    assert prefix == "5BAA6"
    assert suffix == "1E4C9B93F3F0682250B6CF8331B7EE68FD8"
    assert len(prefix) == 5
    assert len(suffix) == 35


def test_parse_range_response():
    sample = "00112233445566778899AABBCCDDEEFF00112:4\n1E4C9B93F3F0682250B6CF8331B7EE68FD8:3861493\nPAD:0\n"
    parsed = parse_range_response(sample)
    assert parsed["00112233445566778899AABBCCDDEEFF00112"] == 4
    assert parsed["1E4C9B93F3F0682250B6CF8331B7EE68FD8"] == 3861493
    assert "PAD" not in parsed


def test_check_password_breach_sends_only_5_char_prefix():
    mock_body = "1E4C9B93F3F0682250B6CF8331B7EE68FD8:12345\r\n"
    with patch("backend.breach.fetch_hibp_range", return_value=mock_body) as mock_fetch:
        result = check_password_breach("password")
        mock_fetch.assert_called_once_with("5BAA6", timeout=4.0)

    assert result["checked"] is True
    assert result["breached"] is True
    assert result["count"] == 12345
    assert result["prefix"] == "5BAA6"

    with patch("backend.breach.fetch_hibp_range", return_value="AAAAAAA:1\n"):
        safe = check_password_breach("V9!kP#7mQ$2xL@8wR4")
    assert safe["checked"] is True
    assert safe["breached"] is False
    assert safe["count"] == 0
