# Coach Log

GAE265 個人專題（2026-10-08 簡報）。把 Garmin Forerunner 955 Solar → Garmin Connect 的訓練紀錄、Garmin Coach 課表、AI 課表解說與訓後回顧，以及 InBody 身體組成放在同一個網站。

- **網站**：`site/`，純 HTML／CSS／JavaScript（ES modules），沒有框架、沒有 npm 套件。
- **建置**：`build.py`，只用 Python 標準函式庫（3.9 相容）。驗證所有資料後輸出 `site/data/<real|demo>/site.json`（schema 3），兩個資料集分開存放。
- **資料**：在本機用 Claude Code ＋ Garmin MCP（Taxuspt/garmin_mcp）＋ InBody MCP（rwestergren/inbody-api-mcp）擷取。網站不碰任何登入，也不呼叫 AI，只讀 `site.json`。

產品流程：**課前理解 Coach 課表 → 課後對照實績 → 長期趨勢 → 來源與限制**。網站上的資料分五層，畫面上都有標籤：

| 層 | 來源 | 例子 |
|---|---|---|
| Garmin／InBody 原始資料 | MCP 原始回應（快照） | Coach 課表步驟、每圈速度與心率 |
| 程式計算 | `build.py` 由原始資料計算 | 逐步「課表 vs 實際」、配速、每週摘要、InBody 每日平均 |
| 規則判斷 | `context_report.py` 依資料狀態產生的附加提醒（不改課表） | 課表快照過期、UUID 改過、熱天提醒停用 |
| AI 推論 | Claude Code 預先撰寫的 JSON，每句附依據；build.py 核對來源與綁定數值，不證明推論正確 | 課前解說、訓後回顧、欄位檢查 |
| 個人觀察 | 使用者自己記錄 | Garmin 上自填的 RPE |

## 環境需求

- Python 3.9 以上（只用標準函式庫）
- 瀏覽器；本機 http 伺服器（`python3 -m http.server` 或 Node 20+ 的 `node serve.mjs`）
- 只有要擷取真實資料時：Claude Code，且已連上並登入 garmin_mcp、inbody-api-mcp
- 只有要重建簡報時：Node 20+、Google Chrome（截圖用）

## 快速開始（示範資料，任何人都能跑）

```bash
python3 build.py --dataset demo
node serve.mjs 8123        # 或 python3 -m http.server 8123 --directory site
```

開 http://localhost:8123/?data=demo 。網站右上角會標「示範資料」，首頁有橫幅。示範資料是 `scripts/make_demo.py` 產生的合成資料（已在 repo 內；要重產生就執行它）。

## 真實資料（只在這台電腦）

```bash
python3 build.py          # 預設 --dataset real，讀 data/real/
node serve.mjs 8123       # 或 python3 -m http.server 8123 --directory site
```

`data/real/` 不進 git。沒有它時 `build.py` 會提示改用 `--dataset demo`。

