"""deck03 → deck06（Azure 線上版）：deck04 的 Day 2 內容，加上 10/15 放上 Azure 之後要改的頁面。deck03 不動。

Run from the repo root (it reads presentation/images and presentation/qr-*.png):
    python3 presentation/decks/tools/make_deck06.py \
        presentation/decks/2026-10-08-day1/coachlog-deck03.pptx \
        presentation/decks/2026-10-15-azure/coachlog-deck06-azure.pptx
Then the short version, same slides as deck05 plus the Azure lessons slide:
    python3 presentation/decks/tools/make_deck05.py <deck06> <short> 256,271,275,276,277,279,278,272,273,274,270
Numbers on the slides (tests, line counts) are as of 10/15 13:45; update them here and rebuild.
"""
import re, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
z = zipfile.ZipFile(src)
files = {n: z.read(n) for n in z.namelist()}

def sub(name, old, new):
    x = files[name].decode()
    assert old in x, (name, old)
    files[name] = x.replace(old, new).encode()

# ── deck03 pages: date, Day 2 and Azure wording ──
sub('ppt/slides/slide1.xml', '2026-10-08', '2026-10-15')
sub('ppt/slides/slide15.xml', '2026-10-08', '2026-10-15')
sub('ppt/slideLayouts/slideLayout3.xml', 'GAE265 個人專題 · 2026-10-08', 'GAE265 個人專題 · 2026-10-15')
sub('ppt/slides/slide4.xml', '網站只在本機執行，沒有站內聊天', '網站放在 Azure（目前只開放本人）；示範版用合成資料，大家都能看；沒有站內聊天')  # the 。 is its own run
# usage flow, Day 2: before the run → after the run (sync, score, LINE) → the run in detail → long term.
# Order matters: some new texts are old texts of another card (活動頁, InBody…), so each card is rewritten before its text is reused.
for old, new in [('使用流程：課前 → 課後 → 趨勢 → 來源與限制', '使用流程：課前 → 跑完 → 課後 → 長期'),
                 ('Coach 課表步驟・原始', 'Coach 課表・白話一句'), ('步驟加總 vs 預估・程式', '課前 AI 解說（Claude）'),
                 ('課前 AI 解說與限制', '名詞頁：課表、心率區間'),
                 ('課後對照', '跑完通知'), ('活動頁', '同步・LINE'), ('三種配對狀態', 'Azure 每 15 分鐘同步'),
                 ('逐段計畫 vs 實際・程式', '執行分數・程式'), ('AI 訓後回顧', 'LINE 推播到手機、手錶'),
                 ('長期趨勢', '課後對照'), ('趨勢頁・身體組成', '活動頁'), ('訓練熱圖、今年 vs 去年', '逐段計畫 vs 實際・程式'),
                 ('夜間 HRV（只並排）', '跑步動態・Garmin 分數'), ('InBody 標準範圍與誤差', 'AI 練後解說・數字核對'),
                 ('來源與限制頁', '趨勢・身體組成・來源'), ('來源與限制', '長期與來源'), ('資料狀態與缺漏', '今年 vs 去年、夜間 HRV'),
                 ('情境提醒與停用原因', 'InBody 標準範圍與誤差')]:
    sub('ppt/slides/slide4.xml', f'<a:t>{old}</a:t>', f'<a:t>{new}</a:t>')
for old, new in [('登入在後端；不存密碼，只存加密憑證', '登入在後端；不存密碼，憑證存在 Azure Files'),
                 ('現在：Claude Code 本機產生 → 改為網站內呼叫', '網站內按鈕呼叫 Claude API'),
                 ('不碰登入、不直接呼叫 AI', '登入、同步、AI 經伺服器'),
                 ('10/15：加入登入', '現況：線上版只開放本人'),
                 ('每人只看自己的資料', '設計：每人只看自己的資料'),
                 ('已在本機完成：', '已完成：'),
                 ('資料管線、網站、附依據的 AI 解說（單一使用者）。', '資料管線、網站、附依據的 AI 解說、Garmin 網頁登入與同步、執行分數＋LINE。'),
                 ('　10/15：', '　10/15 上線 Azure：'),
                 ('網頁登入、網站內呼叫 LLM API、每人資料分開。', 'GitHub 登入、每 15 分鐘自動同步。')]:
    sub('ppt/slides/slide5.xml', old, new)
