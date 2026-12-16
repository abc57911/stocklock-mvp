"""核心業務流程測試：建立商品、保留、確認、取消、冪等重播與 TTL 逾時釋放。"""

import time

from fastapi.testclient import TestClient


def test_health_check(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_full_reservation_and_confirm_flow(
    client: TestClient,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
) -> None:
    # 1. 賣家建立商品
    create_resp = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={
            "name": "宇治抹茶餅乾",
            "price_cents": 68000,
            "total_stock": 5,
            "reservation_ttl_seconds": 600,
        },
    )
    assert create_resp.status_code == 201
    item = create_resp.json()
    assert item["seller_id"] == "seller_1"
    assert item["total_stock"] == 5
    assert item["available_stock"] == 5

    # 2. 公開查詢列表與單筆
    list_resp = client.get("/api/v1/items")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    get_resp = client.get(f"/api/v1/items/{item['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["available_stock"] == 5

    # 3. 買家建立保留單（扣減 2 件）
    res_resp = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "order-flow-001"},
        json={"item_id": item["id"], "quantity": 2},
    )
    assert res_resp.status_code == 201
    reservation = res_resp.json()
    assert reservation["status"] == "RESERVED"
    assert reservation["quantity"] == 2
    assert reservation["buyer_id"] == "buyer_1"

    # 驗證庫存剩餘 3 件
    after_reserve = client.get(f"/api/v1/items/{item['id']}").json()
    assert after_reserve["available_stock"] == 3

    # 4. 買家本人與商品賣家皆可查詢保留單
    buyer_view = client.get(
        f"/api/v1/reservations/{reservation['id']}",
        headers=buyer1_headers,
    )
    assert buyer_view.status_code == 200
    assert buyer_view.json()["status"] == "RESERVED"

    seller_view = client.get(
        f"/api/v1/reservations/{reservation['id']}",
        headers=seller1_headers,
    )
    assert seller_view.status_code == 200
    assert seller_view.json()["id"] == reservation["id"]

    # 5. 買家確認付款
    confirm_resp = client.post(
        f"/api/v1/reservations/{reservation['id']}/confirm",
        headers=buyer1_headers,
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["status"] == "CONFIRMED"

    # 6. 已確認單不可重複確認或取消
    assert (
        client.post(
            f"/api/v1/reservations/{reservation['id']}/confirm",
            headers=buyer1_headers,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/reservations/{reservation['id']}/cancel",
            headers=buyer1_headers,
        ).status_code
        == 409
    )


def test_cancel_reservation_restores_stock(
    client: TestClient,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
) -> None:
    item = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={"name": "焦糖布丁", "price_cents": 45000, "total_stock": 3},
    ).json()

    reservation = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "cancel-test-001"},
        json={"item_id": item["id"], "quantity": 2},
    ).json()
    assert client.get(f"/api/v1/items/{item['id']}").json()["available_stock"] == 1

    cancel_resp = client.post(
        f"/api/v1/reservations/{reservation['id']}/cancel",
        headers=buyer1_headers,
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"

    # 取消後庫存立即歸還
    assert client.get(f"/api/v1/items/{item['id']}").json()["available_stock"] == 3

    # 已取消單無法再確認或重複取消
    assert (
        client.post(
            f"/api/v1/reservations/{reservation['id']}/confirm",
            headers=buyer1_headers,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/reservations/{reservation['id']}/cancel",
            headers=buyer1_headers,
        ).status_code
        == 409
    )


def test_idempotency_replay_and_conflict(
    client: TestClient,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
) -> None:
    item_a = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={"name": "商品 A", "price_cents": 10000, "total_stock": 5},
    ).json()
    item_b = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={"name": "商品 B", "price_cents": 20000, "total_stock": 5},
    ).json()

    # 缺少 Idempotency-Key 回傳 400
    missing_key_resp = client.post(
        "/api/v1/reservations",
        headers=buyer1_headers,
        json={"item_id": item_a["id"], "quantity": 2},
    )
    assert missing_key_resp.status_code == 400
    assert missing_key_resp.json()["code"] == "MISSING_IDEMPOTENCY_KEY"

    # 第一次建立 -> 201
    first = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "idem-key-001"},
        json={"item_id": item_a["id"], "quantity": 2},
    )
    assert first.status_code == 201
    first_data = first.json()

    # 同買家、同 key、同參數重送 -> 200，不重複扣庫存
    replay = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "idem-key-001"},
        json={"item_id": item_a["id"], "quantity": 2},
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == first_data["id"]
    assert client.get(f"/api/v1/items/{item_a['id']}").json()["available_stock"] == 3

    # 同 key 但不同數量 -> 409
    conflict_qty = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "idem-key-001"},
        json={"item_id": item_a["id"], "quantity": 3},
    )
    assert conflict_qty.status_code == 409
    assert conflict_qty.json()["code"] == "IDEMPOTENCY_CONFLICT"

    # 同 key 但不同商品 -> 409
    conflict_item = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "idem-key-001"},
        json={"item_id": item_b["id"], "quantity": 2},
    )
    assert conflict_item.status_code == 409
    assert conflict_item.json()["code"] == "IDEMPOTENCY_CONFLICT"


