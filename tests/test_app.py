"""Integration tests for CipherVault auth, policy API, breach prefix proxy, and zero-storage guarantee."""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import settings  # noqa: E402
from backend.database import init_db  # noqa: E402
from backend.security import (  # noqa: E402
    generate_csrf_token,
    hash_password,
    verify_csrf_token,
    verify_password,
)


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "CSRF token not found in HTML response"
    return match.group(1)


@pytest.fixture()
def client(tmp_path: Path):
    """Provide an isolated TestClient backed by a fresh temporary SQLite database."""
    settings.database_path = tmp_path / "test_vault.db"
    settings.secret_key = "test-secret-key-for-ciphervault-integration-tests"
    init_db()

    from app import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


def test_password_hashing_and_csrf():
    pw = "CorrectHorse!2026"
    hashed = hash_password(pw)
    assert hashed.startswith("pbkdf2_sha256$310000$")
    assert pw not in hashed
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong-password", hashed) is False

    token = generate_csrf_token()
    assert verify_csrf_token(token) is True
    assert verify_csrf_token(token + "tamper") is False


def test_unauthenticated_redirects_and_auth_pages(client: TestClient):
    res = client.get("/", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/login"

    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert "Unlock Vault" in login_page.text
    assert "theme-toggle-btn" in login_page.text

    reg_page = client.get("/register")
    assert reg_page.status_code == 200
    assert "Create Vault Account" in reg_page.text

    assert client.get("/api/policy").status_code == 401


def test_demo_login_stateless_analyze_and_no_password_storage(client: TestClient):
    csrf = _extract_csrf(client.get("/login").text)
    login_resp = client.post(
        "/api/auth/login",
        json={
            "identifier": "demo",
            "password": "CipherDemo!2026",
            "remember": False,
            "csrf_token": csrf,
        },
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["ok"] is True

    dash = client.get("/")
    assert dash.status_code == 200
    assert "Zero-Knowledge Privacy Guarantee" in dash.text
    dash_csrf = re.search(r'data-csrf="([^"]+)"', dash.text).group(1)

    sample = "S3cur!tyTest#2026"
    res = client.post(
        "/api/analyze",
        headers={"X-CSRF-Token": dash_csrf},
        json={"password": sample},
    )
    assert res.status_code == 200
    data = res.json()["analysis"]
    assert data["score_5"] >= 4
    assert "gpu_cluster" in data["crack_times"]

    # Confirm no password_history table exists in SQLite
    conn = sqlite3.connect(str(settings.database_path))
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    conn.close()
    assert "password_history" not in tables
    assert {"users", "sessions", "user_policies", "login_attempts"} <= tables


def test_policy_api_and_breach_prefix_proxy(client: TestClient):
    csrf = _extract_csrf(client.get("/login").text)
    client.post(
        "/api/auth/login",
        json={"identifier": "demo", "password": "CipherDemo!2026", "csrf_token": csrf},
    )
    dash_csrf = re.search(r'data-csrf="([^"]+)"', client.get("/").text).group(1)

    put_resp = client.put(
        "/api/policy",
        headers={"X-CSRF-Token": dash_csrf},
        json={
            "min_length": 16,
            "require_upper": True,
            "require_lower": True,
            "require_digit": True,
            "require_special": False,
            "disallow_common": True,
            "disallow_patterns": True,
        },
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["policy"]["min_length"] == 16

    get_resp = client.get("/api/policy")
    assert get_resp.status_code == 200
    assert get_resp.json()["policy"]["min_length"] == 16
    assert get_resp.json()["policy"]["require_special"] is False

    # Breach prefix proxy rejects invalid prefix lengths
    assert client.get("/api/breach-prefix/123").status_code == 400
    with patch("backend.routes.analyzer.fetch_hibp_range", return_value="1E4C9B93F3F0682250B6CF8331B7EE68FD8:42\n"):
        breach_resp = client.get("/api/breach-prefix/5baa6")
    assert breach_resp.status_code == 200
    body = breach_resp.json()
    assert body["prefix"] == "5BAA6"
    assert body["suffixes"]["1E4C9B93F3F0682250B6CF8331B7EE68FD8"] == 42


def test_register_logout_rate_limit_and_static_assets(client: TestClient):
    assert client.get("/health").json()["status"] == "ok"
    for asset in (
        "/static/css/theme.css",
        "/static/css/auth.css",
        "/static/css/app.css",
        "/static/js/theme.js",
        "/static/js/auth.js",
        "/static/js/analyzer_engine.js",
        "/static/js/app.js",
    ):
        assert client.get(asset).status_code == 200

    reg_csrf = _extract_csrf(client.get("/register").text)
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "username": "alice_sec",
            "email": "alice@example.com",
            "password": "StrongPass!2026",
            "confirm_password": "StrongPass!2026",
            "csrf_token": reg_csrf,
        },
    )
    assert reg_resp.status_code == 201
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    login_csrf = _extract_csrf(client.get("/login").text)
    for _ in range(5):
        assert (
            client.post(
                "/api/auth/login",
                json={"identifier": "alice_sec", "password": "WrongPassword!", "csrf_token": login_csrf},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/auth/login",
            json={"identifier": "alice_sec", "password": "StrongPass!2026", "csrf_token": login_csrf},
        ).status_code
        == 429
    )


def test_double_submit_csrf_and_vercel_stateless_session(client: TestClient, monkeypatch):
    # Simulate cold lambda secret rotation between GET /login and POST /api/auth/login
    login_page = client.get("/login")
    csrf = _extract_csrf(login_page.text)
    settings.secret_key = "rotated-secret-key-on-another-lambda-instance"

    login_resp = client.post(
        "/api/auth/login",
        json={"identifier": "demo", "password": "CipherDemo!2026", "csrf_token": csrf},
    )
    assert login_resp.status_code == 200
    assert client.post("/api/auth/logout").status_code == 200

    # Verify VERCEL deterministic deployment key + stateless signed session
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_DEPLOYMENT_ID", "dpl_test_12345")
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "abc123")
    from backend.config import _load_or_create_secret

    monkeypatch.delenv("APP_SECRET_KEY", raising=False)
    k1 = _load_or_create_secret()
    k2 = _load_or_create_secret()
    assert k1 == k2 and len(k1) == 64

    settings.secret_key = k1
    csrf2 = _extract_csrf(client.get("/login").text)
    vercel_login = client.post(
        "/api/auth/login",
        json={"identifier": "demo", "password": "CipherDemo!2026", "csrf_token": csrf2},
    )
    assert vercel_login.status_code == 200
    assert client.get("/").status_code == 200
