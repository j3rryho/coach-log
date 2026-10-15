# 變更紀錄（CHANGELOG）

## 2026-10-15（branch `feat/integration-1008`，Day 2 展示當天）

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 唯讀分享連結 `/s/<隨機碼>/`：掃 QR 不用登入就看真實資料，有期限、可停用 | `server.py`（`share_route`、`load_share`、`new_share`、`/api/share/*`）、`site/js/api.js`、`app.js`、`views/sync.js`；Azure `excludedPaths` 加 `/s/*`（容器 v13） | 老師和同學沒有允許名單內的 GitHub 帳號，掃網址只會看到「沒有權限」；分享版只送網站檔案與 site.json，不能按同步／LINE／AI；HEAD 拒絕時不再帶內容 | `ShareLink` 測試（138 項全過）；本機瀏覽器：分享版顯示真實資料、沒有同步頁和 AI 按鈕、停用後 410 |
| 自動同步（每 15 分鐘，預設關閉） | `server.py`（`auto_sync_loop`）、`sync.py`（`auto_sync_due`） | 跑完不用開網頁就收到 LINE；失敗後也要等滿 15 分鐘才重試，不連續打 Garmin | `KeysAndAutoSync` 測試；使用者實際開啟 |
| AI 自動解說（預設關閉） | `server.py`（`auto_ai`）、`ai.py`（`todo`） | 同步後補寫缺的課前／練後解說；LINE 先送、AI 後寫；已有的不重寫 | 真實資料：Coach 改了 10/15 課表後自動替新版本寫了一份 |
| 課前 AI 解說按鈕 | `ai.py`（`evidence_items_pre`、`generate_pre`）、`site/js/views/plan.js` | 一般使用者沒有 Claude Code；依據綁定 Coach 快照路徑，build.py 重新核對 | `AIPreRun` 測試 |
| Claude 金鑰檢查與網頁設定 | `ai.py`（`check_key`）、`envfile.py`、`site/js/views/sync.js` | 10/15 金鑰無效時看不出原因；驗證通過才寫入 `.env.local` | 使用者實測「金鑰有效」 |
| 安全的重新登入、LINE 廣播 | `sync.py`（`GarminSession._finish`）、`notify_line.py`（`broadcast`） | 展示時現場登入失敗不掉線、換別人帳號會被擋；全場收通知 | `GarminRelogin`、`LineCheck` 測試 |
| 首頁白話課表＋計畫時間軸；趨勢、身體組成「重點」卡 | `site/js/views/common.js`、`home.js`、`build.py`（`trend_highlights`、`body_highlights`） | 老師回饋：易讀性 | `Highlights`、`WeekView` 測試；瀏覽器桌面／375 px／深色 |
| Azure 第一階段：容器上線（登入前一律 401） | `Dockerfile`、`deploy/azure-template.yaml`、`scripts/azure_github_login.sh`、`scripts/azure_secrets.sh`、`docs/AZURE.md` | 線上版要做到本機版能做的事；學生帳號不能建 Microsoft 登入，改 GitHub 登入；金鑰由使用者自己的終端機設定，不經過對話 | Azure 實測：健康檢查 200、未登入 401、偽造本人標頭 401、`..` 繞路 401；腳本用假的 `az` 測過只印名稱 |
| 容器模式必須有允許名單；拒絕含 `.`／`..` 的路徑 | `server.py`（`access_ok`、`allowed_names`） | 任何 GitHub 帳號都能通過 Azure 登入，名單才是擋人的那一關；免登入路徑不能被拿來繞到資料檔 | `ContainerMode` 測試（122 項全過） |
| 名詞頁加實驗室閾值對照、跑步經濟性；顏色主題切換（自動／淺色／深色） | `build.py`（`load_profile`）、`data/real/profile.json`（不進 git）、`site/js/views/glossary.js`、`site/js/app.js`、`site/index.html`、`site/styles.css` | 依 VT1 128／VT2 155（胸帶實測）標每種課的心率範圍、Garmin 五區對照；Garmin 的 Running Economy 要 FR970＋HRM 600，改用「每次心跳跑幾公尺」當替代並註明；主題選擇存在瀏覽器，存不了就跟系統 | `Glossary` 測試；瀏覽器確認三種主題切換與重新整理後保留；134 項全過 |
| 「名詞」頁：課表類型、心率區間、跑步動態、訓練效果的白話解釋（附手錶英文原名） | `site/js/views/glossary.js`、`site/styles.css`、`site/index.html`、`site/js/app.js` | 跑者常搞不懂 Base／Sprint／LSD、Z1–Z5 怎麼算、觸地時間與步幅；色條與分級照 Forerunner 955 手冊，標出「你這次」的位置 | 瀏覽器：桌面、375 px、深色、示範資料；沒有錯誤 |
| 活動頁「跑步動態」卡；同步每天讀心率區間設定 | `build.py`（`run_dynamics`、`normalize_hr_zones`）、`sync.py`（`sync_hr_zones`）、`site/js/views/activity.js` | FIT 的 session 已有步頻、步幅、觸地、垂直振幅、垂直比、功率；心率區間要用跑者自己的 | `Glossary` 測試；133 項全過 |
| 網站同步自己抓目標賽事（每天）與夜間 HRV（每 6 小時）；同步頁「抓完整歷史」 | `sync.py`（`sync_races`、`sync_hrv`、`backfill`，轉換器移植自 garmin_mcp，MIT）、`server.py`（`/api/sync/history`、`run_backfill`）、`site/js/views/sync.js` | 線上版的目標賽事、HRV、去年同期比較原本只靠本機 MCP；多人版每個新帳號都需要 | `RacesAndHrv` 測試（含節流與跳過已存年份）；130 項全過 |
| 本機歷史資料上傳到 Azure Files | （資料，不在 git） | 線上版的趨勢、身體組成、目標賽事要和本機一樣 | 先合併再在本機建置驗證；上傳後重啟、重新建置成功 |
| 簡報整理到 `presentation/decks/`（依場次分資料夾）＋索引；產生簡報的腳本進 git | `presentation/decks/README.md`、`presentation/decks/tools/`、`presentation/.gitignore` | 簡報原本散在根目錄、`presentation/`、`presentation/archive/`；腳本原本只在暫存資料夾 | `git status` 只看得到 README 與腳本 |
| Azure 版簡報 deck06（完整 24 頁、精簡 11 頁） | `presentation/decks/tools/make_deck06.py` | 技術棧、部署圖、流程、Code Review、架構、範圍、下一步改成 Azure；新增「踩過的坑」 | PowerPoint 開檔匯出 PDF、改過的頁逐頁看圖 |
| 只通知 24 小時內的新跑步 | `server.py`（`recent_runs`、`run_sync`）、`site/js/views/sync.js` | 線上版第一次同步把兩週的跑步都當新的，一次傳了 6 則 LINE；多人版每個新使用者都會遇到。AI 自動解說同規則，免得第一次就替舊跑步花錢 | `FreshRunsOnly` 測試 |
| 線上版的說明文字改說 Azure | `server.py`（`/api/status` 的 `hosted`）、`site/js/views/sync.js`、`home.js`、`trends.js`、`sources.js`、`plan.js`、`activity.js`、`build.py` | 原本寫「這台電腦」「127.0.0.1」「重新執行 build.py」，線上版不對；登入成功後「登入中…」不會消失 | 本機容器＋登入代理，瀏覽器讀過同步頁全文 |
| 伺服器改 HTTP/1.1 保持連線、等待佇列 64 | `server.py`（`Handler.protocol_version`、`Server`） | 線上版卡在載入中：經過 Azure 登入層時，同時載入的模組約三分之一回 500 | 新測試（同一連線連續請求、POST 回 `Connection: close`）；Azure 上同時 20／50 個請求全部 200（修改前每輪 5–8 個 500） |
| 線上版 GitHub 登入實測通過 | `server.py`（`signed_in`、`principal`、`denied_page`） | GitHub 登入時 `X-MS-CLIENT-PRINCIPAL-NAME` 是空的；改比對登入資訊裡的 GitHub 帳號名稱，顯示名稱不算數；被拒絕時頁面與記錄寫出 Azure 認得的帳號 | `ContainerMode` 測試（含冒用顯示名稱）；本人在 Azure 上登入成功 |
| 有伺服器就開真實資料；映像檔附示範資料 | `site/js/app.js`（`datasetFor`）、`Dockerfile`、`.dockerignore` | 原本「不是 localhost 就開示範資料」，線上版卡在載入中；Vercel 沒有伺服器，照舊開示範資料 | 本機容器＋登入代理，用 `coachlog.localhost` 在瀏覽器測過真實／示範／同步頁 |
| Garmin 未登入時同步頁多一個「false」 | `site/js/views/sync.js` | 原生 `append` 會把 false 印成文字 | 瀏覽器確認消失 |
| Day 2 簡報、逐字稿、流程表 | `presentation/script-day2-7min.md`、`day2-demo-runsheet.md` | 照老師 Demo Day 五段順序；精簡版 9 頁，計時排到 6:30 | PowerPoint 匯出 PDF 檢查 |