sub('ppt/slides/slide6.xml', 'Claude Code 撰寫', 'Claude API 撰寫')
sub('ppt/slides/slide5.xml', '連線：inbody-api-mcp', '本機 MCP 擷取後上傳')
sub('ppt/slides/slide5.xml', '跑步、運動紀錄、Coach 課表', '跑步、Coach 課表、賽事、HRV')
sub('ppt/slides/slide13.xml', '17 項 unittest 通過（標準函式庫）', '134 項 unittest 通過（標準函式庫）')
for old, new in [('AI 解說 3 份：含 10/8 Tempo 課前解說', 'AI 解說 5 份：課前與練後'),
                 ('10/15 前要做', '10/15 新增（已完成）'),
                 ('網頁登入：各自連結 Garmin／InBody', 'Garmin 網頁登入＋自動同步'),
                 ('網站內呼叫 LLM API 產生解說', '網站內呼叫 Claude API 寫解說'),
                 ('每人資料分開、可刪除', '執行分數，跑完傳 LINE'),
                 ('部署：先本機，雲端視隱私再決定', '部署：Azure（只開放本人）')]:
    sub('ppt/slides/slide14.xml', old, new)

# screenshots retaken 10/15 13:36 (presentation/capture.mjs on that build); the 10/14 ones are kept in
# presentation/decks/2026-10-15-day2/images-10-14/
files['ppt/media/image1.png'] = open('presentation/images/shot-mobile-home.png', 'rb').read()
for media, shot in (('image7', 'shot-trends-heatmap'), ('image8', 'shot-trends-monthly-hover'), ('image9', 'shot-trends-hrv-padded')):
    files[f'ppt/media/{media}.png'] = open(f'presentation/images/{shot}.png', 'rb').read()
# numbers from the 10/15 13:35 build (local history + the online copy), the same build the screenshots come from
for old, new in [('長期趨勢：1,481 筆活動與 90 晚 HRV', '長期趨勢：1,496 筆活動與 99 晚 HRV'),
                 ('603／693', '610／702'),
                 ('−106 km', '−133 km'),
                 ('今年 1/1–10/6 跑量 vs 去年同一段日期', '今年 1/1–10/15 跑量 vs 去年同一段日期')]:
    sub('ppt/slides/slide10.xml', old, new)

# ── table pages, built from the table on slide 11 ──
ROW_H = 548640

def table_slide(title, rows):
    x = files['ppt/slides/slide11.xml'].decode()
    x = x.replace('實測：Garmin Coach 資料能讀到什麼', title)
    trs = re.findall(r'<a:tr .*?</a:tr>', x, re.S)
    assert len(rows) <= len(trs), (title, len(rows), len(trs))
    keep = trs[:len(rows)]
    filled = []
    for tr, cells in zip(keep, rows):
        it = iter(cells)
        filled.append(re.sub(r'<a:t>[^<]*</a:t>', lambda m: f'<a:t>{next(it)}</a:t>', tr))
    start, end = x.index(trs[0]), x.index(trs[-1]) + len(trs[-1])
    x = x[:start] + ''.join(filled) + x[end:]
    frame = re.search(r'<p:graphicFrame>.*?<a:ext cx="(\d+)" cy="(\d+)"/>', x, re.S)
    cy = int(frame.group(2)) - ROW_H * (len(trs) - len(rows))
    x = x[:frame.start(2)] + str(cy) + x[frame.end(2):]
    return x.encode()

