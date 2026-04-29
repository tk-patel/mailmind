"""FastAPI application — MailMind REST API.

All routes are prefixed with /api/v1. OpenAPI docs available at /docs.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mailmind.api.routers import (
    accounts,
    actions,
    classification_jobs,
    config,
    emails,
    labels,
    query,
    rules,
    stats,
)
from mailmind.core.config import get_settings
from mailmind.core.database import init_db


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize the database on startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]

    application = FastAPI(
        title="MailMind API",
        description=(
            "AI-powered email management REST API. "
            "Provides endpoints for listing emails, classifying with AI, "
            "managing labels/rules, running batch actions, querying with natural language, "
            "and viewing statistics."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    PREFIX = "/api/v1"

    application.include_router(accounts.router, prefix=PREFIX)
    application.include_router(classification_jobs.router, prefix=PREFIX)
    application.include_router(emails.router, prefix=PREFIX)
    application.include_router(labels.router, prefix=PREFIX)
    application.include_router(rules.router, prefix=PREFIX)
    application.include_router(actions.router, prefix=PREFIX)
    application.include_router(stats.router, prefix=PREFIX)
    application.include_router(query.router, prefix=PREFIX)
    application.include_router(config.router, prefix=PREFIX)

    @application.get("/", include_in_schema=False)
    def root() -> dict:
        return {"service": "MailMind API", "version": "0.1.0", "docs": "/docs"}

    @application.get("/health", tags=["Health"])
    def health() -> dict:
        """Simple health check endpoint."""
        return {"status": "ok"}

    return application


app = create_app()
