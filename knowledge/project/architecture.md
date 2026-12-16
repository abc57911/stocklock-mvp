# 系統架構與實作計畫（Architecture）

更新：2026-12-16｜範圍：`mvp/` FastAPI 後端｜來源：已確認之 StockLock MVP 實作規格（實作後以程式碼為準）

---

## 一、資料模型設計（SQLite + SQLAlchemy 2.0）

### 1. `items`（開團商品）
| 欄位 | 型別與約束 | 說明 |
| --- | --- | --- |
| `id` | Integer PK | 商品主鍵 |
| `seller_id` | String, Indexed, NOT NULL | 商品所屬賣家 ID（用於權限隔離） |
| `name` | String(100), NOT NULL | 商品名稱 |
| `price_cents` | Integer, `> 0` | 單價（以分為單位，避免浮點誤差） |
| `total_stock` | Integer, `> 0` | 開團總庫存 |
| `available_stock` | Integer, `>= 0`, `<= total_stock` | 目前可保留庫存 |
| `reservation_ttl_seconds` | Integer, default `900` | 保留單有效秒數（預設 15 分鐘；測試可設為短秒數驗證逾時釋放） |
| `created_at` | DateTime (UTC) | 建立時間 |

### 2. `reservations`（限時庫存保留單）
| 欄位 | 型別與約束 | 說明 |
| --- | --- | --- |
| `id` | Integer PK | 保留單主鍵 |
| `item_id` | Integer FK (`items.id`), Indexed | 關聯商品 |
| `buyer_id` | String, Indexed, NOT NULL | 買家 ID |
| `quantity` | Integer, `> 0` | 保留數量 |
| `status` | Enum (`RESERVED`, `CONFIRMED`, `CANCELLED`, `EXPIRED`) | 保留單狀態 |
| `idempotency_key` | String(128), NOT NULL | 冪等鍵（與 `buyer_id` 設為複合唯一約束） |
| `expires_at` | DateTime (UTC), Indexed | 過期時間 |
| `created_at` / `updated_at` | DateTime (UTC) | 建立與更新時間 |

---

## 二、API 介面規劃（REST + OpenAPI Swagger）

驗證方式：需驗證的端點使用 `Authorization: Bearer <token>`。MVP 測試用賣家／買家 Token 由環境變數載入（不寫死於程式碼），並提供 `.env.example`。

| Method | Path | 權限 | 功能與關鍵回應碼 |
| --- | --- | --- | --- |
| `GET` | `/health` | 公開 | 健康檢查（`200`） |
| `POST` | `/api/v1/items` | 賣家 | 建立開團商品與初始庫存（`201`、驗證失敗 `422`、非賣家 `403`） |
| `GET` | `/api/v1/items` | 公開 | 查詢商品列表（先觸發逾期釋放，回傳即時可用庫存 `200`） |
| `GET` | `/api/v1/items/{item_id}` | 公開 | 查詢單一商品與即時庫存（`200`、不存在 `404`） |
| `POST` | `/api/v1/reservations` | 買家 | 建立限時保留單，支援 `Idempotency-Key` Header（新建 `201`、冪等重播 `200`、庫存不足或參數衝突 `409`） |
| `GET` | `/api/v1/reservations/{id}` | 買家本人或商品賣家 | 查詢保留單狀態（`200`、越權 `403`、不存在 `404`） |
| `POST` | `/api/v1/reservations/{id}/confirm` | 買家本人 | 模擬確認付款轉 `CONFIRMED`（`200`、已過期／已取消 `409`、越權 `403`） |
| `POST` | `/api/v1/reservations/{id}/cancel` | 買家本人 | 取消保留單並立即歸還庫存（`200`、非 `RESERVED` 狀態 `409`、越權 `403`） |

---

## 三、核心業務規則與資安設計