files['ppt/slides/slide16.xml'] = table_slide('Day 2：老師 10/8 的回饋，做了什麼', [
    ['回饋', '做了什麼', '在哪裡看'],
    ['登入介面', 'Garmin 網頁登入（含兩步驟驗證），密碼不存檔', '同步頁'],
    ['溫濕度、風速、風向', '每次跑步附氣溫、濕度、露點、風向風速；露點分級規則已刪除', '活動頁、LINE'],
    ['分數＋推播', '執行分數；同步到新的跑步就自動傳 LINE（手機、手錶已實測）', '首頁、LINE'],
    ['可讀性', '首頁一張分數卡：分數、一句總結、三個數字；時間軸標出偏離與沒跑到', '首頁、活動頁'],
    ['長期維護', '規則參數集中在 rules.json；同步保留原始回應，可重新轉換；134 項測試', '來源與限制頁'],
])
files['ppt/slides/slide17.xml'] = table_slide('執行分數：本站規則 vs Garmin 自己的分數', [
    ['跑步', '本站（rules.json v2）', 'Garmin Execution Score'],
    ['10/4 Base', '100%｜照課表完成', '96%'],
    ['10/5 Sprint', '80%｜7 趟衝刺都比課表快', '100%'],
    ['10/6 Base', '100%｜照課表完成', '96%'],
    ['10/8 Tempo', '38%｜只跑完 1 趟就停，沒跑到的時間算 0', '19%'],
    ['10/10 Base', '100%｜照課表完成', '99%'],
    ['10/12 Base', '99%｜11 圈中 1 圈心率偏高', '91%'],
])
files['ppt/slides/slide18.xml'] = table_slide('專題變化的原因（範圍）', [
    ['項目', 'Day 1 規劃（10/8）', '現在的做法與原因'],
    ['主軸', '課前看懂課表＋課後逐段對照', '轉向「跑完一眼看懂」：分數＋推播（老師回饋）'],
    ['天氣', '露點分級規則提醒', '刪掉分級，只呈現溫濕度、露點、風向風速'],
    ['登入 Garmin', 'Garmin、InBody 都在網頁登入', '先做 Garmin（主要資料來源）；InBody 延後'],
    ['資料擷取', 'Claude Code＋MCP 手動擷取', '網頁同步：每 15 分鐘自動；賽事、HRV 也自動抓'],
    ['AI', 'Claude Code 在本機產生解說', '網站內按鈕呼叫 Claude API，數字由程式核對'],
    ['部署', '先本機，雲端視隱私再決定', 'Azure Container Apps，只開放本人；資料在 Azure Files'],
    ['網站登入', '（沒有規劃）', 'GitHub 登入：學生帳號不能建立學校的 Microsoft 登入'],
])
files['ppt/slides/slide19.xml'] = table_slide('下一步：多人版（第二階段）', [
    ['要做的', '做法', '解決什麼'],
    ['每人資料分開', 'Azure Files 依登入者分資料夾（或 Blob）', '多人共用一個網站，資料不混在一起'],
    ['LINE 綁定', '網站給綁定碼，傳給 LINE bot（webhook）', '每個人只收到自己的通知'],
    ['憑證加密', 'Key Vault 保管加密金鑰', 'Garmin 登入憑證加密後才存'],
    ['同步排程', '依使用者錯開同步時間', '避開 Garmin 頻率限制（10/15 已遇到 429）'],
    ['登入方式', 'GitHub；或請學校建立 Microsoft 登入', '學生角色不能建立應用程式註冊'],
    ['只留一個網址', '示範資料也搬上 Azure', '收掉 Vercel 示範版'],
    ['InBody 網頁登入', '像 Garmin 一樣在網頁登入', '現在線上的 InBody 是從本機上傳的'],
])
files['ppt/slides/slide20.xml'] = table_slide('解決方案：用了哪些技術', [
    ['功能', '技術', '說明'],
    ['網頁介面', 'HTML／CSS／JavaScript（無框架）', '手機與電腦都能用；圖表用 SVG 自己畫'],
    ['伺服器', 'Python 標準函式庫 http.server', '登入、同步、LINE、AI 都是網頁按鈕；本機雲端同一份程式'],
    ['雲端部署', 'Docker → Azure Container Registry → Container Apps', '常駐 1 個容器；資料在 Azure Files 不遺失'],
    ['網站登入', 'Container Apps 內建驗證（GitHub）＋允許名單', '只有本人進得來；比對 GitHub 帳號名稱'],
    ['讀 Garmin 資料', 'python-garminconnect＋fitparse（只讀）', '活動、天氣、FIT、課表、賽事、HRV'],
    ['資料管線與分數', 'build.py（標準函式庫）＋rules.json', '快照＋sha256；分數規則集中在一個檔案'],
    ['推播與 AI', 'LINE Messaging API；Claude API（Sonnet 5.5）', '分數傳到手機、手錶；AI 只用算好的數字'],
])
files['ppt/slides/slide23.xml'] = table_slide('Code Review：程式怎麼分工', [
    ['檔案', '做什麼', '看點'],
    ['build.py（1,677 行）＋rules.json', '快照 → 核對 → 計算分數 → site.json', '標準函式庫；規則參數都在 rules.json'],
    ['sync.py（939 行）', 'Garmin 登入、同步、歷史回補', '只讀；原始回應另存，經緯度先刪'],
    ['server.py（570 行）', '網頁按鈕的 API、自動同步、登入守門', '無允許名單不啟動；比對 GitHub 帳號'],
    ['ai.py（445 行）', 'Claude API 解說與數字核對', 'AI 寫出不在清單上的數字就不發布'],
    ['site/js（3,986 行）', '網頁畫面（沒有用框架）', '桌面、手機、深色模式都檢查過'],
    ['Dockerfile＋deploy／scripts', '容器映像檔與 Azure 設定', '映像檔不含資料與金鑰；金鑰用腳本帶上'],
    ['tests（134 項）', '建置、分數、同步、LINE、AI、容器守門', '不連網，外部服務用替身測'],
])
files['ppt/slides/slide24.xml'] = table_slide('Azure 上線：踩過的坑與解法', [
    ['問題', '原因', '解法'],
    ['學校帳號不能做 Microsoft 登入', '學生角色不能建立應用程式註冊', 'GitHub 登入（一樣是 Azure 內建驗證）'],
    ['GitHub 登入後還是 401', 'Azure 給的名稱欄位是空的；顯示名稱誰都能改', '只比對 GitHub 帳號（login）＋允許名單'],
    ['網頁卡在「載入中…」', 'HTTP/1.0 每次斷線；經過登入層約 1/3 請求回 500', 'HTTP/1.1 保持連線：20 個並發全成功'],
    ['不能用受控識別拉映像檔', '角色指派有條件限制（ABAC）', '用倉庫管理帳號，密碼直接存成 secret'],
    ['Garmin 會不會擋雲端登入', '前兩種登入方式回 429', '第三種成功；之後只用憑證，免輸密碼'],
    ['第一次同步一次傳 6 則 LINE', '兩週內的跑步都算「新的」', '只通知 24 小時內跑完的跑步'],
    ['線上版一開始沒有歷史', '同步只抓 14 天，趨勢沒得比', '本機歷史驗證後上傳；加「抓完整歷史」'],
])

