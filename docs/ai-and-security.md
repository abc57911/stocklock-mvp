# AI 使用與資安紀錄（交付 C）

> **資安聲明**：本文件與專案程式碼均不包含任何真實個人資料、密碼、API 金鑰或未授權資料。所有示範 Token 僅為本機 `.env.example` 佔位值。

## 一、AI 協作與關鍵決策

### 既有作品與貢獻說明
- **來源**：本次專案為 **100% 從零開始全新設計與實作**（未使用任何既有商業專案或他人專案原始碼）。
- **本次個人貢獻**：
  - 定義產品題目（StockLock）、鎖定 MVP 範圍與核心流程取捨（保留防超賣、TTL 與冪等，刻意排除真實金流與前端商城）。
  - 審核與定案資料庫模型、SQLite 併發鎖策略、REST API 錯誤語意、資安威脅模型與階段性 Git 版控邊界。
  - 驗收每一項測試結果（自動化 `pytest` 與本機 `uvicorn` + `curl` 實測），確保宣稱功能皆有可重現證據。
- **AI 扮演角色**：
  - 協助拆解初試簡報需求並結構化整理為知識庫（`knowledge/`）。
  - 依定案規格快速產出 FastAPI 分層樣板、ORM 模型、服務邏輯、多執行緒併發測試與資安測試腳本。
  - 協助查詢台灣競品公開官網資訊，提供撰寫產品提案時查證依據。

---

### 代表性提示詞與判斷紀錄

#### 紀錄 1｜架構選型與 SQLite 高併發防超賣策略
- **需求與提示詞摘要**：
  要求設計一個零外部依賴（無需安裝 Redis 或外部 DB，面試官可直接啟動重現）的 FastAPI 後端，但同時必須在多執行緒併發搶購最後 1 件商品時保證「嚴格零超賣、零 500 錯誤」。
- **AI 產出摘要**：
  初始方向建議使用 SQLite + SQLAlchemy 2.0 搭配條件式 `UPDATE ... WHERE available_stock >= :qty` 並開啟 `WAL` 模式與 `busy_timeout`。
- **驗證方式與結果**：
  從 SQLite 交易鎖機制檢視發現：Python `sqlite3` 預設採延遲交易（`DEFERRED`），若兩個連線同時執行 `SELECT` 後再升級為寫鎖執行 `UPDATE`，SQLite 會**直接回傳 `SQLITE_BUSY` 死鎖而不會等待 `busy_timeout`**。
- **決策（修正並強化）與理由**：
  在 [database.py](../mvp/app/database.py) 明確設定 `dbapi_connection.isolation_level = None`，於 SQLAlchemy `begin` 事件一律發出 `BEGIN IMMEDIATE` 先取得保留寫鎖，再配合 [inventory.py](../mvp/app/services/inventory.py) 的條件式原子扣減 `UPDATE` 與 `ThreadPoolExecutor + Barrier` 實測（10 執行緒搶 1 件、20 執行緒搶 5 件），實測達成 100% 零超賣、零 `500` 錯誤。

#### 紀錄 2｜TTL 逾時釋放的時區一致性與 Pydantic 型別邊界漏洞
- **需求與提示詞摘要**：
  實作限時保留單的 Lazy Expiration（逾時自動標記 `EXPIRED` 並歸還庫存），同時要求所有請求輸入嚴格阻擋非法數值與未授權欄位（Mass Assignment）。
- **AI 產出摘要**：
  產生 ORM 模型使用標準 `DateTime(timezone=True)` 與 Pydantic v2 `int = Field(gt=0, le=100)` + `extra="forbid"`。
- **驗證方式與結果**：
  進行邊界檢查時發現兩個常見陷阱：
  1. SQLite 不原生保存時區資訊，SQLAlchemy 讀出的 `DateTime` 易成為 naive datetime，與 `datetime.now(timezone.utc)` 比較會拋出 `TypeError`。
  2. Pydantic v2 預設允許 JSON 布林值（如 `{"quantity": true}`）隱式轉型為整數 `1`，不符合嚴格數值輸入預期。
