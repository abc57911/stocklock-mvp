# 驗證紀錄（Validation）

更新：2026-12-16｜範圍：StockLock FastAPI 後端｜來源：`.venv/bin/pytest -v` 與本機 `uvicorn` + `curl` 實測

## 自動化測試摘要
- 驗證日期：2026-12-16
- 執行環境：Linux / Python 3.14.2 / FastAPI 0.168.1 / SQLAlchemy 2.1.10 / pytest 8.4.2
- 執行指令：`cd mvp && .venv/bin/pytest -v`
- 結果：**15 passed in 2.51s**（零失敗）

## 驗證項目結果對照

| 項目 | 類型 | 預期結果 | 驗證日期 | 實際結果 |
| --- | --- | --- | --- | --- |
| 建立商品 → 建立保留單 → 確認付款 | 正常流程 | 庫存正確扣減，保留單狀態轉為 `CONFIRMED` | 2026-12-16 | 通過（`test_full_reservation_and_confirm_flow` 與 `curl` 實測 `201` → `200 CONFIRMED`） |
| 取消保留單歸還庫存 | 正常流程 | 狀態轉 `CANCELLED`，`available_stock` 即時加回 | 2026-12-16 | 通過（`test_cancel_reservation_restores_stock`） |
| 相同 `Idempotency-Key` 重複下單與衝突 | 異常／冪等 | 同參數回傳既有保留單（`200`）不重複扣庫存；異參數回 `409`；缺 Header 回 `400` | 2026-12-16 | 通過（`test_idempotency_replay_and_conflict` 與 `curl` 實測） |
| 併發搶購最後 1 件與限量 5 件商品 | 併發防超賣 | 10 執行緒搶 1 件僅 1 筆 `201`、9 筆 `409`；20 執行緒搶 5 件僅 5 筆 `201`、15 筆 `409`；剩餘庫存為 0 | 2026-12-16 | 通過（`test_concurrency.py` 3 項全數通過，含 6 執行緒同冪等鍵連點僅扣 1 次） |
| 保留單逾時自動釋放 | 業務規則 | 逾時後再查詢／下單自動釋放庫存，過期單確認付款回 `409 RESERVATION_EXPIRED` | 2026-12-16 | 通過（`test_ttl_lazy_expiration_restores_stock_and_blocks_confirm`） |
| 買家 B 操作買家 A 保留單 / 跨賣家查詢（IDOR） | 資安 | 回傳 `403 Forbidden`（`FORBIDDEN_RESOURCE`） | 2026-12-16 | 通過（`test_idor_cross_buyer_and_cross_seller_forbidden` 與 `curl` 實測） |
| 負數數量／布林值／多餘未授權欄位輸入 | 資安／驗證 | 回傳 `422 Unprocessable Entity`（`VALIDATION_ERROR`） | 2026-12-16 | 通過（`test_input_validation_and_mass_assignment_blocked` 與 `curl` 實測） |
| SQLi Payload 與未預期 500 錯誤不洩漏內部資訊 | 資安 | ORM 參數化安全處理；500 回傳固定 JSON 不含 traceback 或路徑 | 2026-12-16 | 通過（`test_sql_injection_payloads_safely_handled`、`test_unhandled_exception_does_not_leak_internals`） |

## 已知限制與模擬範圍
- **已驗證真實運作範圍**：SQLite WAL + `BEGIN IMMEDIATE` + 條件原子扣減、冪等鍵資料庫唯一約束、Lazy Expiration TTL 釋放、Bearer Token 驗證、RBAC／IDOR 資源隔離、Pydantic v2 嚴格驗證與全域安全錯誤回應。
- **模擬與簡化範圍**：金流付款由 `POST /api/v1/reservations/{id}/confirm` 模擬完成（未串接第三方真實金流）；Token 驗證於 MVP 由環境變數靜態對應載入，不含完整註冊／登入系統；過期釋放採請求觸發式（Lazy Expiration），正式高流量場景可擴充背景 Worker 或 Redis TTL。