# ── wiring: the new slides use slide 11's layout; 279 (lessons) goes between the flow and Code Review ──
NEW = (16, 17, 18, 19, 20, 21, 22, 23, 24)
layout = re.search(r'<Relationship [^>]*slideLayout[^>]*/>', files['ppt/slides/_rels/slide11.xml.rels'].decode()).group(0)
rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/'
        f'package/2006/relationships">{layout}</Relationships>').encode()
for n in NEW:
    files[f'ppt/slides/_rels/slide{n}.xml.rels'] = rels
ct = files['[Content_Types].xml'].decode()
for n in NEW:
    ct = ct.replace('</Types>', f'<Override PartName="/ppt/slides/slide{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>')
files['[Content_Types].xml'] = ct.encode()
pr = files['ppt/_rels/presentation.xml.rels'].decode()
for rid, n in (('rId22', 16), ('rId23', 17), ('rId24', 18), ('rId25', 19), ('rId26', 20), ('rId27', 21), ('rId28', 22), ('rId29', 23), ('rId30', 24)):
    assert f'Id="{rid}"' not in pr
    pr = pr.replace('</Relationships>', f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{n}.xml"/></Relationships>')
files['ppt/_rels/presentation.xml.rels'] = pr.encode()
p = files['ppt/presentation.xml'].decode()
p = p.replace('<p:sldId id="256" r:id="rId2"/>', '<p:sldId id="256" r:id="rId2"/><p:sldId id="271" r:id="rId22"/>')
p = p.replace('<p:sldId id="262" r:id="rId9"/>', '<p:sldId id="262" r:id="rId9"/><p:sldId id="272" r:id="rId23"/>')
p = p.replace('<p:sldId id="267" r:id="rId15"/>', '<p:sldId id="267" r:id="rId15"/><p:sldId id="273" r:id="rId24"/><p:sldId id="274" r:id="rId25"/>')
p = p.replace('<p14:sldId id="267"/>', '<p14:sldId id="267"/><p14:sldId id="273"/><p14:sldId id="274"/>')
p = p.replace('<p14:sldId id="256"/>', '<p14:sldId id="256"/><p14:sldId id="271"/>')
p = p.replace('<p14:sldId id="262"/>', '<p14:sldId id="262"/><p14:sldId id="272"/>')
# technology, deployment, flow, Azure lessons, Code Review open the 系統設計 section, before the architecture slide
p = p.replace('<p:sldId id="259" r:id="rId6"/>', '<p:sldId id="275" r:id="rId26"/><p:sldId id="276" r:id="rId27"/><p:sldId id="277" r:id="rId28"/><p:sldId id="279" r:id="rId30"/><p:sldId id="278" r:id="rId29"/><p:sldId id="259" r:id="rId6"/>')
p = p.replace('<p14:sldId id="259"/>', '<p14:sldId id="275"/><p14:sldId id="276"/><p14:sldId id="277"/><p14:sldId id="279"/><p14:sldId id="278"/><p14:sldId id="259"/>')
assert p.count('"279"') == 2 and p.count('"271"') == 2
files['ppt/presentation.xml'] = p.encode()
if 'docProps/app.xml' in files:
    files['docProps/app.xml'] = re.sub(r'<Slides>\d+</Slides>', f'<Slides>{len(re.findall(r"<p:sldId ", p))}</Slides>', files['docProps/app.xml'].decode()).encode()

files['ppt/media/qr-line.png'] = open('presentation/qr-line.png', 'rb').read()
# the share link's QR carries its token, so it is not in git: make it with qr.swift from the link on the 同步 page
files['ppt/media/qr-share.png'] = open('presentation/qr-share.png', 'rb').read()
ct = files['[Content_Types].xml'].decode()
if 'Extension="png"' not in ct:
    ct = ct.replace('<Default ', '<Default Extension="png" ContentType="image/png"/><Default ', 1)
files['[Content_Types].xml'] = ct.encode()
sz = re.search(r'<p:sldSz cx="(\d+)" cy="(\d+)"', files['ppt/presentation.xml'].decode())
W, H = int(sz.group(1)), int(sz.group(2))
RIGHT = W - 731520  # same margin as the title's left edge

def _text(sid, x, y, cx, cy, lines, align, name='QR caption'):
    paras = ''.join(
        f'<a:p><a:pPr algn="{align}"><a:spcBef><a:spcPts val="{200 if i else 0}"/></a:spcBef></a:pPr><a:r><a:rPr lang="zh-TW" altLang="en-US" sz="{sz}"{" b=\"1\"" if bold else ""} dirty="0">'
        f'<a:solidFill><a:schemeClr val="{clr}"/></a:solidFill></a:rPr><a:t>{t}</a:t></a:r></a:p>'
        for i, (t, sz, bold, clr) in enumerate(lines))
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="b"><a:noAutofit/></a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')

def _card(x, y, size, slot=0):
    pad = 70000
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{902 + 10 * slot}" name="QR card {slot}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{size}" cy="{size}"/></a:xfrm><a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val 6000"/></a:avLst></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p></p:txBody></p:sp>'
            f'<p:pic><p:nvPicPr><p:cNvPr id="{900 + 10 * slot}" name="QR code {slot}" descr="QR code"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="rIdQR{slot}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{x + pad}" y="{y + pad}"/><a:ext cx="{size - 2 * pad}" cy="{size - 2 * pad}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')

