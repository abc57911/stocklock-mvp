"""資安防護測試：認證、RBAC、IDOR 越權、輸入驗證與防竄改、SQLi、安全錯誤回應。"""

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.services import inventory


def test_authentication_required_and_invalid_token(client: TestClient) -> None:
    # 未帶 Token
    no_auth = client.post(
        "/api/v1/items",
        json={"name": "未認證商品", "price_cents": 1000, "total_stock": 1},
    )
    assert no_auth.status_code == 401
    assert no_auth.json()["code"] == "AUTH_MISSING_TOKEN"

    # 無效 Token
    bad_auth = client.post(
        "/api/v1/items",
        headers={"Authorization": "Bearer totally-invalid-token"},
        json={"name": "無效 Token 商品", "price_cents": 1000, "total_stock": 1},
    )
    assert bad_auth.status_code == 401
    assert bad_auth.json()["code"] == "AUTH_INVALID_TOKEN"


def test_rbac_role_isolation(
    client: TestClient,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
) -> None:
    # 買家不可建立商品
    buyer_create = client.post(
        "/api/v1/items",
        headers=buyer1_headers,
        json={"name": "越權建立", "price_cents": 1000, "total_stock": 1},
    )
    assert buyer_create.status_code == 403
    assert buyer_create.json()["code"] == "FORBIDDEN_ROLE"

    item = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={"name": "合法商品", "price_cents": 1000, "total_stock": 2},
    ).json()

    # 賣家不可冒充買家建立保留單
    seller_reserve = client.post(
        "/api/v1/reservations",
        headers={**seller1_headers, "Idempotency-Key": "seller-trying-to-buy"},
        json={"item_id": item["id"], "quantity": 1},
    )
    assert seller_reserve.status_code == 403
    assert seller_reserve.json()["code"] == "FORBIDDEN_ROLE"


def test_idor_cross_buyer_and_cross_seller_forbidden(
    client: TestClient,
    seller1_headers: dict[str, str],
    seller2_headers: dict[str, str],
    buyer1_headers: dict[str, str],
    buyer2_headers: dict[str, str],
) -> None:
    item = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={"name": "賣家 1 商品", "price_cents": 50000, "total_stock": 5},
    ).json()

    reservation = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": "idor-target-001"},
        json={"item_id": item["id"], "quantity": 1},
    ).json()
    res_id = reservation["id"]

    # 買家 2 嘗試查詢、確認、取消買家 1 的保留單 -> 一律 403
    for method, path in [
        ("GET", f"/api/v1/reservations/{res_id}"),
        ("POST", f"/api/v1/reservations/{res_id}/confirm"),
        ("POST", f"/api/v1/reservations/{res_id}/cancel"),
    ]:
        resp = client.request(method, path, headers=buyer2_headers)
        assert resp.status_code == 403
        assert resp.json()["code"] == "FORBIDDEN_RESOURCE"

    # 賣家 2 嘗試查詢賣家 1 商品的保留單 -> 403
    cross_seller = client.get(
        f"/api/v1/reservations/{res_id}",
        headers=seller2_headers,
    )
    assert cross_seller.status_code == 403
    assert cross_seller.json()["code"] == "FORBIDDEN_RESOURCE"

    # 買家 1 保留單應維持未受竄改的 RESERVED 狀態
    still_reserved = client.get(
        f"/api/v1/reservations/{res_id}",
        headers=buyer1_headers,
    )
    assert still_reserved.status_code == 200
    assert still_reserved.json()["status"] == "RESERVED"


def test_input_validation_and_mass_assignment_blocked(
    client: TestClient,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
) -> None:
    # 建立商品夾帶未授權欄位或非法數值 -> 422
    invalid_item_payloads = [
        {"name": "負價格", "price_cents": -100, "total_stock": 5},
        {"name": "零庫存", "price_cents": 1000, "total_stock": 0},
        {"name": "布林庫存", "price_cents": 1000, "total_stock": True},
        {
            "name": "篡改賣家",
            "price_cents": 1000,
            "total_stock": 5,
            "seller_id": "hijacked_seller",
        },
        {
            "name": "篡改可用庫存",
            "price_cents": 1000,
            "total_stock": 5,
            "available_stock": 999,
        },
    ]
    for payload in invalid_item_payloads:
        resp = client.post("/api/v1/items", headers=seller1_headers, json=payload)
        assert resp.status_code == 422
        assert resp.json()["code"] == "VALIDATION_ERROR"

    item = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={"name": "正常商品", "price_cents": 10000, "total_stock": 10},
    ).json()

    # 建立保留單負數、零、超大數量、布林、或嘗試 mass assignment 竄改 status -> 422
    invalid_reservation_payloads = [
        {"item_id": item["id"], "quantity": -5},
        {"item_id": item["id"], "quantity": 0},
        {"item_id": item["id"], "quantity": 101},
        {"item_id": item["id"], "quantity": True},
        {"item_id": item["id"], "quantity": 1, "status": "CONFIRMED"},
        {"item_id": item["id"], "quantity": 1, "buyer_id": "buyer_2"},
    ]
    for idx, payload in enumerate(invalid_reservation_payloads):
        resp = client.post(
            "/api/v1/reservations",
            headers={**buyer1_headers, "Idempotency-Key": f"invalid-input-{idx}"},
            json=payload,
        )
        assert resp.status_code == 422
        assert resp.json()["code"] == "VALIDATION_ERROR"


def test_sql_injection_payloads_safely_handled(
    client: TestClient,
    seller1_headers: dict[str, str],
    buyer1_headers: dict[str, str],
) -> None:
    sqli_name = "抹茶'; DROP TABLE items; --"
    created = client.post(
        "/api/v1/items",
        headers=seller1_headers,
        json={"name": sqli_name, "price_cents": 15000, "total_stock": 3},
    )
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert created.json()["name"] == sqli_name

    # Idempotency-Key 帶 SQLi 字串應以參數化查詢安全儲存，不影響其他資料
    sqli_key = "' OR '1'='1"
    res = client.post(
        "/api/v1/reservations",
        headers={**buyer1_headers, "Idempotency-Key": sqli_key},
        json={"item_id": item_id, "quantity": 1},
    )
    assert res.status_code == 201
    assert res.json()["idempotency_key"] == sqli_key

    # 路徑參數注入字串應被強型別拒絕（422），不進入 SQL 查詢
    path_sqli = client.get("/api/v1/items/1%20OR%201=1")
    assert path_sqli.status_code == 422

    # 確認資料表與紀錄依然完整
    items = client.get("/api/v1/items").json()
    assert len(items) == 1
    assert items[0]["available_stock"] == 2


def test_unhandled_exception_does_not_leak_internals(
    test_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(_db):
        raise RuntimeError(
            "sqlite3.OperationalError at /secret/path/stocklock.db: SELECT * FROM items"
        )

    monkeypatch.setattr(inventory, "list_items", _boom)

    with TestClient(test_app, raise_server_exceptions=False) as safe_client:
        resp = safe_client.get("/api/v1/items")

    assert resp.status_code == 500
    body_text = resp.text
    payload = resp.json()
    assert payload == {
        "code": "INTERNAL_SERVER_ERROR",
        "message": "系統發生內部錯誤，請稍後再試",
    }
    for forbidden_fragment in ("Traceback", "OperationalError", "/secret/path", "SELECT"):
        assert forbidden_fragment not in body_text
