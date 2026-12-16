# 專案現況與待辦（Status）

更新：2026-12-16｜範圍：`interviews/christylove-backend`｜狀態：四項作品交付已完成，待補齊並寄出應徵意願信（2026/12/18 前）

## 目前進度
- [x] 讀取 104 招募通知與初試簡報，建立 [ppt-summary.md](../../ppt-summary.md)
- [x] 選定題目方向：**StockLock（限時庫存保留與防超賣 API）**
- [x] 選定技術棧：**Python / FastAPI**
- [x] 建立獨立 HKB 知識庫與 [AGENTS.md](../../AGENTS.md)
- [x] 完成 StockLock MVP 詳細實作計畫並落地至 [architecture.md](architecture.md)
- [x] 建立子專案 `.gitignore` 並初始化獨立 Git repository（排除公司簡報原檔與個人應徵信草稿）
- [x] 完成交付 B：`mvp/` FastAPI 後端、`seed.py`、`mvp/README.md` 與 `pytest` 15 項測試全數通過（含多執行緒併發防超賣、TTL 釋放、資安實測）
- [x] 完成本機 `uvicorn` + `curl` 端到端實測（並立即關閉背景程序），同步更新 `operations.md`、`validation.md`、`threat-model.md`
- [x] 完成交付 A（[product-proposal.md](../../docs/product-proposal.md)）、交付 C（[ai-and-security.md](../../docs/ai-and-security.md)）與交付 D（[demo-script.md](../../docs/demo-script.md)）

## 交付物狀態
| 交付物 | 檔案 | 狀態 |
| --- | --- | --- |
| A. 產品提案（1～2 頁） | `docs/product-proposal.md` | 已完成（含公開競品查證、事實與假設區分、14 天驗證計畫） |
| B. MVP 與程式碼 | `mvp/` | 已完成並通過 15 項 `pytest` 與本機 `curl` 實測 |
| C. AI 使用與資安紀錄 | `docs/ai-and-security.md` | 已完成（含 3 段真實工程決策、必答三題、4 項資安風險與實測輸出） |
| D. 成果展示（3～5 分鐘） | `docs/demo-script.md`、`docs/media/` | 已完成（含自動化實機操作影片 MP4、8 張逐步截圖、展示節奏與可重現驗收） |
| 應徵意願信（12/18 前） | `application-email.md` | 待補齊履歷／GitHub 連結後寄出（已排除版控） |

## 下一步
1. （選用）依 `docs/demo-script.md` 錄製 3～5 分鐘實操影片或截取 Swagger UI／`pytest` 畫面作為附件補充。
2. 補齊 `application-email.md` 內的自我介紹與 GitHub 連結，於 **2026/12/18 前**寄出應徵意願信。
3. 視需求推送乾淨程式碼至 GitHub 或打包壓縮檔交付。