SHARE = [('掃描看我的真實資料', 1200, True, 'bg1'), ('唯讀・不用登入・到 10/22', 1000, False, 'bg2'), ('Coach Log 線上版', 900, False, 'bg2')]
BOT = [('先加入 LINE bot', 1200, True, 'bg1'), ('等一下一起收跑後通知', 1000, False, 'bg2'), ('Coach-Log・@358lslxt', 900, False, 'bg2')]

def add_qr(n, image, LINES, slot=0):
    """slot 0 on the cover: right of the screenshot, bottom on its bottom; slot 1 on the cover: stacked above it;
    on the closing slide: at the right margin, bottom on the footer line, caption to its left."""
    rel = f'ppt/slides/_rels/slide{n}.xml.rels'
    files[rel] = files[rel].decode().replace('</Relationships>', f'<Relationship Id="rIdQR{slot}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{image}"/></Relationships>').encode()
    name = f'ppt/slides/slide{n}.xml'
    x = files[name].decode()
    if n == 1:  # cover: a column right of the screenshot (its group spans x 7.13M–9.83M, bottom 6.28M on the slide)
        left = 9830000 + 300000
        size = RIGHT - left
        top = 6280000 - size - slot * (size + 820000 + 300000)
        add = _text(901 + 10 * slot, left, top - 820000, size + 200000, 760000, LINES, 'l', f'QR caption {slot}') + _card(left, top, size, slot)
    else:     # closing slide: card at the right margin, bottom on the footer line, caption to its left
        size = 1300000
        top = 5120640 + 365760 - size
        add = _card(RIGHT - size, top, size, slot) + _text(901 + 10 * slot, RIGHT - size - 2700000, top, 2500000, 760000, LINES, 'r', f'QR caption {slot}')
    i = x.rindex('</p:spTree>')
    files[name] = (x[:i] + add + x[i:]).encode()

