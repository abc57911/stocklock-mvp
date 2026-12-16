# StockLock MVP（FastAPI 後端）

針對社群開團／代購場景的 **限時庫存保留與防超賣後端 API MVP**，以 Python FastAPI + SQLAlchemy 2.0 + SQLite（WAL 模式）實作。

## 核心能力
- **併發防超賣**：SQLite 啟用 WAL + `busy_timeout` + `BEGIN IMMEDIATE` 寫鎖，搭配條件式原子扣減 `UPDATE items SET available_stock = available_stock - :qty WHERE id = :id AND available_stock >= :qty`。
- **冪等防重複下單**：`POST /api/v1/reservations` 強制要求 `Idempotency-Key` Header，搭配 `(buyer_id, idempotency_key)` 複合唯一約束；同參數重送回傳 `200` 不重複扣庫存，參數衝突回傳 `409`。
- **逾時自動釋放（Lazy Expiration）**：查詢商品或操作保留單前，自動將 `RESERVED` 且逾時的保留單標記為 `EXPIRED` 並歸還 `available_stock`。
- **資安防護**：環境變數載入 Bearer Token（常數時間比對）、RBAC 與資源擁有者隔離（防 IDOR）、Pydantic v2 `extra="forbid"` 防欄位注入、ORM 參數化查詢防 SQLi、全域安全 JSON 錯誤處理。

## 環境需求
- Python 3.11+（本機實測環境：Python 3.14.2）

## 快速啟動

```bash
cd mvp

# 1. 建立虛擬環境並安裝依賴
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 複製本機開發用環境變數範本（.env 不入版控）
cp .env.example .env

# 3. 寫入展示用測試商品（可重複執行，冪等寫入）
python seed.py

# 4. 啟動 FastAPI 服務
uvicorn app.main:app --reload
```

啟動成功（顯示 `Application startup complete.`）後，請改開啟以下入口：

- **Swagger UI（互動式測試介面）**：`http://127.0.0.1:8000/docs`
- **ReDoc API 文件**：`http://127.0.0.1:8000/redoc`
- **健康檢查**：`http://127.0.0.1:8000/health`
- **公開商品列表**：`http://127.0.0.1:8000/api/v1/items`

> **注意**：本專案為純後端 API，未註冊根路徑 `GET /`（及 `/favicon.ico`），直接開啟 `http://127.0.0.1:8000/` 回傳 `404 Not Found` 屬正常行為。測試完成後按 `Ctrl+C` 停止服務。

## 執行自動化測試

```bash
cd mvp
.venv/bin/pytest -v
```

測試涵蓋：
- `tests/test_flow.py`：健康檢查、商品與保留單完整生命週期、取消歸還庫存、冪等重播與衝突、TTL 逾時自動釋放、404 處理。
- `tests/test_concurrency.py`：10 執行緒併發搶最後 1 件、20 執行緒併發搶 5 件、同買家 6 執行緒同 `Idempotency-Key` 連點測試。
- `tests/test_security.py`：未認證／無效 Token（401）、RBAC 角色隔離（403）、跨買家／跨賣家 IDOR（403）、負數與欄位注入（422）、SQLi payload 防護、未預期例外不洩漏內部資訊（500）。

## API 端點總覽

| Method | Path | 權限 | 說明 |
| --- | --- | --- | --- |
| `GET` | `/health` | 公開 | 健康檢查（`200`） |
| `POST` | `/api/v1/items` | 賣家 | 建立開團商品與初始庫存（`201`） |
| `GET` | `/api/v1/items` | 公開 | 查詢商品列表與即時可用庫存（`200`） |
| `GET` | `/api/v1/items/{item_id}` | 公開 | 查詢單一商品與即時可用庫存（`200` / `404`） |
| `POST` | `/api/v1/reservations` | 買家 | 建立限時保留單，需帶 `Idempotency-Key`（新建 `201` / 重播 `200` / 衝突 `409`） |
| `GET` | `/api/v1/reservations/{id}` | 買家本人或商品賣家 | 查詢保留單狀態（`200` / `403` / `404`） |
| `POST` | `/api/v1/reservations/{id}/confirm` | 買家本人 | 模擬確認付款轉 `CONFIRMED`（`200` / `409` / `403`） |
| `POST` | `/api/v1/reservations/{id}/cancel` | 買家本人 | 取消保留單並立即歸還庫存（`200` / `409` / `403`） |

## 已知限制與模擬範圍
- **真實運作**：SQLite WAL 資料庫、交易隔離與條件原子扣減、冪等鍵唯一約束、TTL 逾時釋放、Bearer Token 與 RBAC/IDOR 權限隔離。
- **模擬範圍**：金流付款結果由 `POST /api/v1/reservations/{id}/confirm` 模擬確認，不串接外部真實金流；身份驗證於 MVP 階段採環境變數 Token 對應表（正式環境可替換為 JWT/OAuth2 + 密碼雜湊）。
