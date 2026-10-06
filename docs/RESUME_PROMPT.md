# 續作提示詞

把下面整段貼給 Claude Code、Raycast AI 或 OpenAI Codex（不需要先前的對話紀錄）。

---

你要接手 GAE265 個人專題 **Coach Log**（2026-10-08 展示）。專案在 `~/Documents/Vibe-Coding/coach-log`，分支 `feat/integration-1008`。所有介面、文件、簡報都用臺灣正體中文。

產品流程：課前理解 Garmin Coach 課表 → 課後對照實績 → 長期趨勢 → 來源與限制。架構：本機 MCP 快照 → `build.py`（Python 標準函式庫，3.9 相容）計算與檢查 → `site/data/<real|demo>/site.json` → 靜態網站 `site/`（ES modules，無框架）。

**先讀，依序：**
1. `docs/HANDOFF.md`：現況、已知問題、不可提交的檔案、下一步。
2. `docs/DELIVERY.md`：網站、示範、簡報的交付與驗收清單。
3. `docs/PLAN.md`：範圍與決策；§6 是 schema 3 資料契約。
4. `README.md`、`docs/CHANGELOG.md`。
5. 改程式時再讀 `build.py`、`context_report.py`、`safecalc.py`、`site/js/`。

**確認現況（先不要改任何東西）：**
```bash
cd ~/Documents/Vibe-Coding/coach-log
git status --short && git log --oneline -6
python3 -m unittest discover -s tests      # 預期 49 項通過
python3 build.py --dataset demo            # 任何電腦都能跑
python3 build.py                           # 只有在有 data/real/ 的電腦能跑
node serve.mjs 8123                        # 開 http://localhost:8123/?data=demo
```

**必守原則：**
- Garmin 與 InBody 一律唯讀；不呼叫任何 set／create／delete／schedule／upload 類 MCP 工具，不重新設計登入。不讀取或輸出憑證，不嘗試從腳本直接啟動 MCP。
- 分層：原始快照（`data/<dataset>/raw/` ＋ manifest sha256）、程式計算（build.py）、規則判斷（context_report.py，只附加提醒）、AI 推論（`data/<dataset>/insights/*.json`）、個人觀察。數字由程式計算；AI 每句引用依據並通過 `python3 build.py`。build.py 只核對來源與綁定數值，不證明推論正確。
- 課前解說綁課表快照，必須在跑步前寫；跑後才寫的標回溯解說。同日只能是候選配對。沒有快照＝課表未知（不是休息、不是輕鬆跑）。缺值保留 null。
- 不以 InBody 推定單次表現的原因；不宣稱知道 Garmin 的排課理由。
- 不提交 `data/real/`、`site/data/`、`presentation/images/`、`presentation/*.pptx`；不要 `git add .`。不推送、不部署、不建立排程、不啟用付費 API。不可逆或對外公開的事先停下來問使用者。
- Documents 在 iCloud Drive：不要刪除資料夾再重建（會產生「raw 2」衝突副本）。

**從哪裡繼續：** `docs/HANDOFF.md` 的「下一位 AI 最適合先做的 3 件事」。
- 有 Garmin／InBody MCP（Claude Code）：可以擷取新快照，用 `scripts/add_snapshot.py` 登錄。
- 沒有 MCP（Raycast AI、Codex）：只做不需要新資料的工作——網站、測試、簡報腳本（`presentation/build_deck.js`），用 `--dataset demo` 驗證；需要真實資料的步驟留給 Claude Code，並在 HANDOFF 寫明。

**完成後：** 跑測試與兩個資料集的 build.py；在桌面與 375 px 檢查網站；更新 `docs/HANDOFF.md`（時間、狀態、測試結果、下一步）、`docs/CHANGELOG.md`（新增／修改／移除）、`docs/DELIVERY.md`；在 `feat/integration-1008` 建立範圍清楚的 commit（只加入檢查過的檔案）。
