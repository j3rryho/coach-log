# Azure 部署（第一階段：只有自己能用的線上版）

目標：線上版做到本機版能做的一切（Garmin 登入、同步、分數、LINE 自動通知、AI 解說），先只開放本人。
多人版（每人資料分開、LINE 綁定、Key Vault）是第二階段，見文末。

網址（已關閉）：<https://coachlog.agreeablesky-2ceee081.southeastasia.azurecontainerapps.io>

> **2026-11-23 已關閉並刪除所有 coach-log 的 Azure 資源**（容器、環境、ACR、儲存體）。原因：儲存體的寫入交易費用每天線性上升，11 月快超過資源群組預算（NT$3,500），而同學的資源超過上限後被整個刪除。完整費用分析與下次的做法見 [`AZURE-COST.md`](AZURE-COST.md)。Azure 上的資料已全部合併回本機 `data/real/`。
> 這份文件留著當「重建步驟」：要重開，照下面的步驟建，但**先讀 AZURE-COST.md**，不要再把 Azure Files 當工作資料夾、每 15 分鐘全部重建。

> 狀態（10/15 14:40，已過時）：**第一階段完成**。容器 v13 在跑（v12 修正練後解說讓活動頁當掉；v13 加唯讀分享連結，有效到 10/22）；GitHub 登入、LINE、Claude 金鑰都設好；**從 Azure 登入 Garmin 成功**（三種登入方式前兩種被 Garmin 回 429，第三種成功）；第一次同步抓到 20 筆活動、9 筆新跑步、10/15–10/21 的 Coach 課表；自動同步已開。

## 已建立的資源（資源群組 `GAE26528RG`，東南亞／新加坡）

| 資源 | 名稱 | 說明 |
|---|---|---|
| 儲存體帳戶＋檔案共用 | `coachlog26528` / `coachlog-data`（5 GB） | 掛在容器的 `/app/data/real`：快照、Garmin 登入憑證、server_state、`env.local`；容器重開不會遺失。只有容器裡的 `coach` 使用者（uid 1000）讀得到 |
| 映像檔倉庫 | `coachlog26528.azurecr.io`（Basic） | 映像檔 `coachlog:v13`（含合成的示範資料），在本機用 OrbStack 建置後推上去 |
| Container Apps 環境 | `coachlog-env` | 不接 Log Analytics（省錢）；即時記錄用 `az containerapp logs show` 看 |
| Container App | `coachlog` | 1 個常駐副本（0.25 vCPU／0.5 GB），常駐才有每 15 分鐘的自動同步 |

設定的單一來源是 [deploy/azure-template.yaml](../deploy/azure-template.yaml)（映像檔、環境變數、掛載）。

## 學生帳號被擋下的兩件事，以及改用的做法

| 原本的做法 | 結果 | 改成 |
|---|---|---|
| Microsoft 帳號登入（在學校目錄建立應用程式註冊） | `Insufficient privileges` | **GitHub 登入**：一樣是 Container Apps 內建登入，程式不用改 |
| 用受控識別從倉庫拉映像檔（要指派 AcrPull 角色） | 角色指派有 ABAC 條件，不符合 | 倉庫的管理帳號；密碼由 Azure 產生，直接存成 Container App 的 secret，沒有顯示過 |

另外：這個訂閱不能建立預算提醒（`Microsoft.Consumption/budgets/write` 被排除），費用要自己到 Portal 的「成本管理」看。

## 安全底線（程式已強制，有測試）

- `--host 0.0.0.0` 時：沒設 `COACH_LOG_AUTH=azure` 或 `COACH_LOG_ALLOWED_USERS` 都拒絕啟動。
- 每個請求都要是 Azure 登入過的帳號，而且在允許名單內（不分大小寫）。**任何 GitHub 帳號都能通過 Azure 登入，名單才是擋人的那一關。**
- GitHub 登入比對的是 **GitHub 帳號名稱（login）**，從 Azure 附上的 `X-MS-CLIENT-PRINCIPAL` 讀；不用 `X-MS-CLIENT-PRINCIPAL-NAME`——GitHub 登入時它是空的或顯示名稱，顯示名稱誰都能改成 `j3rryho`。
- Azure 會清掉外部送來的 `X-MS-CLIENT-PRINCIPAL*` 標頭（10/15 實測：送到免登入路徑的偽造標頭沒有傳進程式）；萬一哪天沒清，記錄會出現「! 警告：免登入路徑 … 收到登入標頭」。
- 路徑裡有 `.` 或 `..` 的請求一律拒絕（Azure 對免登入路徑不檢查登入，不能讓人從 `/webhook/line/../..` 繞到資料檔）。
- 免登入的只有 `/api/health`（健康檢查）、`/webhook/line`（LINE 伺服器，有簽章檢查）和 `/s/*`（唯讀分享連結）。
- 分享連結 `/s/<隨機碼>/`（10/15 加，容器 v13）：Azure 的 `excludedPaths` 加了 `/s/*`，由 `server.py` 比對 `.secrets/share.json` 的隨機碼和期限；只送網站本身的檔案和 `site.json`，原始快照、`.secrets`、所有 API（只有一個唯讀狀態）都拿不到；POST 仍要登入。同步頁可以看期限、複製、換新連結或停用；停用就是刪掉 `share.json`，立刻生效。
- **開 GitHub 登入之前，名單是一串隨機值**：外人就算自己加上標頭也進不來（已實測 401）。
- 映像檔不含任何個人資料或金鑰（`.dockerignore` 排除 `data/`、`.env.local`、簡報、文件）。

## 你要做的步驟

### 1. 建 GitHub OAuth App（瀏覽器）

<https://github.com/settings/developers> →「New OAuth App」：

