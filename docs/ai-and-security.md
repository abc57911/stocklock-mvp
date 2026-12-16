# AI 使用與資安紀錄（交付 C）

> **核心摘要**：本專案為 **100% 從零設計實作**；開發過程以「先定規格 → AI 加速產出 → 實測抓錯修正」為原則，留存 **3 次實質工程修正紀錄**，並完成 **4 項後端資安風險**的自動化與 `curl` 實測驗證（零真實個資／金鑰入版控）。

---

## 一、AI 協作與關鍵工程決策

### 來源與分工說明

| 面向 | 說明 |
| --- | --- |
| **作品來源** | **100% 從零開始全新設計與實作**，未使用任何既有商業或第三方成品原始碼。 |
| **個人主導貢獻** | 產品題目定位與 MVP 砍功能取捨、資料模型與 SQLite 併發鎖策略定案、REST 錯誤語意與資安威脅模型審核、版控衛生與全項實測驗收。 |
| **AI 輔助角色** | 簡報拆解與知識庫整理、依定案規格生成 FastAPI 分層樣板與測試骨架、競品官網查證輔助、自動化展示影片腳本撰寫。 |

---

### 代表性提示詞與判斷紀錄（3 段真實修正）

#### 紀錄 1｜SQLite 高併發防超賣：修補預設延遲鎖死鎖盲點
- **需求目標**：零外部依賴（免安裝 Redis／外部 DB）即可啟動，同時在多執行緒搶購最後 1 件時保證「零超賣、零 500」。
- **AI 初版方向**：SQLite 啟用 `WAL` + `busy_timeout`，搭配條件式 `UPDATE ... WHERE available_stock >= :qty`。
- **發現與驗證**：檢視 Python `sqlite3` 交易行為發現，預設 `DEFERRED` 交易在雙連線同時 `SELECT` 後升級寫鎖時，會**立即回傳 `SQLITE_BUSY` 而不等待 `busy_timeout`**。
- **修正決策**：於 [database.py](../mvp/app/database.py) 關閉隱式交易（`isolation_level = None`）並在 `begin` 事件統一發出 `BEGIN IMMEDIATE`，搭配 [inventory.py](../mvp/app/services/inventory.py) 條件原子扣減；以 `ThreadPoolExecutor + Barrier` 實測（10 執行緒搶 1 件、20 執行緒搶 5 件）達成 **100% 零超賣、零 500**。

#### 紀錄 2｜TTL 時區一致性與 Pydantic 型別邊界漏洞
- **需求目標**：實作逾時自動釋放（Lazy Expiration），並嚴格阻擋非法數值與 Mass Assignment 欄位注入。
- **AI 初版方向**：ORM 採標準 `DateTime(timezone=True)`；Pydantic Schema 採 `int = Field(gt=0, le=100)` + `extra="forbid"`。
- **發現與驗證**：
  1. SQLite 不原生儲存時區，讀回易成 naive `datetime`，與 `datetime.now(timezone.utc)` 比較會引發 `TypeError`。
  2. Pydantic v2 預設允許 JSON `{"quantity": true}` 隱式轉為整數 `1`。
- **修正決策**：於 [models.py](../mvp/app/models.py) 實作 `UTCDateTime(TypeDecorator)` 統一 UTC 讀寫；於 [schemas.py](../mvp/app/schemas.py) 新增 `_reject_bool` 驗證器明確拒收布林值，並於 [test_security.py](../mvp/tests/test_security.py) 納入試驗確認回傳 `422`。

#### 紀錄 3｜認證機密管理、時序攻擊與錯誤資訊洩漏防護
- **需求目標**：設計 MVP 的 Bearer Token 認證與全域錯誤處理，要求無硬編碼機密、抵禦基礎時序攻擊與越權（IDOR），且異常時絕不外洩內部系統資訊。
- **AI 初版盲點**：為求本機 demo 便利，常見初版做法易於設定檔寫入預設測試 Token、以一般字串 `==` 或 dict lookup 比對 Token；且 FastAPI 預設 `RequestValidationError` 會將原始請求 `input` 原樣回顯，未捕捉例外亦可能暴露堆疊追蹤或 SQL 細節。
- **發現與驗證**：對照 OWASP API Security 常見風險與簡報 Slide 7 資安底線逐項檢核，確認需同時消除硬編碼憑證、Token 比較時間差與錯誤回應敏感資訊回顯。
- **修正決策**：
  1. [config.py](../mvp/app/config.py) 預設 Token 皆為空字串，強制由環境變數或 `.env` 注入（僅提供 `.env.example` 佔位值）；[auth.py](../mvp/app/auth.py) 改以 `hmac.compare_digest` 執行常數時間比對。
  2. [errors.py](../mvp/app/errors.py) 註冊全域例外處理器：驗證失敗（`422`）僅保留 `loc / msg / type` 並剝除原始 `input` 回顯；未捕捉例外（`500`）僅寫入伺服器 log，對外統一回傳固定 JSON。
  3. 於 [test_security.py](../mvp/tests/test_security.py) 以 monkeypatch 拋出含主機路徑與 SQL 的 `RuntimeError`，驗證回應僅含 `INTERNAL_SERVER_ERROR` 且不含任何 `Traceback`、路徑或 SQL。

---

### 必答三題

1. **AI 哪一次幫你省下最多時間？**
   - 在 `architecture.md` 定案後，AI 一次依分層規格產出 FastAPI 全模組（`routers` / `services` / `models` / `schemas` / `auth` / `errors` / `seed.py`）與 15 項測試框架，大幅省下樣板與測試前置工時，讓我能專注於交易鎖、邊界驗證與產品取捨。