### 修改

| 項目 | 檔案 | 理由／影響 |
|---|---|---|
| 活動頁只留一個「AI 解說」區塊；順序改成分數 → AI → 細節 → 配對 | `site/js/views/activity.js`、`ai-actions.js` | 原本「AI 解說」「AI 回顧」分兩段，使用者不知道用哪個 |
| 週課表改成週一到週日；過去的日子用 FIT 內嵌課表 | `build.py`（`normalize_plan`）、`context_report.py` | 10/12 舊快照寫 Sprint，實際跑的是 Base |
| AI 預設改 Sonnet 5.5；Opus／Fable 才用伺服器端拒答備援 | `ai.py` | 成本減半、速度較快 |
| 雲端版預設開示範資料 | `site/js/app.js` | Vercel 部署只放合成資料 |
| 修正：網頁按鈕產生的練後解說讓活動頁「資料載入失敗」；換頁時畫面出錯改顯示錯誤卡片 | `site/js/views/activity.js`、`site/js/app.js`（容器 v12） | 10/15 14:08 在 10/10 Base 按「產生 AI 解說」後，活動頁讀不到課表欄位（按鈕產生的解說沒有 `workout`）就當掉，回上一頁後再點也沒反應；現在跳過課表區塊、摘要放進 AI 解說區塊 |


