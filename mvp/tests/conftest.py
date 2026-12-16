"""Pytest 共用 Fixture：隔離檔案型 SQLite WAL 資料庫與測試用認證標頭。"""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def build_test_settings(db_path: Path) -> Settings:
    buyer_entries = [f"test-buyer-{i}-token:buyer_{i}" for i in range(1, 25)]
    return Settings(
        database_url=f"sqlite:///{db_path}",
        seller_tokens="test-seller-1-token:seller_1,test-seller-2-token:seller_2",
        buyer_tokens=",".join(buyer_entries),
        default_reservation_ttl_seconds=900,
        sqlite_busy_timeout_ms=5000,
    )


@pytest.fixture()
def test_app(tmp_path: Path) -> Iterator[FastAPI]:
    db_file = tmp_path / "test_stocklock.db"
    settings = build_test_settings(db_file)
    app = create_app(settings=settings)
    yield app
    app.state.engine.dispose()


@pytest.fixture()
def client(test_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(test_app) as test_client:
        yield test_client


@pytest.fixture()
def seller1_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-seller-1-token"}


@pytest.fixture()
def seller2_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-seller-2-token"}


@pytest.fixture()
def buyer1_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-buyer-1-token"}


@pytest.fixture()
def buyer2_headers() -> dict[str, str]:
    return {"Authorization": "Bearer test-buyer-2-token"}


@pytest.fixture()
def buyer_headers_factory() -> Callable[[int], dict[str, str]]:
    def _make(index: int) -> dict[str, str]:
        return {"Authorization": f"Bearer test-buyer-{index}-token"}

    return _make