| 欄位 | 填 |
|---|---|
| Application name | `Coach Log` |
| Homepage URL | `https://coachlog.agreeablesky-2ceee081.southeastasia.azurecontainerapps.io` |
| Authorization callback URL | `https://coachlog.agreeablesky-2ceee081.southeastasia.azurecontainerapps.io/.auth/login/github/callback` |

建好後記下 **Client ID**，再按「Generate a new client secret」。secret 只會顯示一次，**不要貼到對話裡**。

### 2. 開啟 GitHub 登入（你的終端機）

```bash
scripts/azure_github_login.sh
```

依序問：允許登入的 GitHub 帳號（預設 `j3rryho`）、Client ID、Client secret（輸入時不顯示）。
完成後打開網址會先導到 GitHub；登入後如果看到「沒有權限」，頁面會寫出 Azure 認得的帳號名稱，把名單改成那個名稱（記錄裡也有：`✗ 拒絕 /：github 帳號 …`）。

### 3. 帶上 LINE 設定（你的終端機）

```bash
scripts/azure_secrets.sh
```

從 `.env.local` 讀 `LINE_CHANNEL_ACCESS_TOKEN`、`LINE_CHANNEL_SECRET`、`LINE_USER_ID`，存成 Container App 的 secret，只印變數名稱。
**Claude API 金鑰不在這裡**：到線上同步頁 AI 那格貼上，會先驗證再存（存在 Azure Files 的 `env.local`）。只有一個地方能換金鑰，就不會有舊的蓋掉新的。

### 4. 在線上同步頁登入 Garmin（第一個要驗證的風險）

- 成功 → 按「同步 Garmin」，再勾「自動同步」。
- 被擋（429 或一直要求驗證）→ 只試一次，不要連續重試。備案：同步留在本機（家裡的網路），只把資料推上雲端顯示；或把本機的登入憑證（`data/real/.secrets/garmin`）上傳到 Azure Files 再試。

### 5. 本機的歷史資料（10/15 已上傳）

本機 `data/real/raw/` 的 6 個資料夾與 `insights/`（活動歷史、HRV、InBody 12 筆、賽事、Coach 歷史課表、AI 解說；`.secrets` 不上傳）已上傳到 `coachlog-data`。兩邊都有的 `2026-10-15-sync/` 先在本機合併：同名檔逐一比對 sha256（12 個相同、0 個衝突），manifest 取聯集，用合併後的資料完整建置一次（5 份 AI 解說依據全部核對通過）才上傳。

之後線上版自己會抓：活動與 Coach 課表每 15 分鐘、行事曆上的比賽每天、夜間 HRV 每 6 小時；新帳號用同步頁的「抓完整歷史」補過去 5 年的活動清單與 90 晚 HRV。InBody 線上還不會自己更新（網頁登入延後），新的量測要在本機用 MCP 擷取後再上傳。

## 更新程式之後怎麼重新部署

```bash
docker build --platform linux/amd64 -t coachlog26528.azurecr.io/coachlog:v12 .
az acr login -n coachlog26528
docker push coachlog26528.azurecr.io/coachlog:v12
az containerapp update -g GAE26528RG -n coachlog --image coachlog26528.azurecr.io/coachlog:v12
```

只換映像檔用 `--image`，不會動到環境變數和 secret。
`deploy/azure-template.yaml` 會**整份取代**容器設定（包括環境變數），套用前要先把步驟 2、3 加上的環境變數補進去。

## 踩過的坑

- **網頁卡在「載入中…」，Console 有幾個 js 檔 500**：Python 內建伺服器原本用 HTTP/1.0（每個回應後斷線），Azure 登入層會重複使用連線，同時載入十幾個模組時約三分之一回 500。改成 HTTP/1.1 保持連線、等待佇列 64；POST 回完仍會關連線。重測方法：同時打 20 個 `/api/health`（它不用登入但一樣經過登入層），應該全部 200。
- **GitHub 登入後還是 401**：GitHub 登入時 `X-MS-CLIENT-PRINCIPAL-NAME` 是空的，帳號名稱在 `X-MS-CLIENT-PRINCIPAL` 的 `urn:github:login`。
- **第一次同步一次傳了 6 則 LINE**：空的資料夾第一次同步，兩週內的跑步全算「新的」。現在只有 24 小時內跑完的才傳 LINE、才自動寫 AI 解說（`recent_runs`）；舊的照樣算分數、放上網站。
- **非 localhost 的網址開成示範資料**：網頁改成先問伺服器，有伺服器就開真實資料。

## 看狀態與記錄

```bash
az containerapp revision list -g GAE26528RG -n coachlog -o table
az containerapp logs show -g GAE26528RG -n coachlog --tail 50 --format text
```

## 費用（以 Azure 官網計價與 Portal 成本管理為準）

| 項目 | 每月約 |
|---|---|
| Container Apps：1 個常駐 0.25 vCPU／0.5 GB（大多時間閒置，扣掉每月免費額度） | US$3–14 |
| Container Registry Basic | US$5 |
| Azure Files 5 GB＋儲存體 | 不到 US$1 |

合計約 US$8–20。不用時可以把副本數降到 0（`--min-replicas 0`），代價是自動同步會停。

## 第二階段：多人版

- 每人資料：`data/<使用者>/…`（Azure Files 子資料夾或 Blob），伺服器依登入者切換資料夾。
- LINE 綁定：使用者在網站拿綁定碼、傳給 LINE bot，webhook 記下 LINE user ID 與帳號的對應。
- 憑證加密：Key Vault 管理加密金鑰，Garmin 憑證加密後存放（學生角色能否指派 Key Vault 角色要先試）。
- 自動同步改成依使用者排程；Garmin 頻率限制要分散。
- 示範資料也搬到 Azure，Vercel 收掉，只留一個網址。
