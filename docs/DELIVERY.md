# 交付清單（DELIVERY）

最後更新：2026-10-06 16:30（+08:00）· 對象：GAE265 10/8 專題展示

## 1. 網站

| 項目 | 位置／命令 | 狀態 |
|---|---|---|
| 真實資料 | `python3 build.py` → `node serve.mjs 8123` → http://localhost:8123 | 已實作、已用真實資料實測（只在本機） |
| 示範資料 | `python3 build.py --dataset demo` → http://localhost:8123/?data=demo | 已實作；合成資料，不需網路與模型 API |
| 過期情境 | `python3 build.py --dataset demo --as-of 2026-10-09T08:00+08:00` | 可重現；展示完記得不加 `--as-of` 重建 |
| 部署 | — | 未做（需使用者決定；涉及健康資料） |

**展示路徑（真實資料）**
1. 首頁：今天課表、目標賽事（可展開「等速通過時間」：依目標時間等速換算，不是 Coach 建議或預測）、本週課表（課前解說徽章、UUID 改過幾次）、每週摘要、訓練日誌，最下面是情境提醒（資料是否過期、缺快照）。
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
| 可編輯 PowerPoint（12 頁，16:9） | `presentation/decks/2026-10-08-day1/2026-10-08-project-demo.pptx`（gitignored；10/15 從 `presentation/` 搬來） | 完成；PowerPoint 開檔並匯出 PDF，12 頁逐頁目視檢查（修正孤字斷行、截圖裁切） |
| 舊版（10/6 早上） | `presentation/decks/2026-10-06-v1/`（原 `presentation/archive/`；pptx、講稿、15 張截圖；gitignored）、`~/Documents/Vibe-Coding/_backups/coach-log-ignored-2026-10-06.tar.gz` | 已保存 |
| 講稿 | `presentation/speaker-notes.md`（由 build_deck.js 產生，含逐頁要點與現場展示順序；逐頁口述約 10 分鐘，現場展示時第 7–9 頁改切網站） | 完成 |
| PDF 備援 | `presentation/decks/2026-10-08-day1/2026-10-08-project-demo.pdf`（gitignored；PowerPoint 匯出） | 完成 |
| HTML 版（19 頁） | `presentation/coach-log-slides.html` | 10/6 深夜加入第 16 頁「長期趨勢」；其餘頁仍是 10/6 早上的內容（例如測試數寫 17、沒有課前解說頁） |
| 產生方式 | 網站在 :8123 執行時：`node presentation/capture.mjs` → `cd presentation && node build_deck.js` | 17 張截圖擷取於 10/6 中午 |
| 未驗證 | pptx 技能的 `validate.py`（本機 Python 沒有 lxml，未安裝新套件）；Windows 字型 | — |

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
| 目標賽事等速通過時間：正常、不足 5 km、非 5 km 整數倍、缺少或無效目標、檢查點遞增且終點等於目標 | `EvenSplits` 9 項（合成資料）；瀏覽器：示範與真實首頁、桌面與 375 px 無溢出 | 通過（67 項測試，3.9 與 3.14） |
| demo 不需外部網路與模型 API | build.py 與網站都不連網；示範資料在 repo 內 | 通過 |
| 展示輸出、講稿與截圖的隱私檢查 | 見 §4 | 完成（有一項需使用者決定） |

**沒有驗證的**：規則的科學或醫療效力（測試只證明程式照規則運作）；AI 推論本身是否正確；Windows 上的簡報字型；10/8 當天的 Coach 課表內容。

## 4. 隱私檢查（gitignore 不等於去識別化）

2026-10-06 13:20 逐張看過 17 張截圖與 12 頁 PDF，並用關鍵字檢查講稿與 build_deck.js（姓名以外的 email、活動 ID、行政區名、實驗室 VT2、目標時間）。

| 輸出 | 會出現的個人資料 | 處理 |
|---|---|---|
| 網站（真實） | 活動名稱含行政區、心率、配速、InBody 數值、比賽清單；**1,481 筆歷史活動可看出每日作息（固定時段的走路／通勤單車與行政區）**；夜間 HRV | 只在本機；不部署 |
| 截圖／pptx／PDF | 訓練配速與心率；**InBody 體重、體脂率、骨骼肌量**（第 10 頁 CL-BIO-01 提醒）；**夜間 HRV 90 晚、每月跑量**（第 9 頁趨勢，HTML 版第 16 頁）；課表 UUID 前 8 碼；活動 ID 出現在第 8 頁計算來源列 | 已避開：比賽行事曆、活動名稱（行政區）、GPS。**InBody 數值是否在課堂公開需使用者決定**；不想公開時把第 9 頁的 shot-body-trend／shot-alerts 換成示範資料截圖（capture.mjs 路由改 `?data=demo#/…`） |
| 講稿 `speaker-notes.md`（已提交） | 課表配速目標、Sprint 的配速；沒有實驗室數值、目標時間、活動 ID | 通過（舊版講稿含 VT2，已移到 gitignored 的 archive/；git 歷史仍有舊版，repo 公開前要處理） |
| 示範資料（已提交） | 無（合成） | 通過 |
| 不會出現 | email、帳號、token、Cookie、GPS 路線 | 沒有呼叫 InBody `get_profile`；網站只用 FIT 的 workout／workout_step／lap／session 計算結果（另有一份 device_info 快照只留在本機 `data/real/`，網站不讀） |
| 封面姓名「何世耀」 | 作者署名 | 沿用上一版 |