- **決策（修正）與理由**：
  1. 在 [models.py](../mvp/app/models.py) 實作自訂 `UTCDateTime(TypeDecorator)`，寫入統一轉 UTC naive、讀出統一補回 `timezone.utc`，確保 SQLite 字串時間比較與 Python 時間運算一致。
  2. 在 [schemas.py](../mvp/app/schemas.py) 加入 `_reject_bool` 前置驗證器拒絕布林值，並於 [test_security.py](../mvp/tests/test_security.py) 納入 `quantity: True` 與 `total_stock: True` 測試案例驗證回傳 `422`。

#### 紀錄 3｜資安底線檢查與 Git 版控邊界控管
- **需求與提示詞摘要**：
  完成 MVP 建置後準備進行階段性本地 Git commit，並希望程式碼庫乾淨、未來若推上公開 GitHub 交件亦無資安外洩風險。
- **AI 產出摘要**：
  列出工作區所有檔案並協助規劃首次階段性 commit，過程中曾將簡報原檔與應徵信草稿一併納入待評估清單，且先前未明訂 commit 粒度致使回應中建議「每份交付文件即 commit」。
- **驗證方式與結果**：
  透過 `git status --ignored -s` 與檔案審閱，發現工作區存在公司原檔 `ChristyLove_工程師初試簡報.pptx`、含聯絡窗口與個人資訊的 `application-email.md`，以及啟動時自動產生的本機空 `stocklock.db`。
- **決策（修正與拒絕部分建議）與理由**：
  1. 拒絕將原檔與應徵信納入版控，主動加入 `.gitignore` 並清除空 DB 檔，確保提交內容不含敏感或未授權原檔。
  2. 修正 commit 策略為「以完整階段為單位提交、避免瑣碎 commit」，保持 Git 歷史清晰可追溯。

---

### 必答三題

1. **AI 哪一次幫你省下最多時間？**
   - 在架構規格於 `architecture.md` 定案後，AI 一次協助產出 FastAPI 完整分層（`config` / `database` / `models` / `schemas` / `auth` / `errors` / `services` / `routers` / `seed.py`）以及涵蓋流程、多執行緒併發、資安的 15 項 `pytest` 測試框架，大幅縮短樣板程式與重複性測試撰寫時間，讓我能將精力集中在交易鎖、邊界驗證與產品取捨。
2. **哪一次產生錯誤、不安全或不適合的內容？**
   - 有三處具體修正案例：
     1. 實作 SQLite 併發測試前，若僅靠預設交易模式與 `busy_timeout`，在多執行緒讀寫升級時會直接觸發 `SQLITE_BUSY` 失敗（不適合高併發搶購場景）。
     2. 初始表單驗證未攔截 JSON 布林值轉整數（`quantity: true` 會被視為 `1`），且 SQLite `DateTime` 有時區 naive/aware 比較風險。
     3. 階段提交規劃時，AI 一度提出「每完成單一交付文件就 commit」的過度瑣碎作法，且未先自動排除公司簡報原檔與個人應徵信草稿。
3. **你如何發現並修正？**
   - 透過「**事前規格審核 ＋ 實測驗證（Verification Before Completion）**」機制發現並修正：
     - 針對併發：以 `ThreadPoolExecutor` + `threading.Barrier` 實際模擬 10 與 20 條執行緒同時起跑搶購，驗證導入 `BEGIN IMMEDIATE` + 條件原子 `UPDATE` 後 15 項測試全數通過。
     - 針對資安與輸入邊界：逐項對照簡報 Slide 7 撰寫 `test_security.py`（含布林值、負數、Mass Assignment、IDOR、SQLi、monkeypatch 500 錯誤不洩漏內部路徑），並以本機 `uvicorn` + `curl` 再次端到端實測確認。
     - 針對版控與機密：檢查 `git status --ignored -s`、將 `.env` 與簡報原檔列入 `.gitignore`、並於程式層確保零硬編碼 Token。

---

## 二、資訊安全風險與實測

以下 4 項風險皆對應 StockLock 後端實務場景，並已於 **2026-12-16** 完成自動化測試（`mvp/tests/test_security.py`）與本機 `uvicorn` + `curl` 實測驗證：