### 本機伺服器：網頁登入、同步、LINE、AI 回顧（10/14 起）

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-server.txt   # 第一次
scripts/run_server.sh                                                     # http://localhost:8130
```

- `server.py`（只聽 127.0.0.1）提供網站和「同步」頁：Garmin 網頁登入（兩步驟驗證）、「同步 Garmin」按鈕、LINE 通知、Claude API 練後回顧。終端機只用來啟動，所有操作都在網頁上。
- 同步（`sync.py`）讀最近 14 天的活動、天氣、原始 FIT，和**今天起**的 Coach 課表（Garmin 通常給 7 天，過去的日子查不回來，所以每天同步一次）。每份回應存兩份：`*.raw.json`（原始回應，經緯度先刪）與轉成 garmin_mcp 格式的 `*.json`。轉換規則改了用 `.venv/bin/python sync.py --reconvert data/real/raw/<日期>-sync --units metric` 重轉。
- 金鑰寫在專案根目錄 `.env.local`（不進 git），`run_server.sh` 會讀：`LINE_CHANNEL_ACCESS_TOKEN`、`LINE_USER_ID`、`ANTHROPIC_API_KEY`（皆可省略；沒有 Claude 金鑰時活動頁仍可「複製提示到你的 AI」）。AI 回顧預設用 `claude-sonnet-5-5`（一份回顧輸入約 3 千、輸出加思考約數千 token，以 $2／$10 每百萬 token 計約台幣 1 元上下）；要換模型加 `export COACH_LOG_AI_MODEL=claude-opus-5-5`。
- 執行分數規則與參數在 `rules.json`（v2）：每圈平均配速或心率在目標內 100 分，超出邊界每 1% 扣 `penalty_per_pct` 分（快慢都扣），主課占 `main_share`，沒跑到的時間算 0，有任何一圈超出或沒跑完時最高 99。Garmin 自己的分數（`summaryDTO.directWorkoutComplianceScore`）另外顯示。

> 在 Claude 桌面 App 的預覽窗格裡，App 啟動的 `/usr/bin/python3` 讀不到 `~/Downloads`（回 404；`~/Documents` 等受保護資料夾可能也一樣），請用 `node serve.mjs`。

### 新增一堂課（正式流程）

1. **上課當天、跑步前**：在 Claude Code 擷取 `get_garmin_coach_workouts` 與當天課表的 `get_workout_by_id`。Coach 的 API 只回當週，每天凌晨與跑完都會重排並換 UUID，所以課前快照要當天存。
2. 寫課前解說到 `data/real/insights/<日期>-<課表>-pre.json`：`subject` 綁課表快照 ID（`ws-<日期>-<擷取時間>-<UUID 前 8 碼>`，見網站課表頁）、`kind: pre_run`，必須在跑步開始前寫完（build.py 會檢查）。
3. **跑完**：擷取 `get_activities_by_date`、`get_activity`、`get_activity_fit_messages`（message_types 至少含 `workout`、`workout_step`、`lap`）、`get_activity_weather`、`get_activity_hr_in_timezones`。
4. 把檔案放進 `data/real/raw/<擷取日>/`，用 `python3 scripts/add_snapshot.py <檔案> --tool … --args '…' --fetched-at …` 登錄到 manifest（mcp_server、tool、args、fetched_at、capture、sha256）。
5. 補上訓後回顧（綁活動），執行 `python3 build.py`。任何一筆對不上就會停止並指出哪一筆；配對狀態（confirmed／candidate／unmatched）由程式判斷。

## AI 解說的依據規則

每個有 `text`／`label`／`field` 的物件都是「說法」，至少要引用一筆 evidence：

| kind | 必填 | build.py 檢查 |
|---|---|---|
| `garmin`／`inbody` | `snapshot`、`path`、`value` | 快照 sha256 與 manifest 相同；`path` 取到的值等於 `value` |
| `computed` | `activity_id`、`path`、`value` | build.py 自己對該活動的分析中，`path` 的值等於 `value` |
| `derived` | `from`、`calc`、`value` | 用引用的值重算 `calc`（預設容差 0.01）。`calc` 只能用數字、引用的 id、`+ - * /`、一個比較與 `round/min/max/abs/sum`（`safecalc.py`；不執行任意程式碼） |
| `context` | `source` | 非 Garmin 的事實（實驗室結果、個人規則、一般知識）必須寫出處 |

另外，物件的 `bind`（例如圖上的目標心率、參考線）必須等於它指定的 evidence 值。

`path` 語法：`a.b[0].c`，或用 `[k=v&k2=v2]` 選第一個符合的元素，例如
`messages[type=lap&type_index=2].fields[name=avg_heart_rate].value`。

## 測試

```bash
python3 -m unittest discover -s tests
```

104 項測試（`tests/test_build.py` 17 項、`tests/test_integration.py` 87 項；不連網，Garmin 與 LINE 用替身）：執行分數（含沒跑完、只有一圈超出）、同步轉換（天氣單位、Coach 課表、經緯度移除、重轉）、LINE 訊息與檢查、AI 回顧的數字核對、建置、目標賽事等速通過時間、逐步對照、竄改偵測、課表快照與 UUID 變更、配對狀態、課前解說的時間檢查、缺值與未知類型、情境提醒的停用與不修改原始資料、受限算式；有 `data/real/` 時另外驗證真實資料。驗收對照見 `docs/DELIVERY.md`。

## 展示

頁面：首頁（今天課表、本週課表、每週摘要、訓練日誌、情境提醒）→ 課表頁（步驟、課前解說、配對、歷次快照）→ 活動頁（配對、課表 vs 實際、每圈心率、AI 回顧）→ 趨勢（訓練熱圖、今年 vs 去年、每月／每週跑量、夜間 HRV）→ 身體組成 → 來源與限制。展示順序見 `docs/DELIVERY.md` 與 `presentation/speaker-notes.md`。

簡報：

```bash
cd presentation && npm install
node capture.mjs          # 網站要先在 :8123 執行；用 headless Chrome 擷取截圖
node build_deck.js        # 產生 2026-10-08-project-demo.pptx 與 speaker-notes.md
```

HTML 版簡報（`presentation/coach-log-slides.html`，18 頁，用同一批截圖）：

```bash
node serve.mjs 8124 presentation   # 開 http://localhost:8124 ；← → 換頁、N 講稿、F 全螢幕
```

## 專案結構

```
build.py                 驗證＋計算，輸出 site/data/<dataset>/site.json
rules.json               執行分數與情境提醒的參數（單一來源）
server.py                本機伺服器：網站＋同步頁的 API（需 .venv）
sync.py                  從 Garmin 讀資料存成快照（python-garminconnect、fitparse）
notify_line.py           LINE 推播與設定檢查（標準函式庫）
ai.py                    Claude API 練後回顧與數字核對（anthropic SDK）
scripts/run_server.sh    讀 .env.local 後啟動 server.py
context_report.py        資料狀態與情境提醒（規則 ID／版本／來源）
safecalc.py              derived 算式的白名單解析
serve.mjs                本機預覽伺服器（Node，無套件）
site/                    網站（index.html、styles.css、js/）
data/demo/               合成示範資料（在 git 內）
data/real/               真實資料（gitignored）：raw/<擷取日>/、insights/
scripts/make_demo.py     產生示範資料（data/demo/dataset.json 固定 as_of）
scripts/add_snapshot.py  登錄新快照到 manifest
tests/                   unittest（test_build.py、test_integration.py）
presentation/            簡報產生腳本、講稿（pptx 與截圖 gitignored）
docs/                    PLAN、CHANGELOG、HANDOFF、RESUME_PROMPT、DELIVERY
```

## 隱私

- Garmin 與 InBody 一律唯讀；只擷取需要的範圍（InBody 80 筆只取最近 12 筆，不讀含姓名與 email 的個人檔案）。
- 不進 git：`data/real/`、`site/data/`、`presentation/images/`、`presentation/*.pptx`。gitignore 不等於去識別化，截圖與講稿另做隱私檢查（`docs/DELIVERY.md` §4）。
- `presentation/build_deck.js` 與 `speaker-notes.md` 含少量個人訓練數字（配速、心率、實驗室 VT2），repo 若要公開請先檢查。
- 網站未部署。部署前要先決定哪些健康資料可以公開（可以只部署示範資料）。