## 2026-10-14（branch `feat/integration-1008`，老師 10/8 回饋：登入、天氣、分數＋推播、可讀性、長期維護）

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 本機伺服器與「同步」頁：Garmin 網頁登入（MFA）、同步按鈕、LINE、AI 回顧 | `server.py`、`site/js/views/sync.js`、`site/js/api.js`、`scripts/run_server.sh` | 老師：終端機不能當介面、要有登入介面 | 真實帳號登入與同步；瀏覽器桌面與 375 px |
| 同步：活動、天氣、原始 FIT（位置欄位刪除）、今天起的 Coach 課表與課表步驟 | `sync.py` | 取代在對話裡手動擷取；Coach 轉換照 garmin_mcp（MIT）移植，輸出格式相同 | 真實帳號：10/14–10/20 課表、6 堂課步驟；課表沒變不重存 |
| 執行分數（版本 A 首頁卡、B 活動頁時間軸、C LINE 文字）＋ Garmin 自己的分數 | `build.py`、`rules.json`、`site/js/views/score.js` | 老師：頂部分數＋推播；可讀性 | `ExecutionScore` 測試；真實 6 堂課與 Garmin 對照 |
| LINE 推播（Flex＋altText 給手錶）與唯讀的設定檢查 | `notify_line.py` | 跑完推到手機／手錶 | 手機實測收到；`LineCheck` 測試 |
| Claude API 練後回顧＋「複製提示到你的 AI」；數字不在程式數值裡就不發布 | `ai.py` | AI 運用加分；不讓 AI 自己生數字 | `AIReview` 測試（未用真實金鑰） |
| Day 2 展示流程表、逐字稿、deck04 | `presentation/day2-demo-runsheet.md`、`script-day2-7min.md` | 目標用戶現場操作 | PowerPoint 匯出 PDF 檢查 |

### 修改

| 項目 | 檔案 | 理由／影響 |
|---|---|---|
| 刪除露點分級規則（CL-ENV-01）；天氣只呈現氣溫、濕度、露點、風向風速 | `context_report.py`、`build.py` | 使用者決定不用分級 |
| 執行分數 v2：沒跑到的時間算 0；有一圈超出或沒跑完最高 99；心率課不說「時快時慢」 | `build.py`、`rules.json` | 10/8 Tempo 只跑 23 分卻得 89%；10/12 有一圈超出卻 100% |
| 天氣風速不再當 mph 換算（公制帳號本來就是 km/h） | `sync.py` | 10/8 風速從 18 更正為 11 km/h |
| 原始回應存檔前刪除經緯度 | `sync.py` | 起點終點座標不留在本機檔案 |