| # | 風險項目 | 影響說明 | 防護措施 | 驗證方式 | 實際結果（2026-12-16） |
| --- | --- | --- | --- | --- | --- |
| 1 | **越權存取（IDOR / RBAC）** | 惡意買家透過猜測保留單 ID 偷看、確認或取消他人訂單；非賣家建立商品或跨賣家窺探別家訂單 | 以環境變數載入 Bearer Token 並採 `hmac.compare_digest` 常數時間比對；Router 層強制 RBAC（`require_seller` / `require_buyer`）；Service 層強制檢查 `reservation.buyer_id == user.id` 或 `item.seller_id == user.id` | `tests/test_security.py` + `curl` 以 `demo-buyer-2-token` 存取買家 1 的保留單 | **通過**：跨買家 GET / confirm / cancel、跨賣家 GET 與跨角色操作皆回傳 `403 Forbidden`（`FORBIDDEN_RESOURCE` / `FORBIDDEN_ROLE`）；未帶或無效 Token 回傳 `401` |
| 2 | **輸入驗證與業務參數篡改（Mass Assignment）** | 攻擊者送出負數數量（意圖反向增加庫存）、超大數量、布林值或夾帶 `status: "CONFIRMED"`、`available_stock: 999` 繞過付款流程 | Pydantic v2 Schema 強制 `extra="forbid"`、數值範圍約束（`quantity: 1..100`、`price_cents > 0`）、前置驗證器拒絕布林值；價格與狀態僅由後端控制，資料庫層另加 `CheckConstraint` | `tests/test_security.py` + `curl` 送出 `{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}` | **通過**：回傳 `422 Unprocessable Entity`（`VALIDATION_ERROR`），明確回報 `greater_than` 與 `extra_forbidden`，資料未寫入 |
| 3 | **SQL Injection** | 惡意輸入於商品名稱、`Idempotency-Key` 或路徑參數嘗試注入 SQL 破壞資料表或繞過庫存檢查 | 全面使用 SQLAlchemy 2.0 ORM 參數化查詢，禁止字串拼接 SQL；路徑參數以 FastAPI 強型別 `Path(..., gt=0)` 驗證 | `tests/test_security.py::test_sql_injection_payloads_safely_handled` 送出 `' OR '1'='1`、`DROP TABLE` 與路徑注入 `1 OR 1=1` | **通過**：字串 payload 安全儲存為字面值，路徑注入回傳 `422`，資料表與庫存完好無外洩 |
| 4 | **錯誤回應洩漏內部資訊與機密管理** | 未捕捉例外暴露 Python traceback、SQL 語句或主機檔案路徑；或程式碼硬編碼金鑰導致外洩 | `app/errors.py` 註冊全域 Exception Handlers，500 例外僅記於伺服器 log 並回傳固定 JSON；程式碼內零預設 Token，`.env` 列入 `.gitignore` 僅提供 `.env.example` | `tests/test_security.py::test_unhandled_exception_does_not_leak_internals` 模擬拋出含路徑與 SQL 的 `RuntimeError` | **通過**：回傳 `500` `{"code":"INTERNAL_SERVER_ERROR","message":"系統發生內部錯誤，請稍後再試"}`，回應完全不含 `Traceback`、SQL 或檔案路徑 |

---

### 實測證據（可重現指令與實際輸出）

#### 1. 自動化測試輸出（含 6 項資安測試與 3 項併發防超賣測試）
```bash
cd mvp
.venv/bin/pytest -v
```
實際結果摘要（2026-12-16）：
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

#### 2. 本機 `uvicorn` + `curl` 資安實測輸出（2026-12-16）
```bash
# IDOR 測試：買家 2 嘗試存取買家 1 建立的保留單（id=1）
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/reservations/1 \
  -H "Authorization: Bearer demo-buyer-2-token"
```
實際輸出：
```json
{"code":"FORBIDDEN_RESOURCE","message":"無權限檢視其他買家的保留單"}
HTTP 403
```

```bash
# 輸入驗證與 Mass Assignment 測試：負數數量 + 嘗試偷渡 status 欄位
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-bad-input" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}'
```
實際輸出：
```json
{"code":"VALIDATION_ERROR","message":"請求參數驗證失敗","details":[{"loc":["body","quantity"],"msg":"Input should be greater than 0","type":"greater_than"},{"loc":["body","status"],"msg":"Extra inputs are not permitted","type":"extra_forbidden"}]}
HTTP 422
```
