# 變更紀錄（CHANGELOG）

## 2026-10-06（branch `feat/gae265-demo`）

### 專案搬移（10:30 後）

- 使用者把專案從 `~/Downloads/coach-log` 搬到 `~/Documents/Vibe-Coding/coach-log`（`running_page` 一起搬到 `~/Documents/Vibe-Coding/running_page`）。HANDOFF、RESUME_PROMPT、PLAN、README 已改為新路徑；下方舊紀錄中的 `~/Downloads/...` 保留原樣，代表當時的位置。
- `serve.mjs` 新增第二個參數指定要服務的資料夾（預設 `site/`），例如 `node serve.mjs 8124 presentation` 開 HTML 版簡報；新增 `.png` 的 content-type。
- 預覽設定改放 `~/Documents/Vibe-Coding/.claude/launch.json`（`coach-log`、`coach-log-slides`）。
- running_page 搬家後只剩空資料夾（原始碼、`.git` 都不在；磁碟、垃圾桶都找不到，沒有 Time Machine）。依使用者要求停止 09:19 從舊路徑啟動的 vite，並刪除空資料夾與 `running-page` 預覽設定。

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 程式計算的逐步「課表 vs 實際」 | `build.py`（`analyze_fit`、`summarize_laps`、`lap_check`） | 數字由程式算，AI 不生數字；從課表啟動的活動可逐步比對時間、配速、心率是否在目標內 | 測試 `test_plan_vs_actual_is_computed_from_laps`；10/5 Sprint 對照手動核對 |
| `computed` 依據種類 | `build.py`（`verify_evidence`） | AI 解說只能引用 build.py 算好的數字 | 測試 `test_rejects_wrong_computed_value` |
| 真實／示範資料切換 | `build.py --dataset real\|demo`、`data/demo/`、`scripts/make_demo.py` | 沒有帳號也能展示；同時是測試資料；網站全頁標示 | 示範資料建置並在瀏覽器檢查 5 個頁面 |
| 每週摘要 | `build.py`（`weekly_summary`）、`site/js/views/home.js` | P1；週一到週日加總 | 測試 `test_weekly_totals_add_up` |
| InBody 身體組成頁 | `build.py`（`normalize_body`）、`site/js/views/body.js`、`chart.js` 的 `lineChart` | P1；最近量測、三項趨勢、每日平均、同日連量差異；寫明不推定單次表現原因 | 瀏覽器檢查（桌面、375 px） |
| 10/5 Sprint 課前＋課後 AI 解說 | `data/real/insights/2026-10-05-sprint.json`（gitignored） | 中午先存 Coach 快照、晚上跑完；第二份真實解說，示範正式流程 | build.py 68 筆依據通過 |
| 資料層標籤與說明 | `site/js/views/common.js`（`layer`、`taggedSection`、`layerLegend`）、`styles.css` | 區分 Garmin 原始資料／程式計算／AI 解讀 | 瀏覽器檢查 |
| 測試 | `tests/test_build.py`（17 項） | 標準函式庫 unittest | `python3 -m unittest discover -s tests` 通過 |
| 簡報與講稿 | `presentation/build_deck.js`、`capture.mjs`、`lib/apply_theme.js`、`speaker-notes.md`、`package.json` | P0；可編輯 pptx，12 頁，含實際截圖與原生圖形的架構圖 | pptx 驗證器通過；PowerPoint 匯出 PDF 逐頁檢查 |
| 文件 | `docs/PLAN.md`、`docs/HANDOFF.md`、`docs/RESUME_PROMPT.md`、本檔 | 交接 | — |
| 新快照 | `data/real/raw/2026-10-05/`（14 份，gitignored） | 10/5 晚上的活動、重排後的課表、InBody | manifest sha256 由 build.py 檢查 |

### 修改

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 真實資料搬到 `data/real/` | `data/raw/` → `data/real/raw/`、`data/insights/` → `data/real/insights/` | 與示範資料並列；整個 `data/real/` gitignored。檔案內容與 sha256 不變 | build.py 通過 |
| site.json 結構 v1 → v2 | `build.py`、`site/js/app.js` | 新增 `dataset`、`weeks`、`body`、`details[].analysis`；舊的 `details[].laps` 移到 `analysis.laps` | 網站各頁檢查 |
| 活動頁 | `site/js/views/activity.js` | 加入「課表 vs 實際」、資料層標籤；HR 目標帶改由程式計算的課表步驟提供；休息段不顯示配速 | 瀏覽器檢查 |
| 首頁 | `site/js/views/home.js` | 今天卡片在跑完後連到活動；示範資料橫幅；空資料狀態；每週摘要 | 瀏覽器檢查 |
| 依據抽屜 | `site/js/views/insight.js` | 顯示 `computed` 依據；原始檔路徑依資料集顯示 `data/real/raw/…` 或 `data/demo/raw/…` | 瀏覽器檢查 |
| 資料來源頁 | `site/js/views/sources.js` | 同時列出 Garmin 與 InBody 的 MCP server、示範資料說明 | 瀏覽器檢查 |
| 手機版頁首 | `site/styles.css` | 560 px 以下改兩列，避免「日誌」直排斷行 | 375 px 檢查 |
| 10/4 解說的 created_date 說明 | `data/real/insights/2026-10-04-base.json` | 原寫「排定日期加固定時間」不正確；改為「時間是 Coach 重排的當下」，並引用 10/5 晚上的快照 | build.py 97 筆依據通過 |
| README | `README.md` | 更新為現況（資料集、測試、簡報、隱私）；保留原本的章節 | — |
| 預覽伺服器 | `serve.mjs` | 埠號被佔用時改印中文提示（多半是預覽窗格已在同一埠服務同一份 site/），不再丟出堆疊 | 手動：8123 佔用時顯示提示並結束；8125 正常啟動回 200 |
| .gitignore | `.gitignore`、`presentation/.gitignore` | 真實資料、site.json、截圖、pptx 不進 git | `git status` |

### 刪除

無。（`data/raw/`、`data/insights/` 是搬移到 `data/real/`，不是刪除；`~/Downloads/running_page` 的 running_page 版 MVP 保留未動。）

## 2026-10-05（基準 `ed0466e`）

- 自製靜態網站 MVP：首頁、活動頁（每圈心率圖＋表、AI 解說三分頁、依據抽屜）、課表頁、資料來源頁。
- `build.py`：快照 manifest＋sha256、garmin／derived／context 依據與 bind 驗證。
- 10/4 Base 的 AI 解說（FIT 內嵌課表）。
- 同日上午曾以 running_page 為基底做出 MVP（`~/Downloads/running_page`，branch `mvp/coach-insights`，未提交），中午依使用者要求改為自製網站。
