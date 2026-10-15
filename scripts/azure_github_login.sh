#!/bin/bash
# Turn on Azure's built-in sign-in (GitHub) in front of the container app.
# First create a GitHub OAuth App at https://github.com/settings/developers → "New OAuth App":
#   Homepage URL                https://<app address>
#   Authorization callback URL  https://<app address>/.auth/login/github/callback
# then run this and paste the Client ID and a new client secret when asked.
# The secret is read without echo, stored only as a Container Apps secret, and never written to disk here.
# Any GitHub account can sign in, so the last step lets in only the GitHub username you give
# (COACH_LOG_ALLOWED_USERS). Until this script has run, that list holds a random placeholder and nobody gets in.
set -euo pipefail
RG="${RG:-GAE26528RG}"
APP="${APP:-coachlog}"

read -r -p "允許登入的 GitHub 帳號 [j3rryho]：" GITHUB_USER
GITHUB_USER="${GITHUB_USER:-j3rryho}"
read -r -p "GitHub OAuth App 的 Client ID：" CLIENT_ID
read -r -s -p "Client secret（輸入時不會顯示）：" CLIENT_SECRET
echo
[ -n "$CLIENT_ID" ] && [ -n "$CLIENT_SECRET" ] || { echo "✗ 兩個都要填" >&2; exit 1; }

az containerapp secret set -g "$RG" -n "$APP" --secrets "github-secret=$CLIENT_SECRET" -o none
unset CLIENT_SECRET
az containerapp auth github update -g "$RG" -n "$APP" --client-id "$CLIENT_ID" \
  --client-secret-name github-secret --yes -o none
az containerapp auth update -g "$RG" -n "$APP" --enabled true \
  --unauthenticated-client-action RedirectToLoginPage --redirect-provider github \
  --excluded-paths "/api/health,/webhook/line" --require-https true -o none
# only now that Azure checks sign-ins can a name on the list mean anything
az containerapp update -g "$RG" -n "$APP" --set-env-vars "COACH_LOG_ALLOWED_USERS=$GITHUB_USER" -o none
echo "✓ 完成：打開網站會先導到 GitHub 登入，只有 $GITHUB_USER 進得去（新版本約 1 分鐘後生效）"
