# Coach Log 專題計畫（GAE265，2026-10-08 簡報）

最後更新：2026-10-06 07:40（+08:00）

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
| 延伸 running_page（`~/Documents/Vibe-Coding/running_page`，branch `mvp/coach-insights`） | 10/5 已做出 MVP，未提交 | 基底以活動地圖、熱力圖為主；Node 20+、pnpm、Vite、React、Mapbox 依賴多；run_id 用開始時間，課表配對要繞路；Python 端需大量第三方套件 |
| **自製 coach-log**（本專案） | 10/5 已做出 MVP | 以「課表 vs 實際」為中心；網站零依賴（HTML/CSS/ES modules）；`build.py` 只用 Python 標準函式庫，符合課程「禁用第三方套件」的習慣；驗證關卡寫在同一支程式 |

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
