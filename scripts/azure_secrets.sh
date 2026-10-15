#!/bin/bash
# Copy the LINE settings in .env.local into the Azure container app's secrets. Values are never printed.
# The Claude API key is not copied: paste it on the online sync page, which checks it before saving it
# on Azure Files (one place to change it, so a stale copy here can never shadow a new one).
#   scripts/azure_secrets.sh             # resource group GAE26528RG, app coachlog
#   RG=… APP=… scripts/azure_secrets.sh  # other names
set -euo pipefail
RG="${RG:-GAE26528RG}"
APP="${APP:-coachlog}"
cd "$(dirname "$0")/.."
[ -f .env.local ] || { echo "✗ 找不到 .env.local" >&2; exit 1; }
. ./.env.local

secrets=()
envs=()
add() {  # add <ENV_NAME> <secret-name>: only names are printed
  local value="${!1:-}"
  [ -n "$value" ] || return 0
  secrets+=("$2=$value")
  envs+=("$1=secretref:$2")
  echo "  $1"
}
echo "從 .env.local 帶上去的設定（不顯示內容）："
add LINE_CHANNEL_ACCESS_TOKEN line-token
add LINE_CHANNEL_SECRET line-secret
add LINE_USER_ID line-user
[ ${#secrets[@]} -gt 0 ] || { echo "✗ .env.local 裡沒有 LINE 設定" >&2; exit 1; }

az containerapp secret set -g "$RG" -n "$APP" --secrets "${secrets[@]}" -o none
az containerapp update -g "$RG" -n "$APP" --set-env-vars "${envs[@]}" -o none
echo "✓ 完成：容器會用新設定重新啟動（約 1 分鐘）"
