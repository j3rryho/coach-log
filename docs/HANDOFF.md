# 交接（HANDOFF）

最後更新：2026-11-23（+08:00）· **Azure 線上版已關閉並刪除**（費用失控，見 `docs/AZURE-COST.md`）；Azure 上 10/15–11/23 的資料已合併回本機 `data/real/`（1,545 筆活動），**現在只有本機版**：`scripts/run_server.sh` → http://localhost:8130

- **專案位置**：`~/Documents/Vibe-Coding/coach-log`（macOS，使用者 se-iauho）。`~/Downloads/coach-log` 已不存在；舊文件若寫 Downloads 路徑，以這裡為準。
- **Documents 是 iCloud Drive**：刪除後立刻重建資料夾會產生「raw 2」這類衝突副本。`scripts/make_demo.py` 已改成原地更新；不要用 `rm -rf` 再重建資料夾。
- **分支**：`feat/integration-1008`，remote 是私人 repo `github.com/j3rryho/coach-log`；`main` 快轉到同一個 commit。推到 `main` 會觸發 Vercel 專案 `coach-log-demo` 重建示範網站（https://coach-log-demo.vercel.app/ ，只有合成資料）。
- **Commits**（`git log --oneline feat/gae265-demo..feat/integration-1008`）：`25bdfb1` schema 3 建置層 → `c6b08fd` 網站 schema 3 → `4fe6b50` 文件 → `3ad23c0` 簡報與交付
- **備份**（10/6 11:40，整合開始前）：`~/Documents/Vibe-Coding/_backups/`
  - `training-advisor-worktree-2026-10-06.tar.gz`：training-advisor 整個工作樹（含未追蹤檔與修改過的 .gitignore；不含 slides/node_modules 與 .git）；`training-advisor-HEAD.txt` 記 HEAD（`f835ea8`）
  - `coach-log-ignored-2026-10-06.tar.gz`：coach-log 被 gitignore 的 `data/real/`、舊版 `presentation/2026-10-08-project-demo.pptx`、`presentation/images/`
- **相鄰專案（唯讀，沒有修改）**：
  - `~/Documents/Vibe-Coding/training-advisor`：能力參考；大量實作**尚未提交**（只有 PRD 與兩條規則的 commit）。本專案移植的是設計，不是程式碼，來源路徑記在 `context_report.py` 開頭。
  - `~/Documents/Vibe-Coding/running_page`：**不存在**（10/6 確認）。只記錄為待驗證，不重建。
  - `~/Documents/Vibe-Coding/agentflow-test`：與本專案無關，未看。

## 狀態

