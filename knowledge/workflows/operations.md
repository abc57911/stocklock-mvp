# 操作指南（Operations）

更新：2026-12-16｜範圍：`mvp/` 本機開發、啟動與測試｜來源：已實測通過之 `mvp/` 程式碼與指令

## 環境需求
- Python 3.11+（已實測：Python 3.14.2）
- `venv` 虛擬環境（位於 `mvp/.venv`，已加入 `.gitignore`）

## 本機開發與啟動指令

```bash
cd mvp

# 1. 建立並啟用虛擬環境
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 準備本機環境變數（切勿提交 .env）
cp .env.example .env

# 3. 寫入展示用測試商品（冪等）
python seed.py

# 4. 啟動 FastAPI 服務
uvicorn app.main:app --reload
```

啟動成功（顯示 `Application startup complete.`）後，本專案為純後端 API、未定義根路徑 `GET /`（開 `http://127.0.0.1:8000/` 回 `404` 屬正常行為），請由以下入口存取：
- Swagger UI：`http://127.0.0.1:8000/docs`
- ReDoc：`http://127.0.0.1:8000/redoc`
- 健康檢查：`http://127.0.0.1:8000/health`
- 公開商品列表：`http://127.0.0.1:8000/api/v1/items`

## 自動化測試指令

```bash
cd mvp
.venv/bin/pytest -v
```

## 快速 `curl` 驗證範例（搭配 `.env.example` 測試 Token）

```bash
# 健康檢查
curl -sS http://127.0.0.1:8000/health

# 買家 1 建立保留單（新建 201；同 Idempotency-Key 重送回 200）
curl -sS -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: demo-order-001" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": 2}'

# 買家 2 嘗試越權查詢買家 1 保留單（預期 403）
curl -sS http://127.0.0.1:8000/api/v1/reservations/1 \
  -H "Authorization: Bearer demo-buyer-2-token"

# 負數數量與未授權欄位注入（預期 422）
curl -sS -X POST http://127.0.0.1:8000/api/v1/reservations \
  -H "Authorization: Bearer demo-buyer-1-token" \
  -H "Idempotency-Key: demo-bad-input" \
  -H "Content-Type: application/json" \
  -d '{"item_id": 1, "quantity": -5, "status": "CONFIRMED"}'
```

> 提醒：完成本機驗證後，務必停止前景或背景 `uvicorn` 程序，避免殘留本機監聽服務。
