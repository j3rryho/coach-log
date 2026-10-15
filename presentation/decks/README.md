# 簡報總覽

所有簡報（pptx）與 PDF 都放在這裡，依場次分資料夾。簡報裡有真實訓練資料的截圖與數字，所以 **pptx、PDF 和舊講稿都不進 git**（`presentation/.gitignore`），進 git 的只有這份索引和 `tools/` 裡產生簡報的腳本。

**現在要用的是 `2026-10-15-azure/`**：Azure 線上版上線後的版本。

## 各場次

| 資料夾 | 檔案 | 頁數 | 用途 | 逐字稿 |
|---|---|---|---|---|
| `2026-10-15-azure/` | `coachlog-deck06-azure.pptx`＋`.pdf` | 24 | **完整版（最新）**：deck04 的內容，技術棧、部署、流程、Code Review、架構、範圍、下一步改成 Azure 版，加一頁「Azure 上線：踩過的坑與解法」 | 回答問題用 |
|  | `coachlog-deck06-azure-demo.pptx`＋`.pdf` | 8 | **先 Demo 再講改變（老師要的順序）**：封面、使用流程、系統架構、老師回饋、範圍變化、部署、Code Review、結尾 | [`script-azure-demo-first.md`](../script-azure-demo-first.md)（Demo 3:45、簡報 1:29） |
|  | `coachlog-deck06-azure-short.pptx`＋`.pdf` | 11 | **精簡版（最新）**：deck05 的 10 頁＋「踩過的坑」 | [`script-azure-7min.md`](../script-azure-7min.md)（7 分鐘，線上版 Demo） |
| `2026-10-15-day2/` | `coachlog-deck04-day2.pptx`＋`.pdf` | 23 | Day 2 完整版（本機版） | — |
|  | `coachlog-deck05-day2-short.pptx`＋`.pdf` | 10 | **Day 2 實際使用**（7 分鐘） | [`script-day2-7min.md`](../script-day2-7min.md)、[`day2-demo-runsheet.md`](../day2-demo-runsheet.md) |
| `2026-10-08-day1/` | `coachlog-deck03.pptx`＋`.pdf` | 15 | **Day 1 實際使用**（5 分鐘） | [`script-day1-5min.md`](../script-day1-5min.md) |
|  | `coachlog-deck02.pptx`＋`.pdf` | 14 | Day 1 中間版 | — |
|  | `coachlog-deck01.pptx` | 14 | Day 1 第一份手動修改版（10/8 09:51） | [`script-deck01.md`](../script-deck01.md) |
|  | `2026-10-08-project-demo.pptx`＋`.pdf` | 12 | `build_deck.js` 產生的版本 | [`script-pptx.md`](../script-pptx.md)、[`speaker-notes.md`](../speaker-notes.md) |
|  | `2026-10-08-project-demo01.pptx` | 12 | 上面那份的另一個版本（內容不同，兩份都留） | — |
| `2026-10-06-v1/` | `2026-10-06-v1-project-demo.pptx`、`2026-10-06-v1-speaker-notes.md`、`images-v1/` | 12 | 10/6 早上的第一版（原本的 `presentation/archive/`） | 資料夾內 |

其他：
- HTML 版簡報 `presentation/coach-log-slides.html` 留在原處（它引用 `presentation/images/` 的截圖），逐字稿是 [`script-html.md`](../script-html.md)。
- 家目錄還有一份 `~/coachlog-deck01.pptx`，和這裡的 `coachlog-deck01.pptx` 內容完全相同（10/15 比對過），沒有移動。
- `presentation/build_deck.js` 重跑時，輸出仍會寫到 `presentation/2026-10-08-project-demo.pptx`（舊位置）。

## 版本關係

```
build_deck.js → 2026-10-08-project-demo（12 頁）
deck01（14 頁）→ deck02 → deck03（Day 1 用）
deck03 ─ tools/make_deck04.py → deck04（Day 2 完整版）─ tools/make_deck05.py → deck05（Day 2 用）
deck03 ─ tools/make_deck06.py → deck06-azure（完整版）─ tools/make_deck05.py → deck06-azure-short
```

deck04 以後都是用腳本從 deck03 產生，deck03 本身不改。要改內容就改腳本再重跑，不要手動改產生出來的 pptx，否則下次重跑會被蓋掉。

## 重新產生最新版（在專案根目錄執行）

```bash
python3 presentation/decks/tools/make_deck06.py presentation/decks/2026-10-08-day1/coachlog-deck03.pptx presentation/decks/2026-10-15-azure/coachlog-deck06-azure.pptx
```

```bash
python3 presentation/decks/tools/make_deck05.py presentation/decks/2026-10-15-azure/coachlog-deck06-azure.pptx presentation/decks/2026-10-15-azure/coachlog-deck06-azure-short.pptx 256,271,275,276,277,279,278,272,273,274,270
```

「先 Demo」那份（照給的順序排，不照原本順序）：

```bash
python3 presentation/decks/tools/make_deck05.py presentation/decks/2026-10-15-azure/coachlog-deck06-azure.pptx presentation/decks/2026-10-15-azure/coachlog-deck06-azure-demo.pptx 256,268,259,271,273,276,278,270 --in-this-order
```

最後那串數字是要保留的投影片 id：封面、回饋、技術、部署、流程、踩過的坑、Code Review、分數、範圍、下一步、結尾。PDF 用 PowerPoint 開檔後「另存為 PDF」。投影片上的測試數、行數是 10/15 13:45 的數字，要更新就改 `make_deck06.py`。

QR：封面下面是 LINE bot（`presentation/qr-line.png`），封面上面和結尾頁是唯讀分享連結（`presentation/qr-share.png`，**不進 git**，因為圖裡就是分享連結的隨機碼）。換新連結或過期後，從線上版同步頁複製新網址，用 CoreImage 重做這張圖（10/15 用的是一支小 Swift 腳本：`CIQRCodeGenerator`，糾錯等級 M，整數倍放大到約 1200 px），再重跑上面的指令。

截圖：封面與趨勢頁 4 張在 10/15 13:36 重截（`presentation/capture.mjs`，用本機歷史＋線上版合併的資料建置）；10/14 的舊截圖留在 `2026-10-15-day2/images-10-14/`，deck04 是用它們做的。

`make_deck04.py` 是 10/15 早上產生 deck04 時的版本，留著對照；它讀的 deck03 路徑寫在命令列參數，現在要改用上面的新位置。
