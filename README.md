# StockLock — 社群開團限時庫存保留與防超賣 API（MVP）

> **一句話定位**：讓 LINE 團購主與限量手作／烘焙小賣家不需導入高月費商城，即可用「原子扣庫存＋限時保留單（TTL 自動釋放）」杜絕搶購超賣與棄單佔名額。  
> **技術棧**：Python 3.11+ · FastAPI · SQLAlchemy 2.0 · SQLite（WAL + `BEGIN IMMEDIATE`）· Pytest（零外部依賴，一鍵啟動重現）

---

## 評審 3 分鐘快速導覽

| 交付物 | 文件連結 | 建議先看重點 |
| --- | --- | --- |
| **A. 產品提案**（50%） | [docs/product-proposal.md](docs/product-proposal.md) | 事實 vs. 假設切分、台灣競品查證、MVP 範圍取捨、14 天驗證與 Pivot 計畫 |
| **B. MVP 與程式碼**（25%） | [mvp/README.md](mvp/README.md) | 分層架構導覽、SQLite 併發鎖策略、API 契約、一鍵啟動與 15 項自動化測試 |
| **C. AI 協作與資安**（25%） | [docs/ai-and-security.md](docs/ai-and-security.md) | 3 次實質抓錯修正紀錄、必答三題、4 項資安風險對照與 `pytest`／`curl` 實測 |
| **D. 成果展示與驗收** | [docs/demo-script.md](docs/demo-script.md) | **2 分鐘實機操作影片**（[MP4](docs/media/stocklock-demo.mp4)）、8 張實機截圖與 `curl` 驗收步驟 |

> 完整架構設計、操作指南與實測驗證紀錄亦整理於專案知識庫：[knowledge/README.md](knowledge/README.md)。

---

## 核心流程與實測成績（2026-12-16 驗證）

```mermaid
stateDiagram-v2
    [*] --> RESERVED: POST /api/v1/reservations (原子扣庫存 + Idempotency-Key)
    RESERVED --> CONFIRMED: POST /confirm (買家確認付款)
    RESERVED --> CANCELLED: POST /cancel (買家取消，立即歸還庫存)
    RESERVED --> EXPIRED: 超過 TTL (查詢或操作時 Lazy Expiration 歸還庫存)
    CONFIRMED --> [*]
    CANCELLED --> [*]
    EXPIRED --> [*]
```

| 驗證面向 | 實作機制 | 實測結果 |
| --- | --- | --- |
| **高併發防超賣** | SQLite `WAL` + `BEGIN IMMEDIATE` + 條件原子 `UPDATE` | 10 執行緒搶 1 件、20 執行緒搶 5 件：**零超賣、零 500** |
| **冪等防連點** | `Idempotency-Key` Header + `(buyer_id, key)` 唯一約束 | 同參數重送回 `200` 不重複扣庫存；異參數回 `409` |
| **逾時自動釋放** | Lazy Expiration + 自訂 `UTCDateTime` | 逾時自動轉 `EXPIRED` 並回補庫存；過期單禁確認（`409`） |
| **資安防護** | 環境變數 Token（`hmac.compare_digest`）、RBAC/IDOR、`extra="forbid"`、ORM 參數化、安全錯誤回應 | IDOR `403`、非法負數／欄位注入 `422`、SQLi 與 500 不洩漏內部路徑全數通過 |

---

## 快速啟動（30 秒重現）

```bash
cd mvp

# 1. 建立虛擬環境並安裝依賴（Python 3.11+）
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 複製本機開發用環境變數範本（僅含本機佔位 Token，.env 不入版控）
cp .env.example .env

# 3. 寫入展示用開團商品（冪等，可重複執行）
python seed.py

# 4. 啟動 FastAPI 服務
uvicorn app.main:app --reload
```

啟動成功（終端機顯示 `Application startup complete.`）後，請開啟以下入口：

- **Swagger UI（互動式測試介面）**：`http://127.0.0.1:8000/docs`
- **ReDoc API 文件**：`http://127.0.0.1:8000/redoc`
- **健康檢查**：`http://127.0.0.1:8000/health`
- **公開商品列表**：`http://127.0.0.1:8000/api/v1/items`

> **提示**：本專案為純後端 API，未定義根路徑 `GET /`（及 `/favicon.ico`）；直接開啟 `http://127.0.0.1:8000/` 回傳 `404 Not Found` 屬正常行為，請改開 `http://127.0.0.1:8000/docs`。測試結束請按 `Ctrl+C` 停止本機服務。

### 執行完整自動化測試

```bash
cd mvp
.venv/bin/pytest -v
```

實測結果（2026-12-16）：**15 passed, 0 failed**（含多執行緒併發防超賣、TTL 逾時釋放與 6 項資安防護驗證）。