# ── drawn pages (px on a 2000-wide canvas → EMU) ──
PX = 6096
BOLD = ' b="1"'
_ids = iter(range(1000, 1300))

def _box(x, y, w, h, fill, lines, dashed=False):
    sid = next(_ids)
    fill_xml = '<a:noFill/>' if fill is None else f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>'
    ln = (f'<a:ln w="15875"><a:solidFill><a:srgbClr val="7A786F"/></a:solidFill><a:prstDash val="dash"/></a:ln>' if dashed
          else '<a:ln><a:noFill/></a:ln>')
    paras = ''.join(
        f'<a:p><a:pPr algn="l"><a:spcBef><a:spcPts val="{300 if i else 0}"/></a:spcBef></a:pPr><a:r><a:rPr lang="zh-TW" altLang="en-US" sz="{sz}"{BOLD if b else ""} dirty="0">'
        f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill></a:rPr><a:t>{t}</a:t></a:r></a:p>'
        for i, (t, sz, b, c) in enumerate(lines))
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="box {sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x*PX}" y="{y*PX}"/><a:ext cx="{w*PX}" cy="{h*PX}"/></a:xfrm>'
            f'<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val {4000 if dashed else 9000}"/></a:avLst></a:prstGeom>{fill_xml}{ln}</p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="{18*PX}" tIns="{14*PX}" rIns="{14*PX}" bIns="{12*PX}" anchor="t"><a:noAutofit/></a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')

def _arrow(x1, y1, x2, y2, label=None, lx=None, ly=None, lw=260):
    sid = next(_ids)
    flip = (' flipH="1"' if x2 < x1 else '') + (' flipV="1"' if y2 < y1 else '')
    out = (f'<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="{sid}" name="arrow {sid}"/><p:cNvCxnSpPr/><p:nvPr/></p:nvCxnSpPr>'
           f'<p:spPr><a:xfrm{flip}><a:off x="{min(x1, x2)*PX}" y="{min(y1, y2)*PX}"/><a:ext cx="{abs(x2-x1)*PX}" cy="{abs(y2-y1)*PX}"/></a:xfrm>'
           f'<a:prstGeom prst="straightConnector1"><a:avLst/></a:prstGeom><a:ln w="19050"><a:solidFill><a:srgbClr val="52514E"/></a:solidFill>'
           f'<a:tailEnd type="triangle" w="med" len="med"/></a:ln></p:spPr></p:cxnSp>')
    if label:
        out += _box(lx, ly, lw, 40, None, [(label, 1100, False, '52514E')])
    return out

