# Coach Log

個人訓練網站：Garmin Coach 課表、實際活動，以及每句話都能追溯到原始資料的 AI 課表解說與訓後回顧。

- **網站**：`site/`，純 HTML／CSS／JavaScript（ES modules），沒有框架、沒有 npm。
- **建置**：`build.py`，只用 Python 標準函式庫。
- **資料**：在本機用 Claude Code ＋ Garmin MCP（Taxuspt/garmin_mcp）擷取。網站不碰 Garmin 登入，只讀 `site/data/site.json`。

## 跑起來

```bash
python3 build.py          # 驗證快照與解說，輸出 site/data/site.json
python3 -m http.server 8123 --directory site   # 或 node serve.mjs
```

打開 http://localhost:8123（要用 http 伺服器，不能直接開 file://）。

## 資料流程

```
Garmin Connect ──Garmin MCP（本機 Claude Code）──▶ data/raw/<擷取日>/*.json ＋ manifest.json
                                                     │   （工具、參數、擷取時間、sha256）
                     Claude Code 撰寫 data/insights/<日期>-<課表>.json
                                                     │
                              python3 build.py（任何一筆對不上就停止）
                                                     ▼
                                          site/data/site.json ──▶ 網站
```

網站上的東西只有兩種：
1. **確定性整理**：課表、活動、圈數、比賽，由 `build.py` 直接從快照整理（例如把 Garmin 的 m/s 配速目標依速度排序後換算成 /km）。每一塊都標出來源快照。
2. **AI 解說**：每句話（`text`／`label`／`field`）都要引用 evidence，`build.py` 會逐筆重新核對。

| evidence 種類 | build.py 檢查什麼 |
|---|---|
| `garmin` | 快照的 sha256 與 manifest 相同，且 `path` 取到的值等於 `value` |
| `derived` | 用 `from` 的值重算 `calc`，結果等於 `value`（預設容差 0.01） |
| `context` | 必須寫 `source`（非 Garmin 的事實，例如實驗室結果、個人規則；網站上標「個人背景」） |

另外，任何物件的 `bind`（例如圖表上的目標心率、參考線）都必須等於它指定的 evidence 值。

`path` 語法：`a.b[0].c`，或用 `[k=v&k2=v2]` 選第一個符合的元素，例如
`messages[type=lap&type_index=2].fields[name=avg_heart_rate].value`。

## 每堂課的流程

1. **上課當天早上**：擷取 `get_garmin_coach_workouts` 和當天課表的 `get_workout_by_id`。
   Garmin Coach 的 API 只回傳當週，過了當天就讀不到這堂的 UUID 和 `workout_type`。
2. （可選）寫課表解說。
3. **跑完**：擷取 `get_activities_by_date`、`get_activity`、`get_activity_fit_messages`
   （`workout`、`workout_step`、`lap` 等）、`get_activity_hr_in_timezones`、`get_activity_weather`。
4. 把檔案加進當天的 `manifest.json`（工具、參數、擷取時間、擷取方式、sha256）。
5. 寫 `data/insights/<日期>-<課表>.json`，然後 `python3 build.py`。

擷取方式：`mcp_result_file` 是 MCP 回應太大時 Claude Code 直接存下的原檔；`transcribed` 是回應回到 Claude Code 後由它原樣寫成的檔案。

## 隱私

`data/raw/` 不進 git。`site/data/site.json` 會含活動名稱（行政區）、心率、比賽目標，以及解說裡的個人背景（實驗室閾值、個人訓練規則）。公開部署前先決定這些要不要上線。
