# Coach Log

GAE265 個人專題（2026-10-08 簡報）。把 Garmin Forerunner 955 Solar → Garmin Connect 的訓練紀錄、Garmin Coach 課表、AI 課表解說與訓後回顧，以及 InBody 身體組成放在同一個網站。

- **網站**：`site/`，純 HTML／CSS／JavaScript（ES modules），沒有框架、沒有 npm 套件。
- **建置**：`build.py`，只用 Python 標準函式庫。驗證所有資料後輸出 `site/data/site.json`。
- **資料**：在本機用 Claude Code ＋ Garmin MCP（Taxuspt/garmin_mcp）＋ InBody MCP（rwestergren/inbody-api-mcp）擷取。網站不碰任何登入，也不呼叫 AI，只讀 `site.json`。

網站上的資料分三層，畫面上都有標籤：

| 層 | 來源 | 例子 |
|---|---|---|
| Garmin／InBody 原始資料 | MCP 原始回應（快照） | Coach 課表步驟、每圈速度與心率 |
| 程式計算 | `build.py` 由原始資料計算 | 逐步「課表 vs 實際」、配速、每週摘要、InBody 每日平均 |
| AI 解讀 | Claude Code 撰寫的 JSON，每句附依據 | 課表解說、訓後回顧、欄位檢查 |

## 環境需求

- Python 3.9 以上（只用標準函式庫）
- 瀏覽器；本機 http 伺服器（`python3 -m http.server` 或 Node 20+ 的 `node serve.mjs`）
- 只有要擷取真實資料時：Claude Code，且已連上並登入 garmin_mcp、inbody-api-mcp
- 只有要重建簡報時：Node 20+、Google Chrome（截圖用）

## 快速開始（示範資料，任何人都能跑）

```bash
python3 build.py --dataset demo
python3 -m http.server 8123 --directory site
```

開 http://localhost:8123 。網站右上角會標「示範資料」，首頁有橫幅。示範資料是 `scripts/make_demo.py` 產生的合成資料（已在 repo 內；要重產生就執行它）。

## 真實資料（只在這台電腦）

```bash
python3 build.py          # 預設 --dataset real，讀 data/real/
node serve.mjs 8123       # 或 python3 -m http.server 8123 --directory site
```

`data/real/` 不進 git。沒有它時 `build.py` 會提示改用 `--dataset demo`。

> 在 Claude 桌面 App 的預覽窗格裡，App 啟動的 `/usr/bin/python3` 讀不到 `~/Downloads`（回 404；`~/Documents` 等受保護資料夾可能也一樣），請用 `node serve.mjs`。

### 新增一堂課（正式流程）

1. **上課當天早上**：在 Claude Code 擷取 `get_garmin_coach_workouts` 與當天課表的 `get_workout_by_id`。Coach 的 API 只回當週，跑完還會重排並換 UUID，所以課前快照要當天存。
2. （可選）寫課表解說到 `data/real/insights/<日期>-<課表>.json`。
3. **跑完**：擷取 `get_activities_by_date`、`get_activity`、`get_activity_fit_messages`（message_types 至少含 `workout`、`workout_step`、`lap`）、`get_activity_weather`、`get_activity_hr_in_timezones`。
4. 把檔案放進 `data/real/raw/<擷取日>/`，在同一資料夾的 `manifest.json` 記下 mcp_server、tool、args、fetched_at、capture（`mcp_result_file` 或 `transcribed`）、sha256。
5. 補上訓後回顧，執行 `python3 build.py`。任何一筆對不上就會停止並指出哪一筆。

## AI 解說的依據規則

每個有 `text`／`label`／`field` 的物件都是「說法」，至少要引用一筆 evidence：

| kind | 必填 | build.py 檢查 |
|---|---|---|
| `garmin`／`inbody` | `snapshot`、`path`、`value` | 快照 sha256 與 manifest 相同；`path` 取到的值等於 `value` |
| `computed` | `activity_id`、`path`、`value` | build.py 自己對該活動的分析中，`path` 的值等於 `value` |
| `derived` | `from`、`calc`、`value` | 用引用的值重算 `calc`（預設容差 0.01） |
| `context` | `source` | 非 Garmin 的事實（實驗室結果、個人規則、一般知識）必須寫出處 |

另外，物件的 `bind`（例如圖上的目標心率、參考線）必須等於它指定的 evidence 值。

`path` 語法：`a.b[0].c`，或用 `[k=v&k2=v2]` 選第一個符合的元素，例如
`messages[type=lap&type_index=2].fields[name=avg_heart_rate].value`。

## 測試

```bash
python3 -m unittest discover -s tests
```

17 項測試：示範資料建置、逐步對照計算、每週加總、配速排序、竄改偵測（原始值、計算值、重算值、缺依據、未知依據、bind 不符、context 缺來源、快照被改）、空資料集、CLI；有 `data/real/` 時另外驗證真實資料。

## 展示

頁面：首頁（今天課表、目標賽倒數、本週課表、每週摘要、訓練日誌）→ 活動頁（課表 vs 實際、每圈心率、AI 解說）→ 課表頁 → 身體組成 → 資料來源。展示順序見 `presentation/speaker-notes.md`。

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
build.py                 驗證＋計算，輸出 site/data/site.json
serve.mjs                本機預覽伺服器（Node，無套件）
site/                    網站（index.html、styles.css、js/）
data/demo/               合成示範資料（在 git 內）
data/real/               真實資料（gitignored）：raw/<擷取日>/、insights/
scripts/make_demo.py     產生示範資料
tests/test_build.py      unittest
presentation/            簡報產生腳本、講稿（pptx 與截圖 gitignored）
docs/                    PLAN、CHANGELOG、HANDOFF、RESUME_PROMPT
```

## 隱私

- Garmin 與 InBody 一律唯讀；只擷取需要的範圍（InBody 80 筆只取最近 12 筆，不讀含姓名與 email 的個人檔案）。
- 不進 git：`data/real/`、`site/data/site.json`、`presentation/images/`、`presentation/*.pptx`。
- `presentation/build_deck.js` 與 `speaker-notes.md` 含少量個人訓練數字（配速、心率、實驗室 VT2），repo 若要公開請先檢查。
- 網站未部署。部署前要先決定哪些健康資料可以公開（可以只部署示範資料）。