## 2026-10-08（branch `feat/integration-1008`，情境提醒分成跑者提醒與系統說明）

### 修改

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 首頁的情境提醒移到訓練日誌下面 | `site/js/views/home.js` | 提醒多半在講資料新不新、齊不齊，跑者自己的內容（今天、本週、摘要、日誌）排前面 | 瀏覽器：桌面與 375 px 無溢出 |
| 每條規則加 `audience`：runner／system；CL-DATA-02（課表 UUID 改過）、CL-DATA-04（跑步日沒有課表快照）標為 system，只列在來源與限制頁；首頁註明另有幾條系統說明 | `context_report.py`、`site/js/views/home.js`、`site/js/views/sources.js` | 這兩條在解釋網站怎麼讀資料，對跑者幫助不大；規則照常執行，只改顯示位置 | `test_system_rules_are_kept_off_the_home_page`；68 項測試（3.9 與 3.14）；瀏覽器真實資料首頁只剩 CL-DATA-01、CL-BIO-01 |


## 2026-10-06 16:30（branch `feat/integration-1008`，目標賽事等速通過時間）

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| `races[].even_splits`（選用欄位；schema 仍是 3）：每 5 km 檢查點與終點從起跑起算的經過秒數、`basis: goal_time_even_pace`、`pace_s_per_km` | `build.py`（`even_splits`） | 只用行事曆賽事自己的 `distance_meters`／`goal_time_seconds`；以分數精確計算、檢查點四捨五入（.5 進位）、終點等於原目標時間；距離或目標缺少、無效、不合理時為 null | `tests/test_integration.py` `EvenSplits` 9 項 |
| 首頁賽事卡可展開的「等速通過時間」表（預設收合，標「程式計算」） | `site/js/views/home.js`、`site/styles.css` | 寫明「依目標時間等速換算，僅供配速參考；不是 Garmin Coach 建議或完賽預測」與「經過時間，不是時鐘時刻」；沒有 `even_splits` 的舊 site.json 或賽事照常顯示原卡片 | App 內建瀏覽器：示範與真實資料、桌面與 375 px 無橫向溢出、深色模式、summary 可用鍵盤聚焦、無 console 錯誤 |
| 後續 backlog（週回顧、本機 RPE／筆記、跑量目標與個人最佳）與驗收條件 | `docs/PLAN.md` §8 | 本輪只規劃、不實作 | — |

### 修改

| 項目 | 檔案 | 理由／影響 |
|---|---|---|
| 測試輔助 `TempDemo.rewrite_snapshot`（改原始檔並重算 sha256） | `tests/test_integration.py` | 在暫存複本測「沒有目標時間」；不碰 `data/` |

### 不做

簡報（兩份都不受影響：PPTX 只用 `.today` 截圖；HTML 版用已存的靜態圖片，沒有重新擷取）。


## 2026-10-06 深夜（branch `feat/integration-1008`，簡報加入趨勢頁）

### 修改

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| PowerPoint 第 9 頁改為「長期趨勢」，原第 9 頁的情境提醒併入第 10 頁「情境提醒與限制」，仍是 12 頁 | `presentation/build_deck.js`、`speaker-notes.md` | 趨勢頁（熱圖、今年 vs 去年、HRV）進簡報；保持 10–12 頁 | PowerPoint 匯出 PDF 逐頁看第 3、9、10、12 頁 |
| 第 3 頁流程、第 11 頁測試數（58）、第 12 頁現況、現場展示順序 | 同上 | 與目前網站一致 | 同上 |
| HTML 版加第 16 頁「長期趨勢」，共 19 頁 | `presentation/coach-log-slides.html` | 依使用者要求兩份簡報都加 | App 內建瀏覽器：16/19、3 張截圖載入、無溢出 |

### 刪除

PowerPoint 舊第 9 頁的 InBody 趨勢小圖（身體組成改在第 3 頁流程與網站現場展示說明）。

## 2026-10-06 深夜（branch `feat/integration-1008`，趨勢頁長條圖互動）