def drawn_slide(title, shapes):
    x = files['ppt/slides/slide11.xml'].decode().replace('實測：Garmin Coach 資料能讀到什麼', title)
    x = re.sub(r'<p:graphicFrame>.*?</p:graphicFrame>', '', x, flags=re.S)
    i = x.rindex('</p:spTree>')
    return (x[:i] + shapes + x[i:]).encode()

W_, L_, M_, B_ = 'FFFFFF', 'E8F1EE', 'D6D3CB', 'DCE7F2'
DARK, SOFT = '1A1A18', '52514E'
# deployment: everything that runs on Azure inside one dashed box; the services it calls on the right
files['ppt/slides/slide21.xml'] = drawn_slide('部署方式：系統怎麼跑起來', ''.join([
    _box(440, 215, 840, 600, None, [('Azure（學校訂閱）：一個 Container App', 1300, True, SOFT)], dashed=True),
    _box(70, 280, 260, 200, '1C2B26', [('瀏覽器', 1600, True, W_), ('手機或電腦', 1150, False, M_), ('目標用戶在這裡操作', 1150, False, M_)]),
    _box(480, 290, 300, 200, '2F5F8F', [('內建登入（GitHub）', 1400, True, W_), ('Container Apps 驗證', 1150, False, B_), ('只放行允許名單', 1150, False, B_)]),
    _box(900, 290, 340, 200, '3B7B69', [('伺服器容器', 1600, True, W_), ('server.py・常駐 1 個', 1150, False, L_), ('每 15 分鐘自動同步', 1150, False, L_)]),
    _box(480, 590, 300, 190, '54514C', [('Container Registry', 1300, True, W_), ('映像檔（Docker）', 1150, False, M_), ('不含資料與金鑰', 1150, False, M_)]),
    _box(900, 590, 340, 190, 'F1EFE9', [('Azure Files（掛在容器）', 1300, True, DARK), ('快照、Garmin 登入憑證', 1100, False, SOFT), ('Claude 金鑰（env.local）', 1100, False, SOFT), ('LINE 金鑰另存 secret', 1100, False, SOFT)]),
    _box(70, 590, 260, 190, 'F1EFE9', [('你的筆電（開發）', 1300, True, DARK), ('Docker 建置映像檔', 1100, False, SOFT), ('az CLI 部署、跑測試', 1100, False, SOFT), ('本機版也照樣能跑', 1100, False, SOFT)]),
    _box(1370, 215, 560, 150, '54514C', [('Garmin Connect（雲端）', 1500, True, W_), ('活動・FIT・課表・賽事・HRV，只讀', 1150, False, M_)]),
    _box(1370, 395, 560, 150, '4A3AA7', [('Claude API（Sonnet 5.5）', 1500, True, W_), ('課前與練後解說；數字由程式核對', 1150, False, 'DCD8F3')]),
    _box(1370, 575, 560, 150, '2E8B57', [('LINE Messaging API', 1500, True, W_), ('Flex 訊息：分數＋一句總結＋看詳細', 1150, False, L_)]),
    _box(1370, 790, 560, 120, '1C2B26', [('手機 LINE → Garmin 手錶', 1500, True, W_), ('跑完收到通知，再點進網站看詳細', 1150, False, M_)]),
    _box(70, 860, 280, 110, 'F1EFE9', [('GitHub', 1400, True, DARK), ('程式碼（不含真實資料）', 1100, False, SOFT)]),
    _arrow(330, 380, 480, 380, 'HTTPS', 332, 335, 130),
    _arrow(780, 390, 900, 390, '放行', 800, 345, 90),
    _arrow(1070, 490, 1070, 590, '讀寫', 1085, 520, 90),
    _arrow(330, 685, 480, 685, '推送', 338, 640, 100),
    _arrow(780, 600, 900, 490, '拉映像檔', 690, 525, 150),
    _arrow(1240, 320, 1370, 290),
    _arrow(1240, 400, 1370, 470),
    _arrow(1240, 470, 1370, 650),
    _arrow(1650, 725, 1650, 790),
    _arrow(200, 780, 200, 860, '推送程式碼', 212, 800, 170),
]))

