# 續作提示詞

把下面整段貼給 Claude Code、Raycast AI 或 OpenAI Codex（不需要先前的對話紀錄）。

---

你要接手一個 GAE265 個人專題：**Coach Log**，2026-10-08 簡報。專案在 `~/Documents/Vibe-Coding/coach-log`，分支 `feat/gae265-demo`。所有介面、文件、簡報都用臺灣正體中文。

**先讀這些檔案，依序：**
1. `docs/HANDOFF.md`：現況、已知問題、不可提交的檔案、下一步。
2. `docs/PLAN.md`：範圍、優先順序、架構決策與驗收標準。
3. `README.md`：啟動、資料流程、依據規則。
4. `docs/CHANGELOG.md`：做過什麼。
5. 需要改程式時再讀 `build.py`（標準函式庫，Python 3.9 相容）與 `site/js/`。

**確認現況（不要改任何東西）：**
```bash
cd ~/Documents/Vibe-Coding/coach-log
git status --short && git log --oneline -5
python3 -m unittest discover -s tests
python3 build.py --dataset demo     # 一定能跑
python3 build.py                    # 只有在有 data/real/ 的電腦能跑
```
再用 `node serve.mjs 8123`（或 `python3 -m http.server 8123 --directory site`）開 http://localhost:8123 看首頁、活動頁、身體組成、資料來源。

**原則（必守）：**
- Garmin 與 InBody 一律唯讀；不呼叫任何寫入、排程、刪除的 MCP 工具。
- 三層分開：原始快照（`data/<dataset>/raw/` ＋ manifest sha256）、程式計算（`build.py`）、AI 解讀（`data/<dataset>/insights/*.json`）。數字由程式計算；AI 解說每句都要引用依據，並通過 `python3 build.py`。
- AI 可以說明可能的訓練目的，不能宣稱知道 Garmin 的內部理由；不以 InBody 推定單次表現的原因。
- 不提交 `data/real/`、`site/data/site.json`、`presentation/images/`、`presentation/*.pptx`。不推送、不部署、不新增付費服務；遇到要公開或不可逆的事，先停下來問使用者。
- 不要動 `~/Documents/Vibe-Coding/running_page`（舊版 MVP）。

**從哪裡繼續：** 照 `docs/HANDOFF.md` 的「下一位 AI 最適合先做的 3 件事」。如果你沒有 Garmin／InBody MCP（例如在 Raycast AI 或 Codex），就只能做不需要新資料的工作：改網站、改測試、改簡報產生腳本（`presentation/build_deck.js`），並用 `--dataset demo` 驗證；需要真實資料的步驟留給有 MCP 的 Claude Code。

**完成後：** 跑測試與 `build.py`，在桌面與 375 px 寬度檢查網站，更新 `docs/HANDOFF.md`（時間、狀態、測試結果、下一步）與 `docs/CHANGELOG.md`，在 `feat/gae265-demo` 上建立範圍清楚的 commit。
