# 交付清單（DELIVERY）

最後更新：2026-10-06 12:40（+08:00）· 對象：GAE265 10/8 專題展示

## 1. 網站

| 項目 | 位置／命令 | 狀態 |
|---|---|---|
| 真實資料 | `python3 build.py` → `node serve.mjs 8123` → http://localhost:8123 | 已實作、已用真實資料實測（只在本機） |
| 示範資料 | `python3 build.py --dataset demo` → http://localhost:8123/?data=demo | 已實作；合成資料，不需網路與模型 API |
| 過期情境 | `python3 build.py --dataset demo --as-of 2026-10-09T08:00+08:00` | 可重現；展示完記得不加 `--as-of` 重建 |
| 部署 | — | 未做（需使用者決定；涉及健康資料） |

**展示路徑（真實資料）**
1. 首頁：今天課表、情境提醒、本週課表（課前解說徽章、UUID 改過幾次）。
2. 課表頁 10/8 Tempo：步驟（原始）→ 步驟加總 vs 預估（程式）→ 課前 AI 解說（目的、段落、限制，每句「依據」可展開）→ 配對「尚未進行」→ 4 份歷史快照（10/5 中午還是 Base）。
3. 點「看這一版」到 10/5 12:10 的版本：解說顯示「只適用於另一版本」。
4. 活動頁 10/5 Sprint：已確認配對（依據）→ 課表 vs 實際（程式）→ 每圈心率 → AI 回顧（課表解說標「回溯解說」）。
5. 活動頁 10/4 Base：沒有 Coach 快照，只有 FIT 內嵌課表 → 未配對；10/3 同日兩筆 → 都是「課表未知」。
6. 身體組成：長期背景，寫明不推定單次表現原因。
7. 來源與限制：資料狀態（天氣預報＝沒有資料）、7 條規則（CL-ENV-01 停用及原因）、已知限制、原始快照 sha256。
8. 切到示範資料：同日兩筆（confirmed＋candidate）、未知類型、缺距離。

## 2. 簡報

| 項目 | 位置 | 狀態 |
|---|---|---|
| 可編輯 PowerPoint | `presentation/2026-10-08-project-demo.pptx`（gitignored） | 更新中 |
| 舊版（10/6 早上） | `presentation/archive/`、`~/Documents/Vibe-Coding/_backups/coach-log-ignored-2026-10-06.tar.gz` | 已保存 |
| 講稿 | `presentation/speaker-notes.md` | 更新中 |
| PDF 備援 | `presentation/2026-10-08-project-demo.pdf`（gitignored） | 更新中 |
| HTML 版（18 頁，10/6 早上的內容） | `presentation/coach-log-slides.html` | 保留，未更新 |
| 產生方式 | `cd presentation && node capture.mjs && node build_deck.js` | — |

## 3. 驗收清單

| 驗收項目 | 證據 | 結果 |
|---|---|---|
| 沒有活動紀錄時仍可顯示課前解說 | `test_pre_run_insight_without_any_activity`；課表頁 10/8（真實）、10/7（示範） | 通過 |
| 同日多活動 | `test_same_day_two_runs_only_one_confirmed`；示範 10/4 | 通過 |
| 課表 UUID 變更 | `test_uuid_change_pairs_with_pre_run_snapshot_and_keeps_both`；真實 10/5、10/8 | 通過 |
| 未配對狀態 | `test_past_workout_without_run_is_unmatched`、`test_no_snapshot_is_unknown_not_rest_or_easy` | 通過 |
| 缺資料不誤判休息；未知類型不誤判輕鬆跑 | `test_no_snapshot_is_unknown_not_rest_or_easy`、`test_unknown_type_is_other_not_run`、`test_missing_distance_stays_null` | 通過 |
| 過期資料與缺必要欄位停用相依提醒並說明原因 | `test_stale_plan_disables_dependent_rule_with_reason`、`test_missing_required_field_disables_rules` | 通過 |
| 情境提醒不修改原始課表或快照 | `test_context_report_changes_nothing`（比對 site 內容與所有檔案 sha256） | 通過 |
| 錯誤引用、錯誤數值、不允許的算式被拒絕 | `test_rejects_*`（8 項）、`SafeCalc` 5 項、`test_citing_a_later_capture_is_rejected`、`test_pre_run_written_after_the_run_is_rejected` | 通過 |
| 新功能不破壞既有頁面與跑後解說 | 舊測試 17 項通過；10/4、10/5 解說 97＋68 筆依據通過；瀏覽器檢查活動頁 | 通過 |
| 窄螢幕、鍵盤、空狀態、載入失敗 | 瀏覽器：375 px 20 個路由無溢出；分頁方向鍵；空資料集測試；移開 site.json 顯示錯誤卡 | 通過 |
| demo 不需外部網路與模型 API | build.py 與網站都不連網；示範資料在 repo 內 | 通過 |
| 展示輸出、講稿與截圖的隱私檢查 | 見 §4 | 進行中 |

**沒有驗證的**：規則的科學或醫療效力（測試只證明程式照規則運作）；AI 推論本身是否正確；Windows 上的簡報字型；10/8 當天的 Coach 課表內容。

## 4. 隱私檢查（gitignore 不等於去識別化）

| 輸出 | 會出現的個人資料 | 處理 |
|---|---|---|
| 網站（真實） | 活動名稱含行政區、心率、配速、InBody 數值、比賽清單 | 只在本機；不部署 |
| 截圖（`presentation/images/`） | 同上（擷取時可見的部分） | 進行中：逐張檢查 |
| 簡報 pptx／PDF | 截圖＋少量訓練數字 | 進行中 |
| 講稿 `speaker-notes.md`（已提交） | 訓練數字 | 進行中 |
| 示範資料（已提交） | 無（合成） | 通過 |
| 不會出現 | 姓名、email、帳號、token、Cookie、GPS 路線 | 沒有呼叫 InBody `get_profile`；網站只用 FIT 的 workout／workout_step／lap／session 計算結果（另有一份 device_info 快照只留在本機 `data/real/`，網站不讀） |
