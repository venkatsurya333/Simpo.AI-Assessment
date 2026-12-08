"""Pytest fixtures providing isolated temporary SQLite databases and FastAPI test clients."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.database import init_db
from app.main import create_app


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    """Create and initialize an isolated SQLite database for a single test."""
    db_path = tmp_path / "test_dispatch.db"
    init_db(db_path)
    return db_path


@pytest.fixture()
def client(temp_db: Path) -> Iterator[TestClient]:
    """Yield a FastAPI TestClient wired to the isolated temporary SQLite database."""
    app = create_app(db_path=temp_db)
    with TestClient(app) as test_client:
        yield test_client
