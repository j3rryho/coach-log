# 交接（HANDOFF）

> **整合版進行中（2026-10-06 12:00）**：分支 `feat/integration-1008`（從 `feat/gae265-demo` 的 `e5be6c9` 開出）。
> 階段 1 已提交 `25bdfb1`：schema 3 建置層（課表快照、配對狀態、課前解說、情境報告、受限算式），49 項測試通過。
> **網站前端尚未更新到 schema 3**：在下一個 commit 之前，網站會顯示「schema_version 不符」。輸出改到 `site/data/<real|demo>/site.json`。
> 備份：`~/Documents/Vibe-Coding/_backups/`（training-advisor 工作樹、coach-log 被忽略的真實資料與舊 pptx）。下方舊內容待本階段結束時改寫。

最後更新：2026-10-06 07:50（+08:00）· 階段 3：網站與簡報 P0 完成，文件已整理

- **專案位置**：`~/Documents/Vibe-Coding/coach-log`（macOS，使用者 se-iauho；2026-10-06 從 `~/Downloads/coach-log` 搬來，舊路徑已不存在）
- **分支**：`feat/gae265-demo`（從 `main` 的 `ed0466e` 開出；**未合併、未推送，沒有 remote**）
- **Commits**（`git log --oneline main..feat/gae265-demo`）：`77f0458` 計算層／示範資料／測試 → `354d8b2` 網站功能 → `5e5fec3` 簡報、講稿與交接文件
- **已不存在**：10/5 上午的 running_page 版 MVP（branch `mvp/coach-insights`，未提交）在 10/6 搬家時內容遺失，找不到也沒有備份；已被本專案取代，不需重建。

## 狀態

| 項目 | 狀態 | 備註 |
|---|---|---|
| 首頁：今天課表、目標賽倒數、本週課表、每週摘要、訓練日誌 | 完成 | 「今天」依瀏覽器日期；課表是最近一次快照（10/5 23:34） |
| 活動頁：課表 vs 實際（程式計算）、每圈心率圖＋表、AI 解說三分頁、依據抽屜 | 完成 | 只有從課表啟動、且有 FIT 快照的活動能逐步對照（目前 10/4、10/5） |
| 課表頁、身體組成（InBody）、資料來源頁 | 完成 | |
| 真實／示範資料切換與標示；載入、空資料、錯誤狀態 | 完成 | 空資料集與缺少 site.json 都在瀏覽器檢查過 |
| AI 解說：10/4 Base、10/5 Sprint | 完成 | 97＋68 筆依據通過 build.py |
| 簡報 12 頁＋講稿 | 完成 | `presentation/2026-10-08-project-demo.pptx`、`presentation/speaker-notes.md` |
| HTML 版簡報 18 頁 | 完成 | `presentation/coach-log-slides.html`（frontend-slides、Neo-Grid Bold、講者導向；講稿內嵌，按 N 顯示）；`node serve.mjs 8124 presentation` 後開 http://localhost:8124 ；截圖共用 `presentation/images/` |
| 每天自動擷取課表快照 | 未開始 | 目前全靠在 Claude Code 對話中手動擷取 |
| 跑前就產生的課表解說 | 未開始 | 10/5 Sprint 的「課表解說」只用跑前快照，但文字是跑完才寫的（網站與簡報都有寫明） |
| RPE／疲勞感／訓練筆記 | 未開始 | |
| 部署 | 受阻（需使用者決定） | 涉及對外公開與健康資料；不可自行部署 |

## 啟動與測試

```bash
cd ~/Documents/Vibe-Coding/coach-log
python3 build.py                        # 真實資料（data/real/，只在這台電腦）
python3 build.py --dataset demo         # 示範資料（repo 內）
python3 -m unittest discover -s tests   # 17 項
node serve.mjs 8123                     # 或 python3 -m http.server 8123 --directory site
# 簡報
cd presentation && npm install && node capture.mjs && node build_deck.js
```

## 最近測試結果（2026-10-06 早上）

- `python3 -m unittest discover -s tests`：17 項通過（含真實資料整合測試）。
- `python3 build.py`：真實資料 37 筆活動、7 天課表、2 份解說、32 份快照，全部依據通過。
- 瀏覽器（桌面 1024 px、手機 375 px）：首頁、兩筆活動頁、一般活動頁、課表頁、身體組成、資料來源都沒有橫向捲動；示範資料、空資料集、缺少 site.json 三種狀態都檢查過。
- 簡報：pptx 技能的 `validate.py` 通過；用 PowerPoint 匯出 PDF、Swift／PDFKit 轉圖，12 頁逐頁目視檢查並修正（斷行、架構圖箭頭、版面空白）。