### 修改

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 每月跑量：兩年數字改為滑過／點一下／Tab 才顯示 | `site/js/views/trends.js`（`tooltip`、`hitTarget`、`monthlyBlock`） | 去年也有數字；提示框列兩年里程、次數與差距；不再常駐數字 | 瀏覽器觸發 pointerenter 與 focus；截圖 |
| 累計對照改為同一段日期 | `build.py`（`_span_summary` 加 `run_distance_m`、`run_count`）、`trends.js` | 原本 2025 算整個 10 月、2026 只到 10/6，不公平 | 2026 1,218 km vs 2025 同期 1,324 km |
| 每週跑量：長條＝距離、下方點＝次數（一點一次），平均只算完整週 | `trends.js`（`weeklyBlock`） | 距離與次數分開編碼；數字放到提示框（含最長一次、重訓、與平均差） | 截圖（桌面、手機） |

### 刪除

圖上常駐的長條數字標籤（改由提示框呈現）。

## 2026-10-06 深夜（branch `feat/integration-1008`，身體組成頁圖形化）

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 與 InBody 標準範圍比較（結果單式長條） | `site/js/views/body.js`、`build.py`（`inbody_detail`、`INBODY_RANGES`） | 範圍取自完整量測 `get_scan` 的 MFA 欄位（InBody 依身高、性別提供）；0–0 視為未提供；只有在完整量測就是最近一次時才套用 | `BodyComposition` 類 3 項 |
| 體重組成堆疊條 | 同上 | 體重＝體脂肪（BFM）＋去脂體重（FFM）；骨骼肌與水分畫成重疊的括號，不相加 | 截圖 |
| 趨勢：當天最低–最高、標準範圍帶、相對第一次的變化與「在誤差內」 | `body.js`、`build.py`（每日 `_min`／`_max`／`times`） | 讓量測誤差看得見 | 測試＋截圖 |
| 最近兩次量測日的變化 vs 同日誤差帶（發散長條） | `body.js` | 呈現 CL-BIO-01 的判斷 | 截圖 |
| 量測時段散佈圖 | `body.js` | 量測條件未知，至少看得到時段差異 | 截圖 |
| 示範資料的完整量測 | `scripts/make_demo.py` | 讓範圍圖在示範資料也能顯示 | 測試 |

### 修改

`site/js/views/body.js` 整頁改寫（原本的數字卡片與三張折線圖被上面的圖取代；每日數值表保留並加上時段）。

### 刪除

無。

## 2026-10-06 晚上（branch `feat/integration-1008`，全部歷史活動＋HRV）

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 全部 Garmin 活動 1,481 筆（2024-11-13 起，所有類型） | `data/real/raw/2026-10-06-history/`（gitignored，9 份 MCP 回應原檔） | `get_activities_by_date` 每頁 200 筆；第 7 頁（81 筆）回應沒有存檔，改用重疊的兩個日期範圍取得原檔；合併後 1,481 筆，與 `count_activities` 相同 | build.py sha256；id 去重後筆數相符 |
| 夜間 HRV 90 天（2026-07-09–10-06） | 同上，`get_hrv_trend.*.json` ×3（轉存） | 每次最多 30 天；轉存後重算 30 天平均，三份都與回應的 `period_avg_hrv_ms` 相同 | 轉存自我檢查 |
| 趨勢頁：今年 vs 去年同期雙環、每月跑量今年 vs 去年、最近 12 週、夜間 HRV＋當天訓練、星期幾的 HRV | `site/js/views/trends.js`、`styles.css`（`--cat-6/7`） | 對應 COROS 範例 1、2（只並排、不算相關）、4、5、6 | 瀏覽器（桌面、375 px）；截圖 |
| 分頁感知的擷取範圍 | `build.py`（`activity_coverage`） | 同一查詢的每一頁都在且最後一頁 has_more=false，才算整段已擷取；否則每頁只涵蓋自己的日期 | `test_paginated_list_covers_only_its_own_dates` |
| HRV 正規化 | `build.py`（`normalize_hrv`） | 每晚數值、Garmin 7 日平均與狀態、同日訓練時間、星期幾平均／範圍；**不計算相關** | `test_hrv_is_read_from_snapshots_and_not_correlated` |
| 示範 HRV（合成 30 天） | `scripts/make_demo.py` | 讓 HRV 圖與測試不依賴真實資料 | 測試 |

### 修改

