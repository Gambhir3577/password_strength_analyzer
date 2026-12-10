"""Authentication dependencies, session helpers, and auth routes."""

from __future__ import annotations

import hmac
import os
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from backend.config import settings
from backend.database import db_session
from backend.security import (
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_token,
    is_login_rate_limited,
    record_login_attempt,
    sign_stateless_session,
    utc_now,
    utc_now_iso,
    verify_csrf_token,
    verify_password,
    verify_stateless_session,
)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter()

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginPayload(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=256)
    remember: bool = False
    csrf_token: str | None = None


class RegisterPayload(BaseModel):
    username: str = Field(..., min_length=3, max_length=30)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=8, max_length=256)
    confirm_password: str = Field(..., min_length=1, max_length=256)
    remember: bool = False
    csrf_token: str | None = None


CSRF_COOKIE_NAME = "ciphervault_csrf"


def validate_csrf(request: Request, submitted_token: str | None) -> bool:
    """Validate CSRF via signed HMAC token or matching SameSite double-submit cookie."""
    if verify_csrf_token(submitted_token):
        return True
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    if submitted_token and cookie_token and hmac.compare_digest(submitted_token, cookie_token):
        return True
    return False


def _set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=token,
        max_age=settings.csrf_ttl_seconds,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_current_user(request: Request) -> dict[str, Any] | None:
    """Resolve authenticated user from session cookie, or return None."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return None
    if os.environ.get("VERCEL") and raw_token.startswith("sv1."):
        return verify_stateless_session(raw_token)
    token_digest = hash_token(raw_token)
    now_iso = utc_now_iso()

    with db_session() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.created_at, u.last_login_at, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ?
            """,
            (token_digest, now_iso),
        ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "username": row["username"],
            "email": row["email"],
            "created_at": row["created_at"],
            "last_login_at": row["last_login_at"],
        }


def require_user(request: Request) -> dict[str, Any]:
    """Require an authenticated user or raise HTTP 401."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def _create_session(
    conn,
    user_id: int,
    remember: bool,
    user_agent: str | None = None,
    username: str = "",
    email: str = "",
) -> tuple[str, int]:
    """Create a persistent DB session (or signed stateless token on Vercel) and return (token, max_age)."""
    ttl = settings.remember_ttl_seconds if remember else settings.session_ttl_seconds
    now = utc_now()
    if os.environ.get("VERCEL"):
        signed_token = sign_stateless_session(user_id, username, email, ttl)
        return signed_token, ttl

    raw_token = generate_session_token()
    token_digest = hash_token(raw_token)
    expires_at = (now + timedelta(seconds=ttl)).isoformat()

    conn.execute(
        """
        INSERT INTO sessions(user_id, token_hash, expires_at, created_at, user_agent)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, token_digest, expires_at, now.isoformat(), (user_agent or "")[:200]),
    )
    conn.execute(
        "UPDATE users SET last_login_at = ? WHERE id = ?",
        (now.isoformat(), user_id),
    )
    conn.commit()
    return raw_token, ttl


def _set_session_cookie(response: Response, raw_token: str, max_age: int) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _perform_login(
    identifier: str,
    password: str,
    remember: bool,
    ip_address: str,
    user_agent: str,
) -> tuple[bool, int, str, dict[str, Any] | None, str | None, int]:
    """Validate credentials with rate limiting and return auth outcome tuple."""
    clean_id = identifier.strip()
    if not clean_id or not password:
        return False, 400, "Please enter your username/email and password.", None, None, 0

    with db_session() as conn:
        limited, retry_after = is_login_rate_limited(conn, clean_id, ip_address)
        if limited:
            return (
                False,
                429,
                f"Too many failed login attempts. Try again in {retry_after}s.",
                None,
                None,
                0,
            )

        user_row = conn.execute(
            """
            SELECT id, username, email, password_hash, created_at, last_login_at
            FROM users
            WHERE lower(username) = lower(?) OR lower(email) = lower(?)
            """,
            (clean_id, clean_id),
        ).fetchone()

        if not user_row or not verify_password(password, user_row["password_hash"]):
            record_login_attempt(conn, clean_id, ip_address, success=False)
            return False, 401, "Invalid username/email or password.", None, None, 0

        record_login_attempt(conn, clean_id, ip_address, success=True)
        raw_token, ttl = _create_session(
            conn,
            user_row["id"],
            remember,
            user_agent,
            username=user_row["username"],
            email=user_row["email"],
        )
        user_data = {
            "id": user_row["id"],
            "username": user_row["username"],
            "email": user_row["email"],
            "created_at": user_row["created_at"],
            "last_login_at": utc_now_iso(),
        }
        return True, 200, "Welcome back to CipherVault.", user_data, raw_token, ttl


