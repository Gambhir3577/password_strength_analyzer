"""SQLite database connection management, schema initialization, and helpers.

Only user accounts, hashed session tokens, rate-limit audit rows, and custom
password policy preferences are persisted. Analyzed passwords are NEVER stored.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from backend.analyzer import DEFAULT_POLICY
from backend.config import settings
from backend.security import hash_password, utc_now_iso


def get_connection() -> sqlite3.Connection:
    """Create a configured SQLite connection."""
    conn = sqlite3.connect(str(settings.database_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    """Context manager yielding an auto-closing SQLite connection."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Initialize database tables and seed a demo user if empty."""
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT UNIQUE NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                user_agent TEXT
            );

            CREATE TABLE IF NOT EXISTS user_policies (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                policy_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS login_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                identifier TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                success INTEGER NOT NULL,
                attempted_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_login_attempts_lookup
                ON login_attempts(identifier, ip_address, attempted_at);
            """
        )

        # Ensure legacy password_history table is dropped if upgrading from v1
        conn.execute("DROP TABLE IF EXISTS password_history")

        existing_count = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        if existing_count == 0:
            conn.execute(
                """
                INSERT INTO users(username, email, password_hash, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    "demo",
                    "demo@ciphervault.local",
                    hash_password("CipherDemo!2026"),
                    utc_now_iso(),
                ),
            )
        conn.commit()


def get_user_policy(conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
    """Load saved custom password policy for a user, or return defaults."""
    row = conn.execute(
        "SELECT policy_json FROM user_policies WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if not row:
        return dict(DEFAULT_POLICY)
    try:
        loaded = json.loads(row["policy_json"])
        return {**DEFAULT_POLICY, **loaded}
    except (ValueError, TypeError):
        return dict(DEFAULT_POLICY)


def save_user_policy(conn: sqlite3.Connection, user_id: int, policy: dict[str, Any]) -> dict[str, Any]:
    """Persist custom password policy preferences for a user."""
    normalized = {**DEFAULT_POLICY, **policy}
    try:
        conn.execute(
            """
            INSERT INTO user_policies(user_id, policy_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                policy_json = excluded.policy_json,
                updated_at = excluded.updated_at
            """,
            (user_id, json.dumps(normalized), utc_now_iso()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        # On ephemeral serverless instances where user_id was created on a different instance,
        # skip FK persistence gracefully; the cookie fallback preserves the policy.
        conn.rollback()
    return normalized