1. **併發防超賣**：
   - SQLite 啟用 WAL 模式與合理 `busy_timeout`。
   - 扣庫存交易開始時執行 `BEGIN IMMEDIATE` 取得寫鎖，於同一交易內先釋放該商品逾時保留單，再以條件更新 `UPDATE items SET available_stock = available_stock - :qty WHERE id = :id AND available_stock >= :qty` 原子扣減；受影響列數為 0 則回滾並回傳 `409 Conflict`。
2. **冪等性防重複下單**：
   - 建立保留單需帶 `Idempotency-Key` Header（缺漏回傳 `400` / `422`）。
   - 同買家以相同 `Idempotency-Key` 且相同 `(item_id, quantity)` 重送時，回傳既有保留單（`200`）不重複扣庫存；若 key 相同但商品或數量不同則回傳 `409 Conflict`。
3. **逾時自動釋放（Lazy Expiration）**：
   - 查詢商品、建立／確認／取消保留單前，自動將 `status == RESERVED AND expires_at <= now` 的保留單標記為 `EXPIRED` 並加回 `available_stock`。
   - 正式環境擴展方向：可平滑升級為背景排程（Worker）或 Redis TTL + DB 同步。
4. **資安防護（對應初試簡報 Slide 7）**：
   - **越權防護（IDOR / RBAC）**：嚴格檢查角色與資源擁有者（`buyer_id` / `seller_id`），越權一律回傳 `403 Forbidden`。
   - **輸入驗證與防竄改**：Pydantic v2 設定 `extra="forbid"`，限制數值範圍（`quantity > 0`、`price_cents > 0`），不允許由請求修改 `status` 或價格。
   - **SQL Injection 防護**：全面採 SQLAlchemy ORM 參數化查詢，禁止字串拼接 SQL。
   - **安全錯誤回應**：全域 Exception Handler 統一回傳標準 JSON（`code`、`message`），不暴露 traceback、SQL 或檔案路徑。

---

## 四、檔案結構規劃（`mvp/`）

```text
mvp/
├── requirements.txt
├── .env.example
├── README.md
├── seed.py
├── app/
│   ├── __init__.py
│   ├── config.py             # 環境變數載入（pydantic-settings）
│   ├── database.py           # SQLAlchemy Engine / WAL 設定 / Session
│   ├── models.py             # Item, Reservation ORM 模型
│   ├── schemas.py            # Pydantic v2 Request / Response（extra="forbid"）
│   ├── auth.py               # Bearer Token 驗證與賣家／買家角色解析
│   ├── errors.py             # 自訂領域例外與全域安全錯誤處理
│   ├── main.py               # FastAPI App 進入點與 /health
│   ├── services/
│   │   ├── __init__.py
│   │   └── inventory.py      # 原子扣減、TTL 釋放、冪等與狀態機邏輯
│   └── routers/
│       ├── __init__.py
│       ├── items.py
│       └── reservations.py
└── tests/
    ├── conftest.py
    ├── test_flow.py          # 正常流程、冪等重播、TTL 逾時釋放
    ├── test_concurrency.py   # 多執行緒併發搶購防超賣測試
    └── test_security.py      # IDOR 越權、輸入篡改、SQLi、錯誤回應檢查
```

---

## 五、標準實作步驟
1. 建立 `mvp/.venv` 並安裝依賴（`fastapi`、`uvicorn`、`sqlalchemy`、`pydantic-settings`、`pytest`、`httpx`）。
2. 實作分層程式碼與 `seed.py`，移除 `mvp/.gitkeep`。
3. 撰寫並執行 `pytest -v`，確保正常、異常、併發與資安測試全數通過。
4. 啟動本機 `uvicorn` 執行 `curl` 實測並記錄輸出，完成後立即關閉背景 server。
5. 同步更新 `knowledge/workflows/operations.md`、`knowledge/workflows/validation.md`、`knowledge/security/threat-model.md`、`knowledge/project/status.md` 與 `mvp/README.md`。
