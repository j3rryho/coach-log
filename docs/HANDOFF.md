# 交接（HANDOFF）

最後更新：2026-10-05 23:45（+08:00）· 階段 0：盤點完成，開始實作

- 專案位置：`~/Downloads/coach-log`
- 分支：`feat/gae265-demo`（從 `main` 的 `ed0466e` 開出）
- 相關但不屬於本專案：`~/Downloads/running_page`（branch `mvp/coach-insights`，未提交，**不要動**，是 10/5 上午的 running_page 版 MVP）

## 狀態

| 項目 | 狀態 |
|---|---|
| 基準 MVP（10/4 Base 解說、首頁、活動頁、課表頁、來源頁） | 已完成（10/5 中午），已提交 `ed0466e` |
| 資料分 real／demo、程式計算逐步對照、測試 | 進行中 |
| 10/5 Sprint 課前＋課後解說 | 未開始（快照已擷取） |
| InBody、每週摘要 | 未開始 |
| 簡報與講稿 | 未開始 |

## 已驗證（2026-10-05 23:3x）

- garmin_mcp：`get_garmin_coach_workouts` 只回當週視窗；跑完後 Coach 重排並換 UUID，當天課表的 `completed` 仍為 false。`get_workout_by_id` 有完整步驟。活動 FIT 內嵌 workout／workout_step，lap 有 `wkt_step_index`。
- inbody MCP：`get_scan_count`（80）、`list_scans`（摘要欄位，值為字串）、`get_scan`（H20N 的 ICW／ECW／蛋白質／分節欄位全為 0）。`get_profile` 刻意未呼叫（含姓名、email，非必要）。

## 未提交變更

真實資料在 `data/`（gitignored），不要提交。