def _perform_registration(
    username: str,
    email: str,
    password: str,
    confirm_password: str,
    remember: bool,
    user_agent: str,
) -> tuple[bool, int, str, dict[str, Any] | None, str | None, int]:
    """Validate registration payload, create user, and issue session."""
    clean_username = username.strip()
    clean_email = email.strip().lower()

    if not USERNAME_RE.match(clean_username):
        return (
            False,
            400,
            "Username must be 3–30 characters (letters, numbers, _, ., -).",
            None,
            None,
            0,
        )
    if not EMAIL_RE.match(clean_email):
        return False, 400, "Please enter a valid email address.", None, None, 0
    if len(password) < 8:
        return False, 400, "Password must be at least 8 characters long.", None, None, 0
    if password != confirm_password:
        return False, 400, "Passwords do not match.", None, None, 0

    with db_session() as conn:
        existing = conn.execute(
            """
            SELECT username, email FROM users
            WHERE lower(username) = lower(?) OR lower(email) = lower(?)
            """,
            (clean_username, clean_email),
        ).fetchone()
        if existing:
            if existing["username"].lower() == clean_username.lower():
                return False, 409, "That username is already taken.", None, None, 0
            return False, 409, "An account with that email already exists.", None, None, 0

        now_iso = utc_now_iso()
        cursor = conn.execute(
            """
            INSERT INTO users(username, email, password_hash, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (clean_username, clean_email, hash_password(password), now_iso, now_iso),
        )
        user_id = cursor.lastrowid
        raw_token, ttl = _create_session(
            conn,
            user_id,
            remember,
            user_agent,
            username=clean_username,
            email=clean_email,
        )
        user_data = {
            "id": user_id,
            "username": clean_username,
            "email": clean_email,
            "created_at": now_iso,
            "last_login_at": now_iso,
        }
        return True, 201, "Account created successfully.", user_data, raw_token, ttl


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    """Render the creative Login / Sign-up portal."""
    if get_current_user(request):
        return RedirectResponse(url="/", status_code=303)
    csrf_token = generate_csrf_token()
    response = templates.TemplateResponse(
        request,
        "auth.html",
        {
            "mode": "login",
            "csrf_token": csrf_token,
            "error": None,
            "identifier": "",
        },
    )
    _set_csrf_cookie(response, csrf_token)
    return response


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    """Render the Sign-up mode of the auth portal."""
    if get_current_user(request):
        return RedirectResponse(url="/", status_code=303)
    csrf_token = generate_csrf_token()
    response = templates.TemplateResponse(
        request,
        "auth.html",
        {
            "mode": "register",
            "csrf_token": csrf_token,
            "error": None,
            "identifier": "",
        },
    )
    _set_csrf_cookie(response, csrf_token)
    return response


@router.post("/login")
def login_form(
    request: Request,
    identifier: str = Form(""),
    password: str = Form(""),
    remember: str | None = Form(None),
    csrf_token: str = Form(""),
):
    """Handle standard HTML form login submission."""
    if not validate_csrf(request, csrf_token):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {
                "mode": "login",
                "csrf_token": generate_csrf_token(),
                "error": "Session form expired. Please try signing in again.",
                "identifier": identifier,
            },
            status_code=403,
        )

    ok, status_code, message, _, raw_token, ttl = _perform_login(
        identifier=identifier,
        password=password,
        remember=bool(remember),
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    if not ok or not raw_token:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {
                "mode": "login",
                "csrf_token": generate_csrf_token(),
                "error": message,
                "identifier": identifier,
            },
            status_code=status_code,
        )

    response = RedirectResponse(url="/", status_code=303)
    _set_session_cookie(response, raw_token, ttl)
    return response


@router.post("/register")
def register_form(
    request: Request,
    username: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
    confirm_password: str = Form(""),
    remember: str | None = Form(None),
    csrf_token: str = Form(""),
):
    """Handle standard HTML form registration submission."""
    if not validate_csrf(request, csrf_token):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {
                "mode": "register",
                "csrf_token": generate_csrf_token(),
                "error": "Session form expired. Please submit again.",
                "identifier": "",
            },
            status_code=403,
        )

    ok, status_code, message, _, raw_token, ttl = _perform_registration(
        username=username,
        email=email,
        password=password,
        confirm_password=confirm_password,
        remember=bool(remember),
        user_agent=request.headers.get("user-agent", ""),
    )
    if not ok or not raw_token:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {
                "mode": "register",
                "csrf_token": generate_csrf_token(),
                "error": message,
                "identifier": "",
            },
            status_code=status_code,
        )

    response = RedirectResponse(url="/", status_code=303)
    _set_session_cookie(response, raw_token, ttl)
    return response


@router.post("/api/auth/login")
def api_login(request: Request, payload: LoginPayload):
    """JSON login endpoint for interactive auth portal."""
    csrf_token = request.headers.get("x-csrf-token") or payload.csrf_token
    if not validate_csrf(request, csrf_token):
        return JSONResponse(
            status_code=403,
            content={"ok": False, "error": "Invalid or expired CSRF token. Refresh and retry."},
        )

    ok, status_code, message, user_data, raw_token, ttl = _perform_login(
        identifier=payload.identifier,
        password=payload.password,
        remember=payload.remember,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    if not ok or not raw_token:
        return JSONResponse(status_code=status_code, content={"ok": False, "error": message})

    response = JSONResponse(
        status_code=200,
        content={"ok": True, "message": message, "user": user_data, "redirect": "/"},
    )
    _set_session_cookie(response, raw_token, ttl)
    return response


@router.post("/api/auth/register")
def api_register(request: Request, payload: RegisterPayload):
    """JSON registration endpoint for interactive auth portal."""
    csrf_token = request.headers.get("x-csrf-token") or payload.csrf_token
    if not validate_csrf(request, csrf_token):
        return JSONResponse(
            status_code=403,
            content={"ok": False, "error": "Invalid or expired CSRF token. Refresh and retry."},
        )

    ok, status_code, message, user_data, raw_token, ttl = _perform_registration(
        username=payload.username,
        email=payload.email,
        password=payload.password,
        confirm_password=payload.confirm_password,
        remember=payload.remember,
        user_agent=request.headers.get("user-agent", ""),
    )
    if not ok or not raw_token:
        return JSONResponse(status_code=status_code, content={"ok": False, "error": message})

    response = JSONResponse(
        status_code=201,
        content={"ok": True, "message": message, "user": user_data, "redirect": "/"},
    )
    _set_session_cookie(response, raw_token, ttl)
    return response


def _revoke_session(request: Request) -> None:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        with db_session() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(raw_token),))
            conn.commit()


@router.post("/logout")
def logout_form(request: Request):
    """Log out and redirect to the login page."""
    _revoke_session(request)
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return response


@router.post("/api/auth/logout")
def api_logout(request: Request):
    """JSON logout endpoint."""
    _revoke_session(request)
    response = JSONResponse(status_code=200, content={"ok": True, "redirect": "/login"})
    response.delete_cookie(settings.session_cookie_name, path="/")
    return response


@router.get("/api/auth/me")
def api_me(request: Request):
    """Return current authenticated user profile."""
    user = require_user(request)
    return {"ok": True, "user": user}