| 項目 | 狀態 | 備註 |
|---|---|---|
| schema 3 資料契約（課表快照、配對、解說、情境報告） | 完成 | `build.py`、`context_report.py`；遷移說明見 `docs/PLAN.md` §5 |
| 課前 AI 解說（綁定課表快照，不需要活動） | 完成 | 真實：10/8 Tempo（10/6 11:55 寫，跑步前）；示範：10/7 Tempo |
| 配對：confirmed／candidate／unmatched／upcoming ＋ 依據 | 完成 | 同日多筆、UUID 變更、未配對都有測試 |
| 缺資料語意（null 不當 0、無快照≠休息、未知類型≠輕鬆跑） | 完成 | |
| 情境提醒 7 條（ID／版本／來源／限制／停用原因） | 完成 | 移植 training-advisor 的設計；不搬處方類規則 |
| `derived` 算式改用白名單解析（`safecalc.py`），不再 `eval` | 完成 | |
| 網站：課表頁、首頁提醒、活動頁配對、來源與限制頁 | 完成 | 桌面＋375 px、鍵盤（分頁方向鍵）、空資料、載入失敗都在瀏覽器檢查 |
| 簡報更新（pptx 12 頁＋講稿＋PDF） | 完成 | 舊版在 `presentation/decks/2026-10-06-v1/`（原 `presentation/archive/`）；PowerPoint 匯出 PDF 逐頁檢查；pptx `validate.py` 未執行（無 lxml） |
| 趨勢頁＋全部歷史活動＋HRV | 完成（10/6 晚上） | 1,481 筆活動（2024-11-13 起）、HRV 90 天；HRV 只並排呈現，不算相關 |
| 身體組成頁圖形化（InBody 標準範圍、組成、誤差帶、時段） | 完成（10/6 深夜） | 標準範圍來自 get_scan，非醫療判斷 |
| 目標賽事等速通過時間（首頁賽事卡，可展開） | 完成（10/6 16:30） | `races[].even_splits` 選用欄位，schema 仍是 3；簡報沒有更動 |
| P1：行程衝突、本機 RPE／筆記、完整歷史快照檢視 | 未開始 | 歷史快照：課表頁已能看每一版 |
| **10/14：本機伺服器與同步頁**（`server.py`、`sync.py`、`notify_line.py`、`ai.py`、`scripts/run_server.sh`） | 完成 | Garmin 網頁登入與同步、今天起的 Coach 課表、LINE 推播（手機已收到；手錶未收到，見下）、Claude API 回顧（**未用真實金鑰實測**） |
| **10/15：自動化** | 完成 | 同步頁「自動同步」（每 15 分鐘，伺服器開著才跑；失敗也要等滿 15 分鐘才重試）、「AI 自動解說」（同步後替今天／明天的課寫課前解說、替新跑步寫練後解說；已有的不重寫）。兩者預設關閉，狀態存在 `data/real/.secrets/server_state.json` |
| **10/15：金鑰與 AI** | 完成 | 同步頁可檢查 Claude 金鑰（`models.list`，不花額度）或貼上新金鑰（驗證通過才寫入 `.env.local`，`envfile.py`）；課表頁「產生課前 AI 解說」（`ai.generate_pre`，依據綁定 Coach 快照路徑；跑步後產生標成回溯）；AI 預設 `claude-sonnet-5-5`（`COACH_LOG_AI_MODEL` 可改）。已用真實金鑰產生過 10/15 Sprint 課前解說 |
| **10/15：易讀性** | 完成 | 首頁「今天的課」一句白話課表＋計畫時間軸；活動頁只留一個「AI 解說」區塊、順序改成分數 → AI → 細節；趨勢、身體組成頁頂部「重點」卡（`trend_highlights`、`body_highlights`）；週課表改成週一到週日（過去的日子用 FIT 內嵌課表）；深色模式熱度圖月份、整頁焦點框 |
| **10/15：Day 2 簡報** | 完成 | 精簡版 `coachlog-deck05-day2-short.pptx`（10 頁，逐字稿用這份）、完整版 `coachlog-deck04-day2.pptx`（23 頁）；在 `presentation/decks/2026-10-15-day2/`、gitignored，由 `presentation/decks/tools/make_deck04.py`／`make_deck05.py` 從 deck03 產生 |
| **10/15：Azure 版簡報** | 完成 | `presentation/decks/2026-10-15-azure/`：完整版 `coachlog-deck06-azure.pptx`（24 頁）、精簡版 `-short`（11 頁），技術棧／部署／流程／Code Review／架構／範圍／下一步改成 Azure 版，加一頁「踩過的坑」；`tools/make_deck06.py` 產生。所有簡報的索引：`presentation/decks/README.md` |
| **10/15 下午：Azure 線上版** | **11/23 已關閉** | 費用檢討：`docs/AZURE-COST.md`（儲存體寫入交易 NT$2,743，佔 coach-log 總費用 NT$3,855 的 71%）。以下是當時的狀態： <https://coachlog.agreeablesky-2ceee081.southeastasia.azurecontainerapps.io>（容器 v13，`docs/AZURE.md`；唯讀分享連結到 10/22，同步頁可停用）。GitHub 登入＋允許名單；從 Azure 登入 Garmin 可行；本機歷史已上傳；同步：活動與課表每 15 分鐘、賽事每天、HRV 每 6 小時、心率區間每天；只通知 24 小時內的跑步；同步頁「抓完整歷史」（5 年活動＋90 晚 HRV）。**本機的自動同步已關**，以線上版為主 |
| **10/15 下午：名詞頁、主題** | 完成 | `#/glossary`：課表類型、心率區間（手錶設定＋實驗室 VT1／VT2，`data/real/profile.json`）、跑步動態（Forerunner 955 手冊色條，標出「你」）、訓練效果、跑步經濟性（替代指標：每次心跳跑幾公尺）；活動頁「跑步動態」卡；右上主題切換（自動／淺色／深色） |
| **10/15 下午：簡報整理** | 完成 | 所有簡報在 `presentation/decks/<場次>/`，索引 `presentation/decks/README.md`；最新 deck06（完整 24 頁、精簡 11 頁）＋逐字稿 `presentation/script-azure-7min.md`（排到 5:25） |
| **10/14：執行分數 v2**（`rules.json`） | 完成 | 沒跑到的時間算 0、不完美最高 99；同時顯示 Garmin 的分數。10/8 Tempo 38%（Garmin 19%） |
| **Day 2（10/15）展示材料** | 完成 | `presentation/day2-demo-runsheet.md`、`script-day2-7min.md`、`presentation/decks/2026-10-15-day2/`（gitignored） |
| 部署 | 受阻（需使用者決定） | 涉及對外公開與健康資料；不可自行部署 |

## 啟動與測試