# after the run: watch → automatic sync on Azure → score → LINE → details; where the keys live
steps = [('① 跑完', '從手錶的 Coach 課表開始跑；手錶上傳到 Garmin Connect', '54514C', M_),
         ('② 自動同步', 'Azure 上的伺服器每 15 分鐘檢查一次；也能按「同步 Garmin」', '3B7B69', L_),
         ('③ 算分數', '下載 FIT 檔，逐圈比對課表目標（rules.json）', '1C2B26', M_),
         ('④ LINE 推播', '24 小時內跑完的新跑步才傳：分數＋一句總結', '2E8B57', L_),
         ('⑤ 看詳細', '點 LINE 的「看詳細」開網站（GitHub 登入），看逐段對照與 AI 解說', '4A3AA7', 'DCD8F3')]
flow = ''
for k, (t1, t2, fill, sub_) in enumerate(steps):
    x = 90 + k * 370
    flow += _box(x, 250, 320, 230, fill, [(t1, 1700, True, W_), (t2, 1200, False, sub_)])
    if k < 4:
        flow += _arrow(x + 320, 365, x + 370, 365)
flow += _box(90, 560, 880, 270, 'F1EFE9', [
    ('金鑰放在哪裡', 1500, True, DARK),
    ('LINE token 與 user ID：Container Apps secret', 1200, False, SOFT),
    ('（從電腦的 .env.local 用腳本帶上，不經過網頁）', 1200, False, SOFT),
    ('Claude API key：同步頁貼上，先驗證才存進 Azure Files', 1200, False, SOFT),
    ('Garmin：密碼不存，只存登入憑證（Azure Files）', 1200, False, SOFT)])
flow += _box(1030, 560, 880, 270, 'F1EFE9', [
    ('什麼時候用到 Claude API', 1500, True, DARK),
    ('按「產生 AI 解說」時，或打開「AI 自動解說」後同步時', 1200, False, SOFT),
    ('自動解說只寫今明兩天的課前解說、24 小時內的新跑步', 1200, False, SOFT),
    ('分數、總結、LINE 通知都是程式做的，不需要 AI', 1200, False, SOFT),
    ('AI 只拿到程式算好的數字，核對後才發布（Sonnet 5.5）', 1200, False, SOFT)])
flow += _box(90, 865, 1820, 90, None, [('Garmin 不會主動通知第三方網站，所以伺服器要定時同步：活動與課表每 15 分鐘、賽事每天、HRV 每 6 小時；容器常駐 1 個副本。', 1200, False, SOFT)])
files['ppt/slides/slide22.xml'] = drawn_slide('跑完之後：從手錶到 LINE 通知', flow)

x19 = files['ppt/slides/slide19.xml'].decode()
i19 = x19.rindex('</p:spTree>')
note = _text(950, 548640, 5650000, W - 2 * 548640, 600000, [
    ('同一套程式、兩種跑法：本機版（給會架環境的人，資料不離開自己的電腦）；Azure 線上版（10/15 上線，目前只開放本人）。', 1400, True, 'tx1')], 'l')
files['ppt/slides/slide19.xml'] = (x19[:i19] + note + x19[i19:]).encode()

add_qr(1, 'qr-line.png', BOT)
add_qr(1, 'qr-share.png', SHARE, slot=1)
add_qr(15, 'qr-share.png', SHARE)  # read-only share link (no sign-in), the same QR as on the cover

with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as out:
    out.writestr('[Content_Types].xml', files.pop('[Content_Types].xml'))
    for n, b in files.items():
        out.writestr(n, b)
print('wrote', dst)
