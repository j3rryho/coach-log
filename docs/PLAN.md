# Coach Log 專題計畫（GAE265，2026-10-08 簡報）

最後更新：2026-10-06 12:40（+08:00）· 整合版（`feat/integration-1008`）見 §5–§7

## 1. 範圍

整合 Garmin Forerunner 955 Solar → Garmin Connect 的訓練紀錄、Garmin Coach 課表、AI 課表解說與訓後回顧，以及 InBody 身體組成趨勢。介面、文件、簡報皆用臺灣正體中文。

### 優先順序

| 等級 | 項目 | 驗收標準 | 狀態（10/6） |
|---|---|---|---|
| P0 | 網站：儀表板、活動列表／詳情 | `python3 build.py` 後網站可啟動，首頁、活動頁、課表頁、資料來源頁都能操作 | 完成 |
| P0 | 至少一堂 Coach 課表＋AI 解說 | 課表步驟來自 Garmin 快照；解說每句都能展開依據；原始資料／程式計算／AI 解讀分開標示 | 完成（10/4 Base、10/5 Sprint） |
| P0 | 一筆活動與課表對照 | 逐步對照（計畫 vs 實際）由程式計算；資料不足時明確寫出限制 | 完成；非課表啟動的活動會寫明無法對照 |
| P0 | 資料來源、更新時間、真實／示範標示 | 每個區塊標來源快照；全站標明「真實資料」或「示範資料」 | 完成 |
| P0 | 載入、空資料、錯誤狀態；桌面＋手機 | 375 px 寬無橫向捲動；空資料集能建置並顯示空狀態 | 完成（空資料集、缺少 site.json 都在瀏覽器實際檢查過） |
| P0 | 簡報 10–12 頁＋講稿 | `presentation/2026-10-08-project-demo.pptx` 可開啟、含實際截圖與架構圖 | 完成（12 頁；PowerPoint 匯出 PDF 檢查） |
| P1 | InBody 最近量測＋簡單趨勢 | 只用 H20N 有值的摘要欄位；不推論與單次訓練的因果 | 完成 |
| P1 | 每週訓練摘要 | 由程式加總，不由 AI 生成數字 | 完成 |
| P1 | RPE、疲勞感、訓練筆記 | — | 未做（RPE 只在活動頁顯示 Garmin 原始值） |
| P1 | 更完整的課表／活動配對、可讀性 | 視時間 | 部分：今天卡片連到當天活動；本週課表顯示完成距離 |
| 不做 | 多使用者、社群、付費、自動排課 | — | — |

## 2. 架構決策

**選擇：延續自製的靜態網站 `coach-log`，不以 running_page 為基底。**

| 方案 | 狀態 | 評估 |
|---|---|---|
| 延伸 running_page（原在 `~/Downloads/running_page`，branch `mvp/coach-insights`） | 10/5 已做出 MVP，未提交；10/6 確認目錄已不存在 | 基底以活動地圖、熱力圖為主；Node 20+、pnpm、Vite、React、Mapbox 依賴多；run_id 用開始時間，課表配對要繞路；Python 端需大量第三方套件 |
| **自製 coach-log**（本專案） | 10/5 已做出 MVP | 以「課表 vs 實際」為中心；網站零依賴（HTML/CSS/ES modules）；`build.py` 只用 Python 標準函式庫，不需要安裝套件（「禁用第三方套件」只是講義的習慣，未確認是課程硬性規定；本次只是不為整合引入新框架）；驗證關卡寫在同一支程式 |

- **重用**：running_page 的觀念（靜態 JSON → 前端、資料同步與網站分離）；10/5 在 running_page 寫的 10/4 解說內容（重新驗證後搬過來）。
- **自己實作**：快照 manifest＋sha256、證據驗證（garmin／derived／context／bind）、課表正規化、逐步對照、所有頁面與圖表。
- **影響**：running_page 版保留不動（未刪除）；維護成本低（無套件升級），代價是地圖、熱力圖等功能沒有。
- 參考專案：只實際檢查過 running_page（commit `a1ec933`）。python-garminconnect 是 garmin_mcp 的底層函式庫（版本釘在 0.3.2，見 HANDOFF），其餘能力**未驗證**。未另外研究其他公開網站。

## 3. 資料與 AI 原則

- Garmin 與 InBody 一律唯讀；只擷取開發與驗證需要的範圍。
- 三層分開：
  1. **原始資料**：`data/<dataset>/raw/`，MCP 原始回應＋manifest（工具、參數、時間、sha256）。
  2. **程式計算**：`build.py` 產生（配速、加總、逐步對照、每週摘要、InBody 每日平均）。
  3. **AI 解讀**：`data/<dataset>/insights/*.json`，每句引用證據，由 `build.py` 核對。
- AI 可以解釋「可能的訓練目的」，不宣稱知道 Garmin 的內部理由；不以 InBody 變化推定單次表現原因。
- 真實資料（健康資料）不進 git；示範資料是合成的去識別資料。

## 4. 原始計畫 vs 實際調整

| 原始 | 調整 | 原因 |
|---|---|---|
| 以 running_page 為基底（10/5 上午） | 改為自製 coach-log（10/5 中午，使用者要求） | 見第 2 節 |
| 10/4 Base 為唯一驗收對 | 加入 10/5 Sprint：中午先存課表快照、晚上跑完，形成完整課前＋課後 | 剛好有真實資料，最能示範正式流程 |
| AI 解說直接寫數字、由 build.py 核對 | 新增程式計算層與 `computed` 依據；逐步對照完全由程式產生 | 需求「數值由程式計算，不讓 AI 任意生成」 |
| 只有真實資料 | 新增合成示範資料集（`--dataset demo`） | 沒有帳號也能展示；當測試資料；未來可只部署示範資料 |
| 簡報用 LibreOffice 檢查 | 本機沒有 LibreOffice；改用 PowerPoint（AppleScript）匯出 PDF，再用 Swift／PDFKit 轉圖片檢查 | 環境限制 |
| 參考最多 3 個公開範例 | 只實際檢查 running_page；其他未研究 | 時間優先給網站與簡報 |

