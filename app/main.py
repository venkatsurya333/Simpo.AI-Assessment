"""FastAPI application entry point and static dashboard hosting."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import init_db
from app.router import router

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = PROJECT_ROOT / "static"


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Create and configure the FastAPI Field Dispatch Router application."""

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        init_db(getattr(app_instance.state, "db_path", None))
        yield

    application = FastAPI(
        title="Simpo.ai Field Dispatch Router",
        description=(
            "Transaction-safe appliance repair dispatch router with SQLite locking, "
            "deterministic proximity/workload ranking, manager exception queue, and "
            "full webhook input reconciliation."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.db_path = Path(db_path) if db_path is not None else None
    application.include_router(router)
    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", include_in_schema=False)
    def serve_dashboard() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return application


app = create_app()