| 項目 | 檔案 | 理由／影響 |
|---|---|---|
| 活動類型 | `build.py`（`TYPE_GROUPS`、`type_known`） | 走路、單車、健行、呼吸練習等是已知類型，不再標「類型未知」 |
| 熱圖 | `trends.js`、`build.py` | 顏色只計跑步＋重訓（走路、通勤單車列在提示）；從帳號第一筆活動開始 |
| 首頁訓練日誌 | `site/js/views/home.js` | 先顯示最近 30 天，按鈕每次多 60 天；新增「其他」篩選 |
| 測試 | `tests/test_integration.py` | 熱圖起點、連續紀錄定義隨上述調整；共 55 項 |

### 刪除

無。

## 2026-10-06 傍晚（branch `feat/integration-1008`，趨勢頁）

參考 COROS MCP 儀表板範例（https://www.corostw.com/blogs/news/coros-mcp-examples ），只做現有資料能誠實支撐的圖。

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 趨勢頁 `#/trends`（導覽「趨勢」） | `site/js/views/trends.js`、`app.js`、`index.html`、`styles.css` | 三張圖：訓練連續紀錄熱圖（GitHub 風格）、運動類型平衡雙環（外環本月、內環上月）、每週跑量長條（距離＋次數） | 瀏覽器：桌面、375 px、深色模式；真實與示範資料 |
| 趨勢計算 | `build.py`（`activity_coverage`、`trends`） | 依活動清單的擷取範圍區分「無活動紀錄」與「沒有擷取（未知）」；未擷取日中斷連續紀錄；不完整月份標出擷取天數 | `Trends` 類 4 項（共 53 項通過） |

### 修改

無（既有頁面與 site.json 欄位不變，只新增 `trends`）。

### 不做

- HRV → 表現散佈圖、週末 vs 工作日恢復：沒有 HRV／壓力快照；要做需先唯讀擷取，等使用者決定。
- 旅遊干擾：沒有旅遊紀錄。
- 每日準備度高峰：範例使用自訂的晝夜節律乘數，不是量測值，不符合「數值不編造」原則。
- 逐年對比：沒有去年同期資料，改成月對月、週對週。

## 2026-10-06 下午（branch `feat/integration-1008`，整合版）

### 新增

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| 課表快照（每次擷取各自保存） | `build.py`（`workout_snapshots`、`snapshot_id`、`planned_seconds`、`step_signature`） | 本機 ID、Garmin UUID、擷取時間、來源 sha256、巢狀步驟；新擷取不覆蓋舊版本 | `test_uuid_change_pairs_with_pre_run_snapshot_and_keeps_both`、`test_repeats_stay_nested`、`test_nested_repeat_signature_and_total` |
| 課表 ↔ 活動配對 | `build.py`（`pair_activities`） | confirmed／candidate／unmatched／upcoming ＋ 依據與問題；同日只算候選 | `Pairing` 類 9 項 |
| 課前解說（綁課表快照） | `build.py`（`insight_meta`、`check_pre_run_timing`）、`site/js/views/plan.js`、`insight.js`（`snapshotInsightBlock`） | 沒有活動也能顯示；跑後寫的標「回溯解說」 | `PreRunInsight` 類 6 項；瀏覽器 |
| 10/8 Tempo 課前解說（真實） | `data/real/insights/2026-10-08-tempo-pre.json`（gitignored） | 第一份真正在跑步前寫的解說 | build.py 33 筆依據通過 |
| 10/6 快照 7 份（真實） | `data/real/raw/2026-10-06/`（gitignored） | 當週 Coach 課表與 5 堂課的明細、10/6 活動清單 | sha256 由 build.py 檢查 |
| 情境報告：資料狀態＋7 條提醒 | `context_report.py`、`site/js/views/sources.js`、`home.js`（`alerts`） | 移植 training-advisor 的停用原因與規則來源管理設計；過期／缺欄位會停用相依規則 | `ContextReport` 類 7 項 |
| 受限算式 | `safecalc.py` | 取代 `eval`；只允許四則、比較與 5 個函式 | `SafeCalc` 類 5 項 |
| 新增快照工具 | `scripts/add_snapshot.py` | 算 sha256、寫 manifest；不覆蓋內容不同的舊紀錄 | `test_add_snapshot_refuses_to_overwrite_a_changed_capture` |
| 示範情境 | `scripts/make_demo.py`、`data/demo/dataset.json` | 三次擷取、UUID 變更、同日兩筆、未知類型、缺距離、課前解說；固定 as_of 可重現 | 測試與瀏覽器 |
| 測試 | `tests/test_integration.py`（32 項） | 驗收清單逐項對應 | 49 項全部通過 |
| 文件 | `docs/DELIVERY.md` | 網站、示範、簡報與驗收清單、隱私檢查 | — |
| 簡報 PDF 備援、舊版保存 | `presentation/2026-10-08-project-demo.pdf`、`presentation/archive/`（都 gitignored） | 展示備案；舊 pptx／講稿／截圖可回復 | PowerPoint 匯出 |

