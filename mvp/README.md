# StockLock MVP — Python / FastAPI 後端（交付 B）

針對社群開團／代購場景的 **限時庫存保留與高併發防超賣後端 API**。採 **FastAPI + SQLAlchemy 2.0 + SQLite（WAL）** 分層實作，不需安裝外部資料庫或 Redis，30 秒即可於本機完整啟動並跑通所有自動化測試。

---

## 一、關鍵工程設計（為何這樣做）

1. **雙重併發防超賣（避開 SQLite 升級鎖死鎖）**：
   - Python `sqlite3` 預設採 `DEFERRED` 交易，多執行緒同時 `SELECT` 後再 `UPDATE` 會立即觸發 `SQLITE_BUSY` 死鎖而不等待 `busy_timeout`。
   - [app/database.py](app/database.py) 關閉隱式交易（`isolation_level = None`）並於交易起點統一發出 `BEGIN IMMEDIATE` 先取得保留寫鎖，再配合 [app/services/inventory.py](app/services/inventory.py) 執行條件原子扣減 `UPDATE items SET available_stock = available_stock - :qty WHERE id = :id AND available_stock >= :qty`，同時兼容未來無痛遷移至 PostgreSQL。
2. **逾時釋放與時區一致（Lazy Expiration + `UTCDateTime`）**：
   - 查詢商品或操作保留單前，自動將逾時之 `RESERVED` 保留單轉為 `EXPIRED` 並歸還庫存；[app/models.py](app/models.py) 以自訂 `UTCDateTime` 解決 SQLite 不原生保存時區所導致的 naive/aware 比較錯誤。
3. **冪等性與縱深資安防禦**：
   - `(buyer_id, idempotency_key)` 資料庫複合唯一鍵防止連點重複扣庫存；[app/auth.py](app/auth.py) 以環境變數載入 Token 並採 `hmac.compare_digest` 比對；[app/schemas.py](app/schemas.py) 強制 `extra="forbid"` 並拒絕布林值隱式轉整數；[app/errors.py](app/errors.py) 統一回傳安全 JSON 錯誤碼，不外洩 traceback 或檔案路徑。

---

## 二、分層目錄與程式碼導覽

| 層級／模組 | 路徑 | 職責 |
| --- | --- | --- |
| 應用程式入口 | [app/main.py](app/main.py) | App Factory（`create_app`）、Lifespan 與 `GET /health` |
| 設定與資料庫 | [app/config.py](app/config.py)、[app/database.py](app/database.py) | `pydantic-settings` 環境變數載入、SQLite WAL / `BEGIN IMMEDIATE` |
| 模型與驗證 | [app/models.py](app/models.py)、[app/schemas.py](app/schemas.py) | `Item`／`Reservation` ORM、CheckConstraint、Pydantic v2 嚴格 Schema |
| 認證與錯誤處理 | [app/auth.py](app/auth.py)、[app/errors.py](app/errors.py) | Bearer Token 驗證、RBAC 角色守門、全域安全 JSON 例外處理 |
| 核心業務服務 | [app/services/inventory.py](app/services/inventory.py) | 原子扣庫存、Lazy Expiration、冪等判斷、狀態機與 IDOR 擁有者隔離 |
| REST 路由層 | [app/routers/items.py](app/routers/items.py)、[app/routers/reservations.py](app/routers/reservations.py) | `/api/v1/items` 與 `/api/v1/reservations` 端點契約 |
| 測試資料與測試 | [seed.py](seed.py)、[tests/](tests/) | 冪等展示資料腳本與 15 項流程／併發／資安 `pytest` 測試 |

---

## 三、快速啟動與本機驗證

### 環境需求
- Python 3.11+（本機實測環境：Python 3.14.2）

### 啟動步驟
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

啟動成功（終端機顯示 `Application startup complete.`）後，請開啟以下入口：

