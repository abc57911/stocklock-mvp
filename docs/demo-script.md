# 成果展示與驗收腳本（交付 D）

> 本文件提供 **自動化實機操作影片**、**8 張逐步實機截圖**、**3～5 分鐘口頭展示節奏**，以及評審可於終端機或 Swagger UI（`http://127.0.0.1:8000/docs`）直接重現的完整驗收步驟。

## 一、自動化實機操作影片

- **影片檔案**：[stocklock-demo.mp4](media/stocklock-demo.mp4)（約 2 分 00 秒｜1280×800 H.264 MP4｜約 4.1 MB）
- **影片涵蓋內容**：由本機真實啟動之 FastAPI + SQLite（WAL）環境，搭配 Playwright 以極簡步驟轉場卡、擬真滑鼠移動、點擊波紋、橘金色聚光聚焦框與逐字輸入動畫逐步驅動 Swagger UI（`/docs`），實測完整正常流程（查詢商品 → 買家授權 → 建立保留單 `201` → 冪等重播 `200` → 確認付款 `200 CONFIRMED`）、兩項資安攔截（非法負數＋Mass Assignment `422`、IDOR 跨買家越權 `403`），以及最後展示真實 `pytest -v` 15 passed 測試結果。

> 提示：於 GitHub 網頁點開 [stocklock-demo.mp4](media/stocklock-demo.mp4) 後，可點擊右上角 **Download / View raw** 檢視或播放完整影片；下方亦附上同批次實機操作截圖可直接線上瀏覽。

---

## 二、實機操作截圖導覽（全流程可視化）

### 1. OpenAPI / Swagger UI 總覽
FastAPI 自動生成 API 文件，清楚呈現商品、保留單與系統健康檢查端點與 Bearer 驗證鎖頭。

![Swagger UI 總覽](media/01-swagger-overview.png)

### 2. 公開查詢開團商品列表（`GET /api/v1/items` → `200 OK`）
查詢前自動觸發逾時釋放；由 `seed.py` 寫入的 3 筆開團商品即時呈現，`item_id=1` 初始 `available_stock = 5`。

![查詢開團商品列表](media/02-list-items.png)

### 3. 買家 1 建立限時保留單（`POST /api/v1/reservations` → `201 Created`）
帶入 `Authorization: Bearer demo-buyer-1-token` 與 `Idempotency-Key: demo-order-001` 原子扣減 2 件，回傳 `status: "RESERVED"` 與 15 分鐘 `expires_at`。

![建立限時保留單 201](media/03-create-reservation-201.png)

### 4. 冪等防重複下單（相同 `Idempotency-Key` 重送 → `200 OK`）
重送相同請求與冪等鍵時，回傳既有保留單 `id=1`（狀態碼改為 `200`），不重複扣減庫存。

![冪等重播 200](media/04-idempotency-replay-200.png)

### 5. 資安實測 A：負數數量與 Mass Assignment 注入攔截（→ `422`）
送出 `{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}`，Pydantic v2（`extra="forbid"`）即時攔截並回傳標準 JSON 錯誤碼 `VALIDATION_ERROR`（`greater_than` 與 `extra_forbidden`）。

![輸入驗證與 Mass Assignment 422](media/05-security-validation-422.png)

### 6. 買家 1 確認付款（`POST /api/v1/reservations/1/confirm` → `200 CONFIRMED`）
買家本人模擬付款完成，狀態由 `RESERVED` 原子更新為 `CONFIRMED`。

![確認付款 200 CONFIRMED](media/06-confirm-reservation-200.png)

### 7. 資安實測 B：IDOR 跨買家越權存取阻擋（→ `403 Forbidden`）
切換為買家 2（`demo-buyer-2-token`）嘗試查詢買家 1 的保留單 `#1`，Service 層強制比對擁有者並回傳 `403 FORBIDDEN_RESOURCE`。

![IDOR 越權存取 403](media/07-security-idor-403.png)

### 8. 自動化測試實測結果（`.venv/bin/pytest -v` → `15 passed`）
涵蓋多執行緒併發防超賣（10 執行緒搶 1 件、20 執行緒搶 5 件、6 執行緒同冪等鍵連點）、TTL 逾時釋放與 6 項資安防護測試全數通過。

![pytest 15 passed 實測畫面](media/08-pytest-results.png)

---

## 三、口頭展示大綱（建議節奏：3～5 分鐘）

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

## 四、MVP 驗收步驟（命令列可完整重現）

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

### 驗收 1｜正常操作：查詢商品 → 建立保留單 → 冪等重播 → 確認付款
```bash
# 1. 健康檢查與查詢初始商品（item_id=1 初始 available_stock=5）
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/health
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/items

# 2. 買家 1 建立限時保留單（扣減 2 件 -> HTTP 201）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-key-001" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": 2}'

# 3. 同買家以相同 Idempotency-Key 重送（防連點 -> HTTP 200，不重複扣庫存）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-key-001" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": 2}'

# 4. 買家 1 模擬確認付款（轉為 CONFIRMED -> HTTP 200）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations/1/confirm \
  -H "Authorization: Bearer demo-buyer-1-token"
```

### 驗收 2｜異常與資安操作：越權存取（IDOR）與參數篡改
```bash
# IDOR：買家 2 嘗試查詢買家 1 保留單（預期 HTTP 403 FORBIDDEN_RESOURCE）
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/reservations/1 \
  -H "Authorization: Bearer demo-buyer-2-token"

# 非法數值與 Mass Assignment（預期 HTTP 422 VALIDATION_ERROR）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-bad-input" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}'
```

### 驗收 3｜自動化併發防超賣與 TTL 釋放驗證
```bash
cd mvp
.venv/bin/pytest -v
```
- **實際結果（2026-12-16）**：**15 passed**（涵蓋 10 執行緒搶 1 件、20 執行緒搶 5 件、6 執行緒同冪等鍵連點、TTL 1 秒逾時釋放、IDOR／RBAC／SQLi／500 錯誤不洩漏內部資訊）。

---

## 五、真實實作 vs. 模擬範圍與限制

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