```bash
cd ~/Documents/Vibe-Coding/coach-log
python3 -m unittest discover -s tests    # 117 項；Python 3.9.6（/usr/bin/python3）與 3.14 都通過
python3 build.py --dataset demo          # → site/data/demo/site.json（任何電腦都能跑）
python3 build.py                         # → site/data/real/site.json（需要本機 data/real/）
node serve.mjs 8123                      # http://localhost:8123 （真實）、http://localhost:8123/?data=demo （示範）
# 可重現的過期情境：
python3 build.py --dataset demo --as-of 2026-10-09T08:00+08:00
```

- 系統的 `python3` 現在是 pyenv 3.14.6；`/usr/bin/python3` 是 3.9.6。程式維持 3.9 相容。
- `site/data/site.json`（schema 2 時代的輸出）可能還留著，網站已不讀它。

## 最近測試結果（2026-10-06 16:30）

- `python3 -m unittest discover -s tests`：67 項通過（3.14 與 /usr/bin/python3 3.9.6）；測試只寫暫存資料夾，`data/demo` 存在時不會重產。
- `python3 build.py`：真實 1,481 筆活動、51 份快照、3 份解說，4 條提醒觸發；主要賽事台北馬半馬等速通過時間終點 1:32:30。
- `python3 build.py --dataset demo`：12 筆活動、22 份快照、2 份解說，3 條提醒觸發。
- 瀏覽器（10/6 16:30，只檢查首頁賽事卡）：示範與真實、桌面與 375 px 無橫向溢出、深色模式、無 console 錯誤。

以下為 10/6 13:15 的紀錄：
- 簡報：17 張截圖（headless Chrome）、`node build_deck.js` 12 頁、PowerPoint 匯出 PDF，Swift／PDFKit 轉圖逐頁看過。
- 瀏覽器（App 內建預覽，375 px 與桌面）：真實 11 個路由、示範 9 個路由沒有橫向溢出、沒有 console 錯誤；`data/real/site.json` 暫時移開時顯示「沒有真實資料」與「改看示範資料」；分頁方向鍵可切換。

## 已知問題與未驗證事項

- **10/14 LINE 通知**：手機 LINE 收得到，Garmin 手錶沒收到；最可能是 Mac 版 LINE 的「登入電腦版時停用智慧手機版提醒功能」。同步頁有「檢查 LINE 設定（不傳訊息）」與手錶檢查清單。
- 「AI 自動解說」與手動按鈕都會花使用者的 Claude API 額度（Sonnet 5.5 每份約台幣 1 元）；不要替他打開或按下。
- 執行分數是本站規則，和 Garmin 的分數不一定一樣（10/5 Sprint 本站 80、Garmin 100，因為本站跑太快也扣分）。
- `presentation/script-day1-5min.md` 有使用者未提交的修改；第 111 行「只保存加密的登入憑證」不正確（憑證沒有加密，只限檔案權限），待他決定怎麼改。

- **10/8 當天要重新擷取課表**：真實課表快照是 10/6 11:45。到 10/8 時 CL-DATA-01 會提醒過期、CL-PLAN-01 會停用；若 10/8 Tempo 的 UUID 又變了，課前解說會顯示「只適用於舊版本」。這是正確行為，展示時可以當例子說明。
- 10/8 Tempo：步驟加總 59 分、Garmin 預估 56 分，差 3 分的原因未驗證。
- 10/5 Sprint：計畫 7 段休息，FIT 只有 6 段，原因未驗證。
- FIT `zones_target` 仍記錄 Max HR 190／%Max，與 Connect 區間不一致；原因未驗證。
- 活動名稱含行政區（例如 Zhonghe District）：是 Garmin 自動命名，區級位置；**加入全部歷史後，每天固定時段的走路／單車可看出生活作息與常去的區**。網站只在本機；截圖避開訓練日誌。沒有 GPS 路線。
- HRV 只擷取 90 天；要更長得每 30 天呼叫一次 `get_hrv_trend` 並轉存（回應直接回到對話，不會存檔）。
- 簡報字型 Microsoft JhengHei；未在 Windows 驗證。
- **待使用者決定**：簡報第 9 頁含真實夜間 HRV 與跑量、第 10 頁含 InBody 體脂率提醒，課堂上是否公開；見 `docs/DELIVERY.md` §4。
- `presentation/coach-log-slides.html`（HTML 版 19 頁）：只有第 16 頁「長期趨勢」是新的，其餘仍是 10/6 早上的內容。

## 未提交變更與注意事項

- **永遠不要提交**（.gitignore 已排除）：`data/real/`、`site/data/`、`presentation/images/`、`presentation/*.pptx`、`presentation/node_modules/`、`_backups/`（在專案外）。gitignore 不等於去識別化：截圖與講稿要另外做隱私檢查（見 `docs/DELIVERY.md`）。
- 不要 `git add .`；只加入檢查過的檔案。

