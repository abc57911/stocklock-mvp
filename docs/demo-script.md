# 成果展示與驗收腳本（交付 D：3～5 分鐘）

> 本文件提供完整的 3～5 分鐘成果展示節奏，以及面試官可直接在終端機或 Swagger UI（`http://127.0.0.1:8000/docs`）重現的正常、異常、併發與資安驗收步驟。

## 一、展示大綱（建議節奏：約 4 分 30 秒）

1. **0:00–0:45｜問題與產品定位**
   - 切入痛點：LINE 團購主與限量烘焙小賣家用 Google 表單或 `+1` 接單，開搶瞬間易超賣爆團、棄單長期佔用名額；而專業整單系統月費門檻過高。
   - 價值主張：**StockLock** 是極輕量的「限時庫存保留與防超賣 API」，只把限量扣庫存、冪等防連點、逾時自動釋放做到可靠，不綁定物流與金流。
2. **0:45–2:15｜核心流程實作展示（正常操作）**
   - 展示 `seed.py` 寫入 3 筆開團商品並啟動 FastAPI Swagger UI（`/docs`）。
   - 依序操作：`GET /api/v1/items` 查看初始庫存 → 買家帶 `Idempotency-Key` 建立保留單（`201`，庫存即時扣減）→ 買家確認付款（`200`，狀態轉 `CONFIRMED`）。
   - 補充展示 `TTL 5 秒` 測試商品逾時後查詢庫存自動回補，且過期保留單無法確認付款（`409 RESERVATION_EXPIRED`）。
3. **2:15–3:20｜異常、併發與資安防護展示**
   - **冪等重播**：同 `Idempotency-Key` 重送回傳 `200` 且庫存不重複扣減。
   - **資安防護**：買家 2 越權查買家 1 保留單回傳 `403`（IDOR）；送出負數數量與未授權 `status` 欄位回傳 `422`（輸入驗證＋防 Mass Assignment）。
   - **併發壓測**：執行 `.venv/bin/pytest -v`，展示 10 執行緒搶 1 件、20 執行緒搶 5 件全數通過、零超賣、零 500。
4. **3:20–4:15｜最有價值的設計與取捨**
   - 架構分層清晰（`routers` → `services` → `models` / `schemas` / `auth` / `errors`），便於測試與替換底層資料庫。
   - SQLite `WAL` + `BEGIN IMMEDIATE` + 條件原子 `UPDATE` 雙重防護，避開 SQLite 讀鎖升級死鎖陷阱；自訂 `UTCDateTime` 解決 SQLite 時區比較問題。
   - 分享 AI 協作中的真實把關（防布林隱式轉整數、版控排除原檔與私密草稿）。
5. **4:15–4:45｜現有限制與下一步**
   - 誠實說明金流確認與靜態 Token 屬 MVP 模擬範圍；下一步依 14 天真實開團驗證結果，再決定補齊極簡下單頁、PostgreSQL + 背景 Worker 或 LINE 通知 Webhook。

---

## 二、MVP 驗收步驟（可完整重現）

### 環境準備（前置條件）
```bash
cd mvp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python seed.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
另開一個終端機視窗執行下方驗收指令（或開啟瀏覽器至 `http://127.0.0.1:8000/docs` 透過 Swagger UI 操作）。

---

### 驗收 1｜正常操作：查詢商品 → 建立保留單 → 冪等重播 → 確認付款

- **操作步驟**：
```bash
# 1. 健康檢查與查詢初始商品（item_id=1 初始 available_stock=5）
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/health
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/items

# 2. 買家 1 建立限時保留單（扣減 2 件）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-key-001" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": 2}'

# 3. 同買家以相同 Idempotency-Key 重送（防連點重複扣庫存）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-key-001" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": 2}'

# 4. 買家 1 模擬確認付款（轉為 CONFIRMED）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations/1/confirm \
  -H "Authorization: Bearer demo-buyer-1-token"
```

- **預期結果**：
  1. `/health` 回傳 `200` `{"status":"ok"}`；`/api/v1/items` 回傳 3 筆範例商品。
  2. 第一次建立保留單回傳 `201`，狀態為 `RESERVED`，商品剩餘庫存由 `5` 扣減為 `3`。
  3. 相同 `Idempotency-Key` 重送回傳 `200` 與同一筆保留單 `id=1`，庫存維持 `3` 不重複扣減。
  4. 確認付款回傳 `200`，保留單狀態更新為 `CONFIRMED`。