## 5. 整合版（2026-10-06，branch `feat/integration-1008`）

**主流程**：課前理解 Coach 課表 → 課後對照實績 → 長期趨勢 → 來源與限制。

**決策**

| 問題 | 決定 | 理由 |
|---|---|---|
| 三個專案怎麼整合 | coach-log 是唯一網站；training-advisor 只移植設計；running_page 不存在，記為待驗證 | 不合併兩套前端、不需要 FastAPI；靜態流程已足夠 |
| 移植 training-advisor 什麼 | 資料可用性與停用原因（Capability → 有狀態的資料源）、規則 ID／版本／來源／審閱日期、R-BIO-01 誤差帶的概念 | 有明確輸入依據；不會改寫 Garmin 課表 |
| 不移植什麼 | 其餘 16 條規則：熱天配速放寬、營養、傷病、負荷處方、個人生理預設、仲裁引擎、LLM 敘事層、FastAPI 網站 | 屬於處方或需要個人預設；本專案只做附加提醒 |
| 課前解說綁什麼 | 綁課表快照（本機 ID），不綁活動 | 跑步前還沒有活動 ID；Coach 會換 UUID |
| 什麼算「完成這堂課」 | 只有 FIT 內嵌課表的名稱與步驟結構都和快照一致才是 confirmed；同一天只算 candidate | Garmin `completed` 跑完仍是 false；同日可能有多筆跑步 |
| derived 算式 | `safecalc.py` 白名單（四則、比較、round/min/max/abs/sum） | 不執行 AI／匯入 JSON 的任意程式碼 |
| 「今天」 | 依 Asia/Taipei；示範資料用固定的 as_of（`data/demo/dataset.json`） | 示範要可重現 |

## 6. schema 3 資料契約與遷移

`site/data/<real|demo>/site.json`，`schema_version: 3`，`timezone: "Asia/Taipei"`，`as_of`（情境報告的基準時間）。

| 欄位 | 內容 |
|---|---|
| `workout_snapshots[]` | 每次擷取的每一天各一筆：`id`（`ws-<日期>-<擷取時間 YYYYMMDDTHHMM>-<UUID 前 8 碼>`）、`garmin_uuid`、`date`、`captured_at`、`sources`（檔案 → sha256）、`rest`、`workout_type`、`detail.steps`（巢狀，含 repeat）、`detail.planned_total_s`（展開重複後的秒數；非時間型步驟為 null）、`detail_status` |
| `plan.days[]` | 最近一次擷取的那週：`snapshot_id`、`history`（這天所有快照 ID）、`uuids_seen` |
| `pairings[]` | `date`、`activity_id`（可為 null）、`snapshot_id`（可為 null）、`status`（confirmed／candidate／unmatched／upcoming）、`basis[]`、`issues[]`、`fit_workout`、`multiple_runs_that_day`、`uuid_changed` |
| `insights[].meta` | build.py 產生：`subject`（activity／workout_snapshot）、`kind`（pre_run／post_run／retrospective）、`briefing_kind`、`written_at`、`data_as_of`、`cited_snapshots` |
| `context` | `sources[]`（id、status：ok／stale／partial／missing、reason、as_of、checks）、`rules[]`（id、version、title、source、limits、requires、status：triggered／clear／disabled、reason、alerts） |
| `activities[]` | 新增 `type_known`、`pairing`；`distance_m`／`duration_s` 缺值為 null（舊版是 0） |

**單位**：時間秒、距離公尺、速度 m/s（原始）、配速秒／公里（計算）、心率 bpm。沒有時區的 Garmin 時間視為 Asia/Taipei。

**解說檔（`data/<dataset>/insights/*.json`）**
- 新格式：`subject`、`kind`、`generated.at`（可加 `updated_at`）、`data_as_of`；課前解說另有 `summary`、`briefing.points`、`segments`、`limits`。
- schema 2 的舊檔不必改：沒有 `subject` 時視為活動解說（`kind` = post_run），其課表解說依撰寫時間標為 retrospective。
- 新檢查：引用的快照擷取時間不可晚於撰寫時間（10/4 解說因此補了 `updated_at`）；課前解說不可晚於當天跑步開始；活動解說不可標 pre_run。

**遷移**：重新執行 `python3 build.py` 與 `python3 build.py --dataset demo`；前端只認 schema 3，讀 `data/<dataset>/site.json`（`?data=demo` 切換）。

## 7. 整合版待辦

| 等級 | 項目 | 狀態 |
|---|---|---|
| P0 | 基準測試重現 | 完成（17 項，10/6 11:30） |
| P0 | 資料契約、課前解說、配對語意、情境提醒、受限算式 | 完成（49 項測試） |
| P0 | 網站對應頁面 | 完成 |
| P0 | 簡報更新＋講稿＋PDF 備援 | 完成（12 頁；InBody 截圖是否公開待使用者決定） |
| P1 | 行程衝突與可用時段 | 未開始（需要行事曆資料；training-advisor 的 calendar 規則未移植） |
| P1 | 本機 RPE／筆記與匯出 | 未開始 |
| P1 | 更完整的歷史快照檢視 | 部分（課表頁可看每一版；沒有跨日比較） |
