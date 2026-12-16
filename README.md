# StockLock — 限時庫存保留與防超賣後端 API（MVP）

針對台灣社群團購主與限量手作／烘焙小賣家打造的 **限時庫存保留（TTL）與高併發防超賣後端 API**，採用 **Python / FastAPI + SQLAlchemy 2.0 + SQLite（WAL 模式）** 實作，零外部依賴即可一鍵啟動與驗證。

---

## 核心亮點
- **併發零超賣**：SQLite 啟用 `WAL` + `busy_timeout` + `BEGIN IMMEDIATE` 寫鎖，搭配條件式原子扣減 `UPDATE items SET available_stock = available_stock - :qty WHERE id = :id AND available_stock >= :qty`，多執行緒搶購實測零超賣、零 `500` 錯誤。
- **冪等防重複下單**：`POST /api/v1/reservations` 強制要求 `Idempotency-Key` Header 與 `(buyer_id, idempotency_key)` 複合唯一約束；同參數重送回傳 `200` 不重複扣庫存，異參數回傳 `409`。
- **逾時自動釋放（Lazy Expiration）**：查詢商品或操作保留單前，自動將逾時未付款的保留單標記為 `EXPIRED` 並歸還 `available_stock`，過期單禁止確認付款（`409 RESERVATION_EXPIRED`）。
- **資安防護到位**：環境變數載入 Bearer Token（`hmac.compare_digest` 常數時間比對）、RBAC 與資源擁有者隔離（防 IDOR）、Pydantic v2 `extra="forbid"` 防欄位注入與布林轉整數、ORM 參數化防 SQLi、全域安全 JSON 錯誤處理。

---

## 四項交付物導覽

| 交付物 | 檔案 | 說明 |
| --- | --- | --- |
| **A. 產品提案（1～2 頁）** | [docs/product-proposal.md](docs/product-proposal.md) | 完整回應 Q1～Q5、台灣競品查證對照、嚴格區分「觀察事實」與「未驗證假設」、14 天驗證計畫與 Pivot 策略 |
| **B. MVP 與程式碼** | [mvp/README.md](mvp/README.md) | FastAPI 分層後端（`mvp/app/`）、冪等測試資料（`mvp/seed.py`）、15 項自動化測試（`mvp/tests/`） |
| **C. AI 使用與資安紀錄** | [docs/ai-and-security.md](docs/ai-and-security.md) | 3 段真實工程決策與修正紀錄、必答三題、4 項資安風險對照表與可重現 `pytest`／`curl` 實測輸出 |
| **D. 成果展示與驗收腳本** | [docs/demo-script.md](docs/demo-script.md) | 實機操作影片（[stocklock-demo.mp4](docs/media/stocklock-demo.mp4)）、8 張逐步截圖、展示節奏、可重現驗收步驟與模擬邊界說明 |

> 專案架構、驗證紀錄與操作指南索引見 [knowledge/README.md](knowledge/README.md)。

---

## 快速啟動與自動化測試

```bash
cd mvp

# 1. 建立虛擬環境並安裝依賴（Python 3.11+）
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 複製本機開發用環境變數範本（僅含本機佔位 Token，.env 不入版控）
cp .env.example .env

# 3. 寫入展示用開團商品（冪等）
python seed.py

# 4. 啟動 FastAPI 服務
uvicorn app.main:app --reload
```

啟動成功（終端機顯示 `Application startup complete.`）後，請透過以下入口檢視與測試 API：

- **Swagger UI（互動式測試介面）**：`http://127.0.0.1:8000/docs`
- **ReDoc API 文件**：`http://127.0.0.1:8000/redoc`
- **健康檢查**：`http://127.0.0.1:8000/health`
- **公開商品列表**：`http://127.0.0.1:8000/api/v1/items`

> **注意**：本專案為純後端 API，未定義根路徑 `GET /`（及 `/favicon.ico`）；直接開啟 `http://127.0.0.1:8000/` 回傳 `404 Not Found` 屬正常行為，請改開 `http://127.0.0.1:8000/docs`。測試完成後可於終端機按 `Ctrl+C` 停止本機服務。

執行完整自動化測試（正常流程、冪等、TTL 逾時釋放、多執行緒併發防超賣、資安防護）：

```bash
cd mvp
.venv/bin/pytest -v
```

- 實測結果（2026-12-16）：**15 passed**（零超賣、零 500、所有 IDOR／RBAC／Mass Assignment／SQLi／安全錯誤回應測試全數通過）。