2. **哪一次產生錯誤、不安全或不適合的內容？**
   - 包含三處：(1) SQLite 預設延遲鎖在併發升級寫鎖時會直接報 `SQLITE_BUSY`；(2) 未攔截 JSON 布林轉整數與 SQLite 時區比較陷阱；(3) 認證與錯誤處理若採預設實作，易產生硬編碼預設 Token、非定時字串比對，以及 422 原始輸入回顯或 500 內部堆疊外洩風險。
3. **你如何發現並修正？**
   - 採「**規格預審 ＋ 實測驗證（Verification Before Completion）**」：以 `ThreadPoolExecutor + Barrier` 真實壓測併發鎖；對照 Slide 7 與 OWASP 風險清單撰寫 `test_security.py`（涵蓋 IDOR、RBAC、布林／Mass Assignment、SQLi 與 500 故障注入）並以 `uvicorn` + `curl` 實打確認全部攔截生效。

---

## 二、資訊安全風險對照與實測（2026-12-16 驗證）

| # | 風險項目 | 潛在影響 | 防護措施 | 驗證方式與實測結果 |
| --- | --- | --- | --- | --- |
| **1** | **越權存取（IDOR / RBAC）** | 猜測保留單 ID 偷看或竄改他人訂單；買家冒充賣家建商品 | 環境變數載入 Token + `hmac.compare_digest` 比對；Router 強制 RBAC；Service 層強制比對 `buyer_id`／`seller_id` | `test_security.py` + `curl` 實測：跨買家 GET/confirm/cancel、跨賣家與跨角色一律回 **`403`**（[截圖](media/07-security-idor-403.png)）；未認證回 **`401`** |
| **2** | **輸入驗證與 Mass Assignment** | 負數數量反向加庫存、布林轉整數、夾帶 `status: "CONFIRMED"` 繞過付款 | Pydantic v2 `extra="forbid"`、數值邊界（`quantity: 1..100`）、拒收布林；DB 層加 `CheckConstraint` | `test_security.py` + `curl` 送出 `quantity:-5` 與 `status:"CONFIRMED"`：回 **`422 VALIDATION_ERROR`**（[截圖](media/05-security-validation-422.png)） |
| **3** | **SQL Injection** | 透過名稱、Header 或路徑注入 SQL 破壞資料表或繞過庫存檢查 | 全面使用 SQLAlchemy 2.0 ORM 參數化查詢；路徑採 `Path(..., gt=0)` 強型別驗證 | 送出 `' OR '1'='1`、`DROP TABLE` 與路徑 `1 OR 1=1`：安全字面儲存／路徑回 **`422`**，資料表與庫存完好 |
| **4** | **錯誤回應洩漏與機密外洩** | 未捕捉例外外洩 traceback、SQL 或主機路徑；金鑰寫死於程式碼 | `app/errors.py` 全域安全 JSON Handler，500 僅寫伺服器 log；零硬編碼 Token、`.env` 列入 `.gitignore` | monkeypatch 拋出含敏感路徑與 SQL 的 `RuntimeError`：回 **`500`** 固定 JSON，零內部資訊外洩 |

---

### 可重現實測證據

#### 1. `curl` 資安實測（IDOR `403` 與 Mass Assignment `422`）

```bash
# 情境 A（IDOR）：買家 2 嘗試檢視買家 1 的保留單 #1
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/reservations/1 \
  -H "Authorization: Bearer demo-buyer-2-token"
# 實際輸出：
# {"code":"FORBIDDEN_RESOURCE","message":"無權限檢視其他買家的保留單"}
# HTTP 403

# 情境 B（非法負數 + 欄位注入）：嘗試以負數與偷渡 status 欄位建立保留單
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-bad-input" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}'
# 實際輸出：
# {"code":"VALIDATION_ERROR","message":"請求參數驗證失敗","details":[{"loc":["body","quantity"],"msg":"Input should be greater than 0","type":"greater_than"},{"loc":["body","status"],"msg":"Extra inputs are not permitted","type":"extra_forbidden"}]}
# HTTP 422
```

#### 2. 自動化測試完整紀錄（`cd mvp && .venv/bin/pytest -v` → **15 passed**）

<details>
<summary>點擊展開 15 項自動化測試完整輸出（流程 6 項 · 多執行緒併發 3 項 · 資安 6 項）</summary>

```text
tests/test_concurrency.py::test_concurrent_grab_last_single_item_no_oversell PASSED [  6%]
tests/test_concurrency.py::test_concurrent_grab_limited_stock_high_contention PASSED [ 13%]
tests/test_concurrency.py::test_concurrent_same_idempotency_key_deducts_once PASSED [ 20%]
tests/test_flow.py::test_health_check PASSED                                        [ 26%]
tests/test_flow.py::test_full_reservation_and_confirm_flow PASSED                   [ 33%]
tests/test_flow.py::test_cancel_reservation_restores_stock PASSED                   [ 40%]
tests/test_flow.py::test_idempotency_replay_and_conflict PASSED                     [ 46%]
tests/test_flow.py::test_ttl_lazy_expiration_restores_stock_and_blocks_confirm PASSED [ 53%]
tests/test_flow.py::test_not_found_resources PASSED                                 [ 60%]
tests/test_security.py::test_authentication_required_and_invalid_token PASSED       [ 66%]
tests/test_security.py::test_rbac_role_isolation PASSED                             [ 73%]
tests/test_security.py::test_idor_cross_buyer_and_cross_seller_forbidden PASSED     [ 80%]
tests/test_security.py::test_input_validation_and_mass_assignment_blocked PASSED    [ 86%]
tests/test_security.py::test_sql_injection_payloads_safely_handled PASSED           [ 93%]
tests/test_security.py::test_unhandled_exception_does_not_leak_internals PASSED     [100%]

15 passed in 2.64s
```

</details>