- **Swagger UI（互動式測試介面）**：`http://127.0.0.1:8000/docs`
- **ReDoc API 文件**：`http://127.0.0.1:8000/redoc`
- **健康檢查**：`http://127.0.0.1:8000/health`
- **公開商品列表**：`http://127.0.0.1:8000/api/v1/items`

> **注意**：本專案為純後端 API，未註冊根路徑 `GET /`（及 `/favicon.ico`），直接開啟 `http://127.0.0.1:8000/` 回傳 `404 Not Found` 屬正常行為。測試結束請按 `Ctrl+C` 停止本機服務。

### Swagger UI 測試用 Token 速查（來自 `.env.example`，僅供本機測試）

| 角色 | User ID | Bearer Token（點擊 Swagger 右上角 `Authorize` 輸入） |
| --- | --- | --- |
| 賣家 1 | `seller_1` | `demo-seller-1-token` |
| 賣家 2 | `seller_2` | `demo-seller-2-token` |
| 買家 1 | `buyer_1` | `demo-buyer-1-token` |
| 買家 2 | `buyer_2` | `demo-buyer-2-token` |

---

## 四、自動化測試（15 項全數通過）

```bash
cd mvp
.venv/bin/pytest -v
```

| 測試檔案 | 測試數量 | 驗證重點 |
| --- | --- | --- |
| [tests/test_flow.py](tests/test_flow.py) | 6 項 | 健康檢查、商品與保留單完整生命週期、取消歸還庫存、冪等重播／衝突、TTL 1 秒逾時釋放與 404 |
| [tests/test_concurrency.py](tests/test_concurrency.py) | 3 項 | 10 執行緒搶最後 1 件、20 執行緒搶 5 件、同買家 6 執行緒同 `Idempotency-Key` 連點（零超賣、零 500） |
| [tests/test_security.py](tests/test_security.py) | 6 項 | 未認證／無效 Token（`401`）、RBAC（`403`）、跨買家／跨賣家 IDOR（`403`）、負數／布林／欄位注入（`422`）、SQLi 與 500 不洩漏內部路徑 |

---

## 五、API 端點契約總覽

| Method | Path | 權限 | 功能與關鍵回應碼 |
| --- | --- | --- | --- |
| `GET` | `/health` | 公開 | 健康檢查（`200`） |
| `POST` | `/api/v1/items` | 賣家 | 建立開團商品與初始庫存（`201` / 驗證失敗 `422` / 非賣家 `403`） |
| `GET` | `/api/v1/items` | 公開 | 查詢商品列表與即時可用庫存（`200`） |
| `GET` | `/api/v1/items/{item_id}` | 公開 | 查詢單一商品與即時可用庫存（`200` / `404`） |
| `POST` | `/api/v1/reservations` | 買家 | 建立限時保留單，須帶 `Idempotency-Key`（新建 `201` / 冪等重播 `200` / 缺鍵 `400` / 庫存不足或參數衝突 `409`） |
| `GET` | `/api/v1/reservations/{id}` | 買家本人或商品賣家 | 查詢保留單狀態（`200` / 越權 `403` / 不存在 `404`） |
| `POST` | `/api/v1/reservations/{id}/confirm` | 買家本人 | 模擬確認付款轉 `CONFIRMED`（`200` / 已過期或已取消 `409` / 越權 `403`） |
| `POST` | `/api/v1/reservations/{id}/cancel` | 買家本人 | 取消保留單並立即歸還庫存（`200` / 非 `RESERVED` `409` / 越權 `403`） |

---

## 六、已知限制與模擬邊界

| 類別 | 說明 |
| --- | --- |
| **真實運作** | SQLite WAL 交易隔離、條件原子扣減、冪等複合唯一約束、TTL 逾時自動釋放、Bearer Token 與 RBAC／IDOR 隔離、Pydantic v2 嚴格驗證。 |
| **MVP 模擬範圍** | 金流確認由 `POST /api/v1/reservations/{id}/confirm` 模擬（未串接外部真實金流）；身份認證由環境變數對應表載入（正式上線可替換為 JWT／OAuth2 與密碼雜湊）。 |
