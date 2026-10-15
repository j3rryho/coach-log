# Azure 部署計畫（第一階段：只有自己能用的線上版）

目標：線上版做到本機版能做的一切（Garmin 登入、同步、分數、LINE 自動通知、AI 解說），先只開放本人。
多人版（每人資料分開、LINE 綁定、Key Vault）是第二階段，見文末。

> 狀態（10/15）：`Dockerfile`、`.dockerignore`、`server.py` 的容器模式已完成並有測試；**還沒有建立任何 Azure 資源**。
> 本機實測（OrbStack，`docker build --platform linux/amd64`，約 28 秒、68 MB）：映像檔沒有資料與 `.env*`、以非 root 使用者 `coach` 執行；
> 沒設 `COACH_LOG_AUTH` 拒絕啟動；健康檢查 200、未登入 401、名單內 200（email 不分大小寫）、名單外 401、未登入 POST 401；
> 空的掛載資料夾第一次啟動會自動建置網站資料，憑證資料夾寫進掛載點。
> 下面的指令是草稿：實際執行前要先確認帳號的權限（能不能建立資源群組、能用哪些區域與服務）與 Azure CLI 版本。

## 架構

| 元件 | Azure 服務 | 說明 |
|---|---|---|
| 伺服器＋網站 | Container Apps（1 個常駐副本） | 跑 `Dockerfile` 的映像檔；常駐才有自動同步 |
| 資料 | Azure Files，掛在 `/app/data/real` | 快照、Garmin 登入憑證、server_state、`env.local`；重開不會遺失 |
| 登入 | Container Apps 內建驗證（Microsoft 帳號） | `COACH_LOG_AUTH=azure`＋`COACH_LOG_ALLOWED_USERS=<你的 email>`；`/api/health`、`/webhook/line` 例外 |
| 金鑰 | Container Apps secrets → 環境變數 | `LINE_CHANNEL_ACCESS_TOKEN`、`LINE_USER_ID`、`ANTHROPIC_API_KEY`；也可在同步頁貼 Claude 金鑰（寫入 Azure Files 的 `env.local`） |
| 映像檔 | Azure Container Registry（`az containerapp up --source` 會自動建立） | 雲端建置，本機不用開 Docker |

## 安全底線（程式已強制）

- `--host 0.0.0.0` 但沒設 `COACH_LOG_AUTH=azure`：`server.py` 拒絕啟動。
- 每個請求都要有 Azure 驗證後加上的 `X-MS-CLIENT-PRINCIPAL-NAME`；設定 `COACH_LOG_ALLOWED_USERS` 後只放行名單內的 email。
- 映像檔不含任何個人資料或金鑰（`.dockerignore` 排除 `data/`、`.env.local`、簡報、文件）。

## 步驟（草稿）

```bash
# 0. 安裝並登入（學校帳號：指定租用戶，會開瀏覽器走同樣的驗證碼流程）
brew install azure-cli
az login --tenant <租用戶 ID>
az account show -o table          # 確認訂閱
az group list -o table            # 看能用哪些資源群組（學校帳號常只給指定的群組）

# 1. 變數
RG=<資源群組>  LOC=japaneast  ENV=coachlog-env  APP=coachlog
STORAGE=coachlog$RANDOM  SHARE=coachlog-data

# 2. 儲存空間與 Container Apps 環境
az storage account create -g $RG -n $STORAGE -l $LOC --sku Standard_LRS
az storage share-rm create -g $RG --storage-account $STORAGE -n $SHARE --quota 5
az containerapp env create -g $RG -n $ENV -l $LOC
az containerapp env storage set -g $RG -n $ENV --storage-name coachdata \
  --azure-file-account-name $STORAGE --azure-file-share-name $SHARE \
  --azure-file-account-key "$(az storage account keys list -g $RG -n $STORAGE --query '[0].value' -o tsv)" \
  --access-mode ReadWrite

# 3. 從原始碼建置並部署（雲端建置）
az containerapp up -g $RG -n $APP --environment $ENV --source . --ingress external --target-port 8130

# 4. 常駐 1 個副本、掛載 Azure Files（掛載需用 YAML：volumes + volumeMounts 指到 /app/data/real）
az containerapp update -g $RG -n $APP --min-replicas 1 --max-replicas 1
#    → 匯出 YAML、加上 volume 後 `az containerapp update --yaml app.yaml`

# 5. 金鑰與設定（由本人在自己的終端機執行，金鑰不貼到對話裡）
az containerapp secret set -g $RG -n $APP --secrets line-token=<…> line-user=<…> claude-key=<…>
az containerapp update -g $RG -n $APP --set-env-vars \
  COACH_LOG_AUTH=azure COACH_LOG_ALLOWED_USERS=<你的 email> \
  LINE_CHANNEL_ACCESS_TOKEN=secretref:line-token LINE_USER_ID=secretref:line-user ANTHROPIC_API_KEY=secretref:claude-key

# 6. 開啟內建登入（Microsoft 帳號），未登入就導向登入頁；健康檢查與 LINE webhook 例外
#    （Azure Portal → Container App → Authentication，或 az containerapp auth 指令）

# 7. 公開網址：設定 COACH_LOG_PUBLIC_URL=https://<app 網址>（LINE 訊息出現「看詳細」）；LINE webhook 指到 /webhook/line
```

## 第一個要驗證的風險：Garmin 會不會擋雲端登入

部署後第一件事：在線上版同步頁登入 Garmin。
- 成功 → 繼續第 7 步與第二階段。
- 被擋（429 或一直要求驗證）→ 改方案：同步留在本機（家裡的網路），只把建好的資料推上雲端顯示；或等登入憑證從本機帶上去（`data/real/.secrets/garmin` 上傳到 Azure Files）再試。

## 費用（以 Azure 官網計價為準）

1 個常駐的小容器（0.25 vCPU／0.5 GB）＋ 5 GB Azure Files ＋ Container Registry：每月約數美元到十幾美元。建立前先用 Azure 計價工具確認，並設定預算提醒。

## 第二階段：多人版

- 每人資料：`data/<使用者>/…`（Azure Files 子資料夾或 Blob），伺服器依登入者切換資料夾。
- LINE 綁定：使用者在網站拿綁定碼、傳給 LINE bot，webhook 記下 LINE user ID 與帳號的對應。
- 憑證加密：Key Vault 管理加密金鑰，Garmin 憑證加密後存放。
- 自動同步改成依使用者排程；Garmin 頻率限制要分散。
