# StockLock（CHRISTY LOVE 後端初試）知識地圖

本知識庫專屬於 `interviews/christylove-backend`（彩虹小馬工作室後端工程師初試專案），採階層式結構（HKB）按需讀取，獨立於主專案知識庫。

## 任務閱讀順序

| 任務 | 先讀 | 再讀 |
| --- | --- | --- |
| 理解初試要求與產品定位 | [專案概覽](project/overview.md) | [簡報整理](../ppt-summary.md)、[目前進度](project/status.md) |
| 設計或實作 FastAPI 後端 | [系統架構](project/architecture.md) | [操作指南](workflows/operations.md) |
| 執行測試與驗收 | [驗證紀錄](workflows/validation.md) | [資安威脅模型](security/threat-model.md) |
| 撰寫四項交付文件 | [專案概覽](project/overview.md) | `docs/` 對應交付範本 |

## 維護與來源規則
- 每份文件標註「更新日期、適用範圍、來源」；驗證紀錄另列驗證日期。
- 單一事實來源：程式與設定決定實際行為，知識庫保存架構摘要、決策與狀態；不維護多份重複流水帳。
- 嚴格區分「已驗證事實」與「市場／產品假設」，未驗證數字不得寫成成果。
- 不保存任何真實個資、密碼、API 金鑰或未授權資料。

更新：2026-12-16。範圍：`interviews/christylove-backend`。來源：104 招募通知、初試簡報與使用者選定方案。

## 分類職責

| 分類 | 職責 |
| --- | --- |
| `project/` | 產品定位、評分對照、FastAPI 架構與目前進度 |
| `workflows/` | 本機開發啟動、測試資料、驗收與測試結果 |
| `security/` | 資安風險對照（風險 → 防護 → 驗證 → 結果）與紅線檢查 |
