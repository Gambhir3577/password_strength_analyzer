"""CipherVault — Password Strength Analyzer & Auth Backend entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.database import init_db
from backend.routes.analyzer import router as analyzer_router
from backend.routes.auth import router as auth_router

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and demo user on application startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    """Application factory for CipherVault."""
    application = FastAPI(
        title="CipherVault — Password Strength Analyzer",
        version="2.0.0",
        lifespan=lifespan,
    )
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    application.include_router(auth_router)
    application.include_router(analyzer_router)
    return application


app = create_app()


if __name__ == "__main__":
    import os
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    uvicorn.run("app:app", host=host, port=port, reload=not bool(os.environ.get("PORT")))