def test_ttl_lazy_expiration_restores_stock_and_blocks_confirm(
    client: TestClient,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
    buyer2_headers: dict[str, str],
) -> None:
    # 建立 TTL 僅 1 秒、庫存 1 件的商品
    item = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={
            "name": "快閃限時商品",
            "price_cents": 30000,
            "total_stock": 1,
            "reservation_ttl_seconds": 1,
        },
    ).json()

    # 買家 1 鎖定唯一 1 件庫存
    res1 = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "ttl-buyer1"},
        json={"item_id": item["id"], "quantity": 1},
    )
    assert res1.status_code == 201
    res1_id = res1.json()["id"]

    # 逾時前，買家 2 無法搶購
    blocked = client.post(
        "/api/v1/reservations",
        headers={**buyer2_headers, "Idempotency-Key": "ttl-buyer2-early"},
        json={"item_id": item["id"], "quantity": 1},
    )
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "INSUFFICIENT_STOCK"

    # 等待超過 TTL（1 秒）
    time.sleep(1.15)

    # 查詢商品觸發逾時釋放，庫存恢復為 1
    refreshed_item = client.get(f"/api/v1/items/{item['id']}").json()
    assert refreshed_item["available_stock"] == 1

    # 原保留單狀態轉為 EXPIRED，且無法再確認付款
    expired_view = client.get(
        f"/api/v1/reservations/{res1_id}",
        headers=buyer1_headers,
    )
    assert expired_view.status_code == 200
    assert expired_view.json()["status"] == "EXPIRED"

    late_confirm = client.post(
        f"/api/v1/reservations/{res1_id}/confirm",
        headers=buyer1_headers,
    )
    assert late_confirm.status_code == 409
    assert late_confirm.json()["code"] == "RESERVATION_EXPIRED"

    # 買家 2 現在可順利搶購釋放回來的庫存
    res2 = client.post(
        "/api/v1/reservations",
        headers={**buyer2_headers, "Idempotency-Key": "ttl-buyer2-after-expire"},
        json={"item_id": item["id"], "quantity": 1},
    )
    assert res2.status_code == 201
    assert res2.json()["status"] == "RESERVED"


def test_not_found_resources(
    client: TestClient,
    buyer1_headers: dict[str, str],
) -> None:
    assert client.get("/api/v1/items/99999").status_code == 404
    assert (
        client.get("/api/v1/reservations/99999", headers=buyer1_headers).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/reservations",
            headers={**buyer1_headers, "Idempotency-Key": "missing-item"},
            json={"item_id": 99999, "quantity": 1},
        ).status_code
        == 404
    )
