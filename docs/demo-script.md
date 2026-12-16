# 成果展示與驗收腳本（交付 D）

> **快速導覽**：[自動化實機影片](#一自動化實機操作影片約-2-分鐘) · [關鍵畫面預覽與完整截圖](#二實機操作截圖導覽) · [3～5 分鐘展示重點](#三成果展示重點與面談導覽35-分鐘) · [命令列一鍵驗收](#四mvp-驗收步驟命令列可完整重現) · [真實實作 vs. 模擬邊界](#五真實實作-vs-模擬範圍與演進路徑)

---

## 一、自動化實機操作影片（約 2 分鐘）

- **影片連結**：[docs/media/stocklock-demo.mp4](media/stocklock-demo.mp4)（2 分 00 秒｜1280×800 H.264 MP4｜4.1 MB）
- **觀看方式**：於 GitHub 網頁點開影片連結後，點擊右上角 **Download / View raw** 即可播放；影片內含極簡步驟轉場卡、頂部進度條、擬真滑鼠游標、橘金色聚光聚焦框與點擊波紋。

### 影片演繹步驟速查

| 步驟 | 操作內容 | 預期與實測結果 |
| --- | --- | --- |
| **Step 1** | 開啟 FastAPI Swagger UI（`/docs`） | 完整呈現商品、保留單、健康檢查與 Bearer 驗證契約 |
| **Step 2** | `GET /api/v1/items` 查詢開團商品 | 回傳 **`200 OK`**，顯示 `seed.py` 3 筆商品（商品 #1 庫存 5） |
| **Step 3** | 買家 1 授權並 `POST /api/v1/reservations` | 帶 `Idempotency-Key` 扣減 2 件，回傳 **`201 Created`**（`RESERVED`） |
| **Step 4** | 以相同 `Idempotency-Key` 重送請求 | 冪等重播回傳 **`200 OK`** 與原保留單 `id=1`，不重複扣庫存 |
| **Step 5** | 送出 `quantity: -5` + `status: "CONFIRMED"` | Pydantic `extra="forbid"` 攔截，回傳 **`422 VALIDATION_ERROR`** |
| **Step 6** | 買家 1 呼叫 `POST /reservations/1/confirm` | 模擬付款完成，回傳 **`200 OK`**，狀態轉為 **`CONFIRMED`** |
| **Step 7** | 切換買家 2 越權查詢買家 1 保留單 `#1` | IDOR 防護觸發，回傳 **`403 FORBIDDEN_RESOURCE`** |
| **結尾** | 展示本機實跑 `.venv/bin/pytest -v` 總覽 | **15 passed / 0 failed**（併發防超賣＋TTL＋6 項資安） |

---

## 二、實機操作截圖導覽

以下精選 3 張關鍵實測畫面，其餘 5 張逐步操作截圖收納於下方折疊區以便快速閱讀：

### 關鍵畫面 1｜OpenAPI / Swagger UI 總覽
![Swagger UI 總覽](media/01-swagger-overview.png)

### 關鍵畫面 2｜資安實測：IDOR 跨買家越權攔截（`403 Forbidden`）
![IDOR 越權存取 403](media/07-security-idor-403.png)

### 關鍵畫面 3｜自動化測試總覽（`.venv/bin/pytest -v` → `15 passed`）
![pytest 15 passed 實測畫面](media/08-pytest-results.png)

<details>
<summary>點擊展開其餘 5 張逐步實機截圖（Step 2～Step 6 完整互動回應）</summary>

#### Step 2｜公開查詢開團商品列表（`GET /api/v1/items` → `200 OK`）
![查詢開團商品列表](media/02-list-items.png)

#### Step 3｜買家 1 建立限時保留單（`POST /api/v1/reservations` → `201 Created`）
![建立限時保留單 201](media/03-create-reservation-201.png)

#### Step 4｜冪等防重複下單（同 `Idempotency-Key` 重送 → `200 OK`）
![冪等重播 200](media/04-idempotency-replay-200.png)

#### Step 5｜資安實測：負數數量與 Mass Assignment 注入攔截（`422`）
![輸入驗證與 Mass Assignment 422](media/05-security-validation-422.png)

#### Step 6｜買家 1 模擬確認付款（`POST /api/v1/reservations/1/confirm` → `200 CONFIRMED`）
![確認付款 200 CONFIRMED](media/06-confirm-reservation-200.png)

</details>

---

## 三、成果展示重點與面談導覽（3～5 分鐘）

下表整理本專案的核心審閱脈絡，亦作為後續面談 3～5 分鐘現場 Demo 的導覽主軸：

| 階段 | 展示主題 | 關鍵亮點與對照重點 |
| --- | --- | --- |
| **0:00–0:45** | 問題與產品定位 | 台灣 LINE 團購主／限量小賣家用 Google 表單易超賣爆團、棄單佔庫存；StockLock 以極輕量 API 填補免費表單與高月費整單系統的空缺。 |
| **0:45–2:15** | 核心流程實測 | `seed.py` → Swagger UI 查詢商品 → 買家帶 `Idempotency-Key` 建立保留單（`201`）→ 確認付款（`200 CONFIRMED`），並涵蓋 5 秒 TTL 測試商品逾時自動回補。 |
| **2:15–3:20** | 異常、併發與資安 | 驗證同鍵重播 `200`、負數／欄位注入 `422`、跨買家 IDOR `403`，以及 `pytest -v` 10／20 執行緒搶購零超賣實測。 |
| **3:20–4:15** | 關鍵設計與 AI 修正 | 聚焦 3 項核心工程決策：SQLite `BEGIN IMMEDIATE` + 條件原子更新解鎖升級死鎖、`UTCDateTime` 與布林型別攔截、以及無硬編碼機密與安全錯誤回應。 |
| **4:15–4:45** | 模擬邊界與下一步 | 明確劃分金流與 Token 模擬範圍，以及 14 天真實開團驗證後的產品與架構演進方向。 |

---

## 四、MVP 驗收步驟（命令列可完整重現）

### 1. 啟動環境
```bash
cd mvp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python seed.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. 正常與異常 `curl` 驗收（另開終端機執行）
```bash
# [正常 1] 健康檢查與商品列表（item_id=1 初始 available_stock=5）
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/health
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/items

# [正常 2] 買家 1 建立保留單（HTTP 201，扣減 2 件）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-key-001" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": 2}'

# [冪等] 相同 Idempotency-Key 重送（HTTP 200，回傳原保留單 id=1，不重複扣庫存）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-key-001" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": 2}'

# [正常 3] 買家 1 模擬確認付款（HTTP 200，狀態轉為 CONFIRMED）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations/1/confirm \
  -H "Authorization: Bearer demo-buyer-1-token"

# [異常／資安 1] IDOR：買家 2 嘗試檢視買家 1 保留單（預期 HTTP 403 FORBIDDEN_RESOURCE）
curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/api/v1/reservations/1 \
  -H "Authorization: Bearer demo-buyer-2-token"

# [異常／資安 2] 負數數量與 Mass Assignment（預期 HTTP 422 VALIDATION_ERROR）
curl -sS -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: smoke-bad-input" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}'
```

### 3. 自動化併發與資安測試
```bash
cd mvp
.venv/bin/pytest -v
```
- 實測結果（2026-12-16）：**15 passed, 0 failed**。

---

## 五、真實實作 vs. 模擬範圍與演進路徑

| 模組 | MVP 現況 | 正式上線演進方向 |
| --- | --- | --- |
| **庫存與併發控制** | **真實運作**：SQLite WAL + `BEGIN IMMEDIATE` + 條件原子 `UPDATE`（多執行緒壓測零超賣） | 切換為 PostgreSQL 支援多實例水平擴展 |
| **逾時釋放（TTL）** | **真實運作**：查詢／操作前自動觸發 Lazy Expiration 並回補庫存 | 增設背景 Worker 或 Redis TTL 事件，即時主動通知候補買家 |
| **冪等與資安防禦** | **真實運作**：複合唯一鍵冪等、RBAC／IDOR 隔離、Pydantic `extra="forbid"`、ORM 參數化、安全 JSON 錯誤 | 補齊 Rate Limiting、操作稽核日誌與集中監控 |
| **金流付款確認** | **模擬範圍**：由 `POST /confirm` 模擬付款完成 | 驗證商業需求後串接綠界／藍新／LINE Pay Webhook |
| **使用者身份認證** | **模擬範圍**：環境變數對應表載入靜態 Token（`hmac.compare_digest` 比對） | 導入 JWT／OAuth2、Argon2 密碼雜湊與完整註冊登入流程 |