## 已知問題與未驗證事項

- 首頁「今天」用瀏覽器日期，課表卻是 10/5 23:34 的快照；10/8 當天要先重新擷取，否則顯示的是舊版本（網站會標擷取時間）。
- 10/5 Sprint：計畫 7 段休息，FIT 只有 6 段，原因未驗證。
- FIT `zones_target` 仍記錄 Max HR 190／%Max（10/4、10/5 都是），與 Connect 區間下限不一致；原因未驗證，錶上 Running 區間可能沒改到。
- 簡報字型設為 Microsoft JhengHei；在沒有這套字型的電腦上會被替換，版面未在 Windows 驗證。
- 截圖：首頁截圖擷取於 10/5 23:50，依據與 InBody 截圖擷取於 10/6 早上。
- python-garminconnect 的能力未直接驗證（garmin_mcp 使用它；版本與欄位限制見 `docs/PLAN.md`）。
- 參考網站：只實際檢查過 running_page，未研究其他公開範例。

## 未提交變更與注意事項

- **永遠不要提交**（.gitignore 已排除）：`data/real/`、`site/data/site.json`、`presentation/images/`、`presentation/*.pptx`、`presentation/node_modules/`。
- `presentation/build_deck.js`、`speaker-notes.md` 含少量個人訓練數字（配速、心率、實驗室 VT2 155），已提交到本地 repo；若要公開 repo，先改寫或移除。
- `site/data/site.json` 是「最後建置的那個資料集」。切到示範資料後記得再執行 `python3 build.py` 換回真實資料。

## MCP 與環境設定（不含秘密）

- Claude Code 需連上並登入：
  - `garmin_mcp`（Taxuspt/garmin_mcp）：本專案用到 `get_garmin_coach_workouts`、`get_workout_by_id`、`get_activities_by_date`（activity_type 用 `running`、`fitness_equipment`；`strength_training` 會回 400）、`get_activity`、`get_activity_fit_messages`、`get_activity_weather`、`get_activity_hr_in_timezones`、`get_calendar_events`。**只讀**；不要呼叫任何 set／create／delete／schedule 工具。
  - `inbody`（rwestergren/inbody-api-mcp）：`list_scans`、`get_scan`、`get_scan_count`；`get_profile` 含姓名與 email，刻意不呼叫。
- MCP 回應過大時 Claude Code 會存到 `~/.claude/projects/.../tool-results/*.txt`，把它複製進 `data/real/raw/<日>/`（capture 記為 `mcp_result_file`）。
- 讀取 Claude Code 的 MCP 設定檔被權限擋下（credential exploration），所以沒有「腳本直接啟動 MCP」的做法；快照只能在對話中擷取。
- 預覽：桌面 App 的預覽設定在 `~/Documents/Vibe-Coding/.claude/launch.json`（名稱 `coach-log`，用 `node serve.mjs 8123`；`coach-log-slides`，用 `node serve.mjs 8124 presentation` 開 HTML 版簡報 `coach-log-slides.html`）。App 啟動的 `/usr/bin/python3` 讀不到 `~/Downloads`（已確認）；`~/Documents` 同屬 macOS 受保護資料夾，未驗證，一律用 node。
- 系統 `python3` 是 3.9.6：`build.py` 不要用 3.10+ 語法。
- 簡報檢查：沒有 LibreOffice。PowerPoint 匯出要存到它的沙盒資料夾 `~/Library/Containers/com.microsoft.Powerpoint/Data/`，存到其他位置會卡在權限對話框。

## 下一位 AI 最適合先做的 3 件事

1. **10/8 簡報前更新資料**：擷取當週 Coach 課表與 10/6、10/7 的活動（若有）→ 寫入 `data/real/raw/<日>/manifest.json` → `python3 build.py` → `node presentation/capture.mjs` → `node presentation/build_deck.js`，並用 PowerPoint 匯出 PDF 檢查。
2. **為 10/8 Tempo 寫跑前的課表解說**（在跑步前完成），之後補訓後回顧；這是第一次真正「課前產生」的解說。
3. **把擷取流程做成檢查清單或小工具**：例如 `scripts/add_snapshot.py` 自動算 sha256 並更新 manifest，減少手動錯誤。
