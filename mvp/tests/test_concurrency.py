"""多執行緒併發搶購測試：驗證 SQLite WAL + BEGIN IMMEDIATE + 條件扣減零超賣。"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import threading

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import Item, Reservation, ReservationStatus


def test_concurrent_grab_last_single_item_no_oversell(
    test_app: FastAPI,
    seller1_headers: dict[str, str],
    buyer_headers_factory: Callable[[int], dict[str, str]],
) -> None:
    with TestClient(test_app) as setup_client:
        item = setup_client.post(
            "/api/v1/items",
            headers=seller1_headers,
            json={"name": "限量 1 件隱藏款", "price_cents": 120000, "total_stock": 1},
        ).json()

    worker_count = 10
    barrier = threading.Barrier(worker_count)

    def _worker(idx: int) -> tuple[int, dict]:
        headers = {
            **buyer_headers_factory(idx),
            "Idempotency-Key": f"race-single-{idx}",
        }
        with TestClient(test_app) as local_client:
            barrier.wait()
            resp = local_client.post(
                "/api/v1/reservations",
                headers=headers,
                json={"item_id": item["id"], "quantity": 1},
            )
            return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        results = list(pool.map(_worker, range(1, worker_count + 1)))

    status_codes = [code for code, _ in results]
    assert status_codes.count(201) == 1
    assert status_codes.count(409) == worker_count - 1
    assert all(code in (201, 409) for code in status_codes)

    with test_app.state.session_factory() as db:
        db_item = db.get(Item, item["id"])
        assert db_item is not None
        assert db_item.available_stock == 0

        reserved_total = db.scalar(
            select(func.coalesce(func.sum(Reservation.quantity), 0)).where(
                Reservation.item_id == item["id"],
                Reservation.status == ReservationStatus.RESERVED,
            )
        )
        assert reserved_total == 1


def test_concurrent_grab_limited_stock_high_contention(
    test_app: FastAPI,
    seller1_headers: dict[str, str],
    buyer_headers_factory: Callable[[int], dict[str, str]],
) -> None:
    total_stock = 5
    worker_count = 20

    with TestClient(test_app) as setup_client:
        item = setup_client.post(
            "/api/v1/items",
            headers=seller1_headers,
            json={
                "name": "限量 5 件熱門團購",
                "price_cents": 59000,
                "total_stock": total_stock,
            },
        ).json()

    barrier = threading.Barrier(worker_count)

    def _worker(idx: int) -> int:
        headers = {
            **buyer_headers_factory(idx),
            "Idempotency-Key": f"race-multi-{idx}",
        }
        with TestClient(test_app) as local_client:
            barrier.wait()
            resp = local_client.post(
                "/api/v1/reservations",
                headers=headers,
                json={"item_id": item["id"], "quantity": 1},
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        codes = list(pool.map(_worker, range(1, worker_count + 1)))

    assert codes.count(201) == total_stock
    assert codes.count(409) == worker_count - total_stock

    with test_app.state.session_factory() as db:
        db_item = db.get(Item, item["id"])
        assert db_item is not None
        assert db_item.available_stock == 0

        reserved_total = db.scalar(
            select(func.coalesce(func.sum(Reservation.quantity), 0)).where(
                Reservation.item_id == item["id"],
                Reservation.status == ReservationStatus.RESERVED,
            )
        )
        assert reserved_total == total_stock


def test_concurrent_same_idempotency_key_deducts_once(
    test_app: FastAPI,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
) -> None:
    with TestClient(test_app) as setup_client:
        item = setup_client.post(
            "/api/v1/items",
            headers=seller1_headers,
            json={"name": "防連點測試商品", "price_cents": 25000, "total_stock": 5},
        ).json()

    worker_count = 6
    barrier = threading.Barrier(worker_count)

    def _worker(_idx: int) -> tuple[int, int]:
        headers = {**buyer1_headers, "Idempotency-Key": "same-click-burst"}
        with TestClient(test_app) as local_client:
            barrier.wait()
            resp = local_client.post(
                "/api/v1/reservations",
                headers=headers,
                json={"item_id": item["id"], "quantity": 1},
            )
            return resp.status_code, resp.json()["id"]

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        results = list(pool.map(_worker, range(worker_count)))

    codes = [code for code, _ in results]
    reservation_ids = {rid for _, rid in results}

    assert codes.count(201) == 1
    assert codes.count(200) == worker_count - 1
    assert len(reservation_ids) == 1

    with test_app.state.session_factory() as db:
        db_item = db.get(Item, item["id"])
        assert db_item is not None
        assert db_item.available_stock == 4
