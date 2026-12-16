# 資安威脅模型與驗證對照（Threat Model）

更新：2026-12-16｜範圍：StockLock FastAPI 後端｜來源：初試簡報 Slide 7 資安底線與 `mvp/tests/test_security.py`、`curl` 實測

## 風險對照表（已實測驗證）

| # | 風險項目 | 防護措施 | 驗證方式 | 實際結果（2026-12-16） |
| --- | --- | --- | --- | --- |
| 1 | **越權存取（IDOR / RBAC）**：買家 B 試圖查詢、確認或取消買家 A 保留單；賣家 B 檢視賣家 A 商品保留單；角色誤用端點 | 環境變數 Bearer Token 搭配 `hmac.compare_digest` 驗證；Router 強制 RBAC（`require_seller` / `require_buyer`），Service 層強制比對 `reservation.buyer_id` 與 `item.seller_id` | `tests/test_security.py` + `curl` 以 `demo-buyer-2-token` 存取買家 1 保留單 | 已驗證通過：跨買家 GET/confirm/cancel、跨賣家 GET 與跨角色操作皆回傳 `403 Forbidden`（`FORBIDDEN_RESOURCE` / `FORBIDDEN_ROLE`），未認證回 `401` |
| 2 | **輸入驗證與業務篡改（Mass Assignment）**：傳入負數／零／布林／超大數量或夾帶 `status`、`seller_id`、`available_stock` 等欄位 | Pydantic v2 嚴格 Schema（`extra="forbid"`、`quantity: gt=0, le=100`、`price_cents > 0`、拒絕布林轉整數）；價格與狀態僅由後端控制 | `tests/test_security.py` + `curl` 送出 `{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}` | 已驗證通過：回傳 `422 Unprocessable Entity`（`VALIDATION_ERROR`），明確攔截 `greater_than` 與 `extra_forbidden` |
| 3 | **SQL Injection**：於商品名稱、`Idempotency-Key` 或路徑參數注入 `' OR '1'='1`、`DROP TABLE` | 全面採 SQLAlchemy 2.0 ORM 參數化查詢，路徑參數採整數強型別檢查（`Path(..., gt=0)`），禁止任何 SQL 字串拼接 | `tests/test_security.py::test_sql_injection_payloads_safely_handled` | 已驗證通過：字串 payload 以字面值安全寫入，路徑注入回 `422`，資料表與庫存狀態完好無外洩 |
| 4 | **錯誤回應洩漏內部資訊**：未預期例外對外暴露堆疊追蹤、SQL 語句或伺服器檔案路徑 | `app/errors.py` 註冊全域 Exception Handlers，內部例外僅寫入伺服器 log，對外統一回傳標準 JSON（`code`、`message`） | `tests/test_security.py::test_unhandled_exception_does_not_leak_internals`（monkeypatch 拋出含路徑與 SQL 的 `RuntimeError`） | 已驗證通過：回傳 `500` `{"code":"INTERNAL_SERVER_ERROR","message":"系統發生內部錯誤，請稍後再試"}`，body 不含 `Traceback`、路徑或 SQL |

## 資安紅線檢查清單（交付前必檢）
- [x] 無任何真實個資、密碼、API Key 或 Token 寫入程式碼或文件（程式碼內零預設 Token，僅 `.env.example` 提供本機佔位範本）
- [x] `.env` 不提交至版控（已列入 `.gitignore`），僅提供 `mvp/.env.example`
- [x] 4 項核心防護皆具可重現的 `pytest` 與 `curl` 實測紀錄（已同步至 [docs/ai-and-security.md](../../docs/ai-and-security.md)）
