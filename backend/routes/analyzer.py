"""Stateless analyzer, CSPRNG generator, HIBP k-anonymity proxy, and policy routes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.error import URLError

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from backend.analyzer import DEFAULT_POLICY, ZXCVBN_AVAILABLE, analyze_password, generate_password
from backend.breach import PREFIX_RE, fetch_hibp_range, parse_range_response
from backend.database import db_session, get_user_policy, save_user_policy
from backend.routes.auth import _set_csrf_cookie, get_current_user, require_user, validate_csrf
from backend.security import generate_csrf_token

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter()


class PolicyConfig(BaseModel):
    min_length: int = Field(default=12, ge=4, le=64)
    require_upper: bool = True
    require_lower: bool = True
    require_digit: bool = True
    require_special: bool = True
    disallow_common: bool = True
    disallow_patterns: bool = True
    csrf_token: str | None = None


class AnalyzeRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)
    policy: PolicyConfig | None = None
    csrf_token: str | None = None


class GenerateRequest(BaseModel):
    length: int = Field(default=16, ge=8, le=64)
    use_upper: bool = True
    use_lower: bool = True
    use_digits: bool = True
    use_special: bool = True
    exclude_ambiguous: bool = False
    mode: str = Field(default="random", pattern="^(random|passphrase)$")
    word_count: int = Field(default=4, ge=3, le=8)
    separator: str = Field(default="-", max_length=1)
    csrf_token: str | None = None


POLICY_COOKIE_NAME = "ciphervault_policy"


def _require_csrf(request: Request, body_token: str | None = None) -> None:
    token = request.headers.get("x-csrf-token") or body_token
    if not validate_csrf(request, token):
        raise HTTPException(status_code=403, detail="Invalid or expired CSRF token")


def _resolve_policy(request: Request, conn, user_id: int) -> dict[str, Any]:
    raw_cookie = request.cookies.get(POLICY_COOKIE_NAME)
    if raw_cookie:
        try:
            return {**DEFAULT_POLICY, **json.loads(raw_cookie)}
        except (ValueError, TypeError):
            pass
    return get_user_policy(conn, user_id)


@router.get("/", response_class=HTMLResponse)
def dashboard_page(request: Request):
    """Render the Password Strength Analyzer workspace for authenticated users."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    with db_session() as conn:
        policy = _resolve_policy(request, conn, user["id"])

    csrf_token = generate_csrf_token()
    response = templates.TemplateResponse(
        request,
        "index.html",
        {
            "user": user,
            "csrf_token": csrf_token,
            "policy": policy,
            "zxcvbn_available": ZXCVBN_AVAILABLE,
        },
    )
    _set_csrf_cookie(response, csrf_token)
    return response


@router.post("/api/analyze")
def api_analyze(request: Request, payload: AnalyzeRequest):
    """Stateless password strength analysis (never logged or stored)."""
    user = require_user(request)
    _require_csrf(request, payload.csrf_token)

    with db_session() as conn:
        policy_dict: dict[str, Any] = (
            payload.policy.model_dump(exclude={"csrf_token"})
            if payload.policy
            else get_user_policy(conn, user["id"])
        )

    analysis = analyze_password(
        password=payload.password,
        username=user["username"],
        email=user["email"],
        policy=policy_dict,
    )
    return {"ok": True, "analysis": analysis}


@router.post("/api/generate")
def api_generate(request: Request, payload: GenerateRequest):
    """Generate a cryptographically secure password or passphrase."""
    require_user(request)
    _require_csrf(request, payload.csrf_token)

    result = generate_password(
        length=payload.length,
        use_upper=payload.use_upper,
        use_lower=payload.use_lower,
        use_digits=payload.use_digits,
        use_special=payload.use_special,
        exclude_ambiguous=payload.exclude_ambiguous,
        mode=payload.mode,
        word_count=payload.word_count,
        separator=payload.separator,
    )
    return {"ok": True, **result}


@router.get("/api/breach-prefix/{prefix}")
def api_breach_prefix(request: Request, prefix: str):
    """Proxy HIBP k-anonymity range lookup using ONLY a 5-char SHA-1 prefix."""
    require_user(request)
    if not PREFIX_RE.match(prefix):
        raise HTTPException(status_code=400, detail="Prefix must be exactly 5 hexadecimal characters.")

    norm_prefix = prefix.upper()
    try:
        raw = fetch_hibp_range(norm_prefix)
        suffixes = parse_range_response(raw)
        return {"ok": True, "checked": True, "prefix": norm_prefix, "suffixes": suffixes}
    except (URLError, TimeoutError, OSError) as exc:
        return {
            "ok": False,
            "checked": False,
            "prefix": norm_prefix,
            "suffixes": {},
            "error": f"HIBP API unreachable ({exc})",
        }


@router.get("/api/policy")
def api_get_policy(request: Request):
    """Fetch the authenticated user's custom password policy."""
    user = require_user(request)
    with db_session() as conn:
        policy = _resolve_policy(request, conn, user["id"])
    return {"ok": True, "policy": policy}


@router.put("/api/policy")
def api_save_policy(request: Request, payload: PolicyConfig):
    """Save custom password policy rules for the authenticated user."""
    user = require_user(request)
    _require_csrf(request, payload.csrf_token)

    policy_data = payload.model_dump(exclude={"csrf_token"})
    with db_session() as conn:
        saved = save_user_policy(conn, user["id"], policy_data)
    response = JSONResponse(status_code=200, content={"ok": True, "policy": saved})
    response.set_cookie(
        key=POLICY_COOKIE_NAME,
        value=json.dumps(saved),
        max_age=60 * 60 * 24 * 30,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return response


@router.get("/health")
def health_check():
    """Lightweight health check endpoint."""
    return {"status": "ok", "service": "ciphervault", "zxcvbn": ZXCVBN_AVAILABLE}