- **實際結果（2026-12-16 實測輸出）**：
  - `GET /health` → `{"status":"ok"}`（`HTTP 200`）
  - `POST /api/v1/reservations`（首次）→ `{"id":1,"item_id":1,"buyer_id":"buyer_1","quantity":2,"status":"RESERVED","idempotency_key":"smoke-key-001",...}`（`HTTP 201`）
  - `POST /api/v1/reservations`（重播）→ 回傳相同 `id=1`（`HTTP 200`）
  - `POST /api/v1/reservations/1/confirm` → `{"id":1,...,"status":"CONFIRMED",...}`（`HTTP 200`）

---

### 驗收 2｜異常與資安操作：越權存取（IDOR）與參數篡改

- **情境 A（越權存取 IDOR）**：買家 2 嘗試查詢買家 1 的保留單（`id=1`）。
```bash
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/reservations/1 \
  -H "Authorization: Bearer demo-buyer-2-token"
```
- **預期結果**：回傳 `403 Forbidden`（`FORBIDDEN_RESOURCE`），不洩漏他人訂單資料。
- **實際結果（2026-12-16 實測輸出）**：
```json
{"code":"FORBIDDEN_RESOURCE","message":"無權限檢視其他買家的保留單"}
HTTP 403
```

- **情境 B（非法數值與 Mass Assignment 注入）**：送出負數數量並嘗試於請求內強制寫入 `status: "CONFIRMED"`。
```bash
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-bad-input" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}'
```
- **預期結果**：回傳 `422 Unprocessable Entity`（`VALIDATION_ERROR`），明確拒絕非法數值與未授權欄位。
- **實際結果（2026-12-16 實測輸出）**：
```json
{"code":"VALIDATION_ERROR","message":"請求參數驗證失敗","details":[{"loc":["body","quantity"],"msg":"Input should be greater than 0","type":"greater_than"},{"loc":["body","status"],"msg":"Extra inputs are not permitted","type":"extra_forbidden"}]}
HTTP 422
```

---

### 驗收 3｜自動化併發防超賣與 TTL 釋放驗證

```bash
cd mvp
.venv/bin/pytest -v
```
- **實際結果（2026-12-16）**：**15 passed in 2.64s**（涵蓋 10 執行緒搶 1 件、20 執行緒搶 5 件、6 執行緒同冪等鍵連點、TTL 1 秒逾時釋放、IDOR／RBAC／SQLi／500 錯誤不洩漏內部資訊）。

---

## 三、真實實作 vs. 模擬範圍與限制

- **真實可用**：
  - 完整的 FastAPI REST API 與自動生成 OpenAPI / Swagger UI 文件。
  - SQLite WAL + `BEGIN IMMEDIATE` + 條件原子扣減（多執行緒併發實測零超賣）。
  - 資料庫複合唯一鍵冪等保護（`(buyer_id, idempotency_key)`）與參數衝突偵測。
  - 保留單 TTL 逾時自動釋放（Lazy Expiration）與狀態機保護。
  - Bearer Token 驗證（`hmac.compare_digest`）、RBAC 角色隔離、IDOR 擁有者檢查、Pydantic v2 嚴格驗證與全域安全 JSON 錯誤處理。
- **模擬範圍**：
  - **金流確認**：由 `POST /api/v1/reservations/{id}/confirm` 模擬買家完成付款，未串接綠界／藍新等第三方真實金流。
  - **身份認證**：MVP 階段由環境變數對應表載入賣家／買家 Token，未建置完整帳號註冊、登入與密碼重設流程。
- **下一步要補足的限制**：
  1. **資料與擴展**：正式上線時將 SQLite 切換為 PostgreSQL（`SELECT ... FOR UPDATE` 或維持條件原子 `UPDATE`），並將 Lazy Expiration 擴充為背景排程 Worker 或 Redis TTL 事件通知，以支援多實例水平擴展與即時通知候補買家。
  2. **認證與稽核**：導入 JWT／OAuth2、密碼雜湊（Argon2/bcrypt）與操作稽核日誌。
  3. **產品介面**：依 14 天驗證計畫結果，補齊手機版一頁式下單頁與 LINE Webhook 通知。