### 修改

| 項目 | 檔案 | 理由／影響 | 驗證 |
|---|---|---|---|
| site.json schema 2 → 3；輸出分開 | `build.py`、`site/js/app.js` | `site/data/real/site.json` 與 `site/data/demo/site.json` 不互相覆蓋；`?data=demo` 切換 | `test_real_and_demo_write_to_separate_files`；瀏覽器 |
| 缺值語意 | `build.py`（`normalize_activities`、`weekly_summary`）、`format.js` | 缺距離／時間保留 null，不當 0；每週摘要記錄缺漏筆數；未知類型標「類型未知」 | `test_missing_distance_stays_null`、`test_unknown_type_is_other_not_run` |
| 時區 | `build.py`（`parse_time`、`TAIPEI`）、`format.js`（`todayIso`） | 一律以 Asia/Taipei 解讀日期 | `test_schema_version_and_timezone` |
| 可信度用語 | `app.js` 頁尾、`activity.js`、`common.js` | 「每一句都經過比對」→「核對引用的來源與綁定數值，不代表推論正確」；新增「規則判斷」「個人觀察」層 | 瀏覽器 |
| 課表頁、首頁、活動頁、來源頁 | `site/js/views/*.js`、`styles.css` | 課表頁改以快照為中心（歷次版本、配對、課前解說）；「課表未知」不再被當成休息；來源頁改名「來源與限制」 | 瀏覽器（桌面＋375 px） |
| 分頁鍵盤操作 | `insight.js`（`insightTabs`） | 方向鍵切換、roving tabindex | 瀏覽器 |
| 10/4 解說加 `updated_at` | `data/real/insights/2026-10-04-base.json`（gitignored） | 10/5 23:48 修改時引用了 23:34 的快照；新檢查要求寫明 | build.py 通過 |
| make_demo 原地更新 | `scripts/make_demo.py` | Documents 在 iCloud Drive，刪除後重建會產生「raw 2」衝突副本 | 重跑後沒有衝突資料夾 |
| 舊測試 | `tests/test_build.py` | 解說數 1 → 2；課表改從 `workout_snapshots` 取；缺距離不計入加總 | 通過 |
| .gitignore | `.gitignore`、`presentation/.gitignore` | `site/data/site.json` → `site/data/`；新增 `*.pdf`、`archive/` | `git status` |
| 簡報內容 | `presentation/build_deck.js`、`speaker-notes.md` | 12 頁改為：問題、流程、整合取捨、架構、五層與核對範圍、課前解說、課後對照、情境提醒、來源與限制、驗收、後續；明確區分真實實測／示範／未完成；講稿移除實驗室數值 | PDF 逐頁檢查 |
| 截圖清單 | `presentation/capture.mjs` | 17 張新截圖；可擷取示範資料路由；可設定裁切留白；裁切避開比賽行事曆與活動名稱 | 逐張檢查 |
| 手機版數值換行 | `site/styles.css`（`.stat`） | 長的 Coach 摘要（如 3x10:00@4:35/km）在 390 px 被截斷 | 截圖確認 |
| 課前解說步驟排版 | `site/js/views/insight.js` | 步驟列缺少標籤欄，文字被擠成窄欄 | 截圖確認 |

### 移除／不移植

- 移除：`build.py` 的 `eval()` 與 `CALC_FUNCS`；`normalize_plan` 不再把課表明細放進 `plan.days`（改放 `workout_snapshots`）；示範資料的 `get_garmin_coach_workouts.json` 由 `.w1/.w2/.w3.json` 三次擷取取代（合成資料）。
- 刪除：iCloud 衝突產生的空資料夾 `data/demo/raw 2/`、`data/demo/insights 2/`（本次操作造成，`rmdir` 只能刪空資料夾）。沒有刪除任何個人原始資料、簡報、練習或快照。
- 不移植（training-advisor）：熱天配速放寬、營養、傷病、負荷處方、個人生理預設、規則仲裁引擎、LLM 敘事、FastAPI 網站、slides、practice 練習。原件未修改。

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