## MCP 與環境設定（不含秘密）

- Claude Code 需連上並登入：
  - `garmin_mcp`（Taxuspt/garmin_mcp）：用到 `get_garmin_coach_workouts`、`get_workout_by_id`、`get_activities_by_date`（activity_type 用 `running`、`fitness_equipment`；`strength_training` 會回 400）、`get_activity`、`get_activity_fit_messages`、`get_activity_weather`、`get_activity_hr_in_timezones`、`get_calendar_events`。**只讀**；不要呼叫任何 set／create／delete／schedule／upload 工具。
  - `inbody`（rwestergren/inbody-api-mcp）：`list_scans`、`get_scan`、`get_scan_count`；`get_profile` 含姓名與 email，刻意不呼叫。
- 新增快照：把 MCP 回應存成 `data/real/raw/<擷取日>/<名稱>.json`，再執行
  `python3 scripts/add_snapshot.py <檔案> --tool <工具> --args '<JSON>' --fetched-at <ISO+08:00>`（算 sha256、寫 manifest；不會覆蓋內容不同的舊紀錄）。
- 讀取 Claude Code 的 MCP 設定檔被權限擋下（credential exploration），所以沒有「腳本直接啟動 MCP」的做法；快照只能在對話中擷取。
- 預覽：`~/Downloads/.claude/launch.json` 與 `~/Documents/Vibe-Coding/.claude/launch.json` 都有 `coach-log`（`node serve.mjs 8123`）與 `coach-log-slides`（8124）。
- 簡報檢查：沒有 LibreOffice。PowerPoint 匯出要存到它的沙盒資料夾 `~/Library/Containers/com.microsoft.Powerpoint/Data/`。

## 下一位 AI 最適合先做的事（10/15 下午更新）

他說等 demo 完、拿到老師的 review 再決定方向。目前已知的選項：

1. **今天跑完 Sprint**：確認線上版 15 分鐘內傳 LINE；AI 自動解說（線上沒開）要不要開由他決定。
2. **維運**：這個訂閱不能設預算提醒，要到 Portal「成本管理」看（預估每月 US$8–20）；線上記錄不保留（沒接 Log Analytics）。
3. **資料**：11/23 關閉 Azure 時已把線上資料全部合併回本機（新增 8,981 個檔、0 衝突）。本機若要開「自動同步」，先修 `sync.py`：內容沒變的活動列表不要另存新快照（見 `docs/AZURE-COST.md`「下次怎麼做」第 6 點），否則一天會多約 230 個檔。新的 InBody 量測要在本機用 MCP 抓再上傳（還沒有安全合併上傳的腳本；10/15 的合併做法見 `docs/AZURE.md` 第 5 步）。
4. **心率區間**：10/15 讀到的手錶設定是 %Max HR、下限 89／121／131／151／164，和 10/2 他設的 %HRR、111／124／138／151／165 不同（原因不明）；已請他在手錶上確認。
5. **Vercel 示範站**還是 10/14 的版本，推 main 不會自動部署；之後若把示範資料放到 Azure 的免登入路徑，就能只留一個網址、收掉 Vercel。
6. **延後的功能**：第二階段多人版（每人資料分開、LINE 綁定、Key Vault、錯開同步時間）、InBody 網頁登入、文件數字自動產生、評估 Garmin 官方 API。

### 10/14 的待辦（大多已完成，留作紀錄）

1. **10/15 展示前**：照 `presentation/day2-demo-runsheet.md` 的清單檢查；在同步頁按一次「同步 Garmin」抓當天課表。
2. 解決手錶收不到 LINE 通知（先查 Mac 版 LINE 的提醒設定）。
3. 展示後：雲端部署評估（多人、資料分開）、InBody 網頁登入、`profile.json`（個人數值的單一來源）。

### 10/8 以前的待辦（已過期，留作紀錄）

1. **10/8 早上（展示前）重新擷取當週 Coach 課表**（`get_garmin_coach_workouts` ＋ 新 UUID 的 `get_workout_by_id`），用 `scripts/add_snapshot.py` 登錄，`python3 build.py`；若 10/8 Tempo 的 UUID 變了，可補一份綁定新快照的課前解說（必須在跑步前寫）。
2. **10/8 跑完 Tempo 後**：擷取活動與 FIT，確認配對變成 confirmed，再寫訓後回顧（綁定活動）。
3. 下一輪功能依 `docs/PLAN.md` §8 順序：B1 週回顧（不產生課表完成率）→ B2 本機 RPE／筆記 → B3 目標進度與個人最佳。
