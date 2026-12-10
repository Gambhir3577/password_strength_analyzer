"""Application configuration and secret management."""

from __future__ import annotations

import hashlib
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
RUNTIME_DATA_DIR = Path("/tmp/ciphervault") if os.environ.get("VERCEL") else BASE_DIR
DEFAULT_DB_PATH = RUNTIME_DATA_DIR / "passwords.db"
SECRET_FILE_PATH = RUNTIME_DATA_DIR / ".app_secret"


def _load_or_create_secret() -> str:
    env_secret = os.environ.get("APP_SECRET_KEY")
    if env_secret:
        return env_secret
    if os.environ.get("VERCEL"):
        # Derive a deterministic per-deployment key across serverless lambdas
        # when APP_SECRET_KEY is not explicitly configured in Vercel env vars.
        seed = "|".join(
            [
                os.environ.get("VERCEL_DEPLOYMENT_ID", ""),
                os.environ.get("VERCEL_GIT_COMMIT_SHA", ""),
                os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", ""),
                os.environ.get("VERCEL_URL", ""),
                "ciphervault-vercel-runtime",
            ]
        )
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()
    if SECRET_FILE_PATH.exists():
        stored = SECRET_FILE_PATH.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored
    generated = secrets.token_hex(32)
    try:
        RUNTIME_DATA_DIR.mkdir(parents=True, exist_ok=True)
        SECRET_FILE_PATH.write_text(generated, encoding="utf-8")
        os.chmod(SECRET_FILE_PATH, 0o600)
    except OSError:
        pass
    return generated


class Settings:
    """Centralized runtime settings."""

    def __init__(self) -> None:
        self.app_name: str = "CipherVault"
        self.secret_key: str = _load_or_create_secret()
        self.database_path: Path = Path(
            os.environ.get("DATABASE_PATH", str(DEFAULT_DB_PATH))
        )
        self.session_cookie_name: str = "ciphervault_session"
        self.session_ttl_seconds: int = 60 * 60 * 24  # 24 hours
        self.remember_ttl_seconds: int = 60 * 60 * 24 * 7  # 7 days
        self.csrf_ttl_seconds: int = 60 * 60 * 4  # 4 hours
        self.max_login_attempts: int = 5
        self.lockout_window_seconds: int = 300  # 5 minutes
        self.pbkdf2_iterations: int = 310_000


settings = Settings()
