"""deck03 → deck04（Day 2）：改字、加兩張表格頁。deck03 不動。"""
import re, sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
z = zipfile.ZipFile(src)
files = {n: z.read(n) for n in z.namelist()}

def sub(name, old, new):
    x = files[name].decode()
    assert old in x, (name, old)
    files[name] = x.replace(old, new).encode()

sub('ppt/slides/slide1.xml', '2026-10-08', '2026-10-15')
sub('ppt/slides/slide15.xml', '2026-10-08', '2026-10-15')
sub('ppt/slideLayouts/slideLayout3.xml', 'GAE265 個人專題 · 2026-10-08', 'GAE265 個人專題 · 2026-10-15')
sub('ppt/slides/slide5.xml', '登入在後端；不存密碼，只存加密憑證', '登入在後端；不存密碼，憑證限本人讀取')
for old, new in [('現在：Claude Code 本機產生 → 改為網站內呼叫', '10/15：網站內按鈕呼叫 Claude API'),
                 ('不碰登入、不直接呼叫 AI', '登入、同步、AI 經本機伺服器'),
                 ('10/15：加入登入', '現況：單人本機版'),
                 ('每人只看自己的資料', '設計：每人只看自己的資料'),
                 ('網頁登入、網站內呼叫 LLM API、每人資料分開。', 'Garmin 網頁登入與同步、網站內呼叫 Claude API、執行分數＋LINE。')]:
    sub('ppt/slides/slide5.xml', old, new)
sub('ppt/slides/slide13.xml', '17 項 unittest 通過（標準函式庫）', '104 項 unittest 通過（標準函式庫）')
for old, new in [('10/15 前要做', '10/15 新增（已完成）'),
                 ('網頁登入：各自連結 Garmin／InBody', 'Garmin 網頁登入＋同步按鈕'),
                 ('網站內呼叫 LLM API 產生解說', '網站內呼叫 Claude API 寫練後回顧'),
                 ('每人資料分開、可刪除', '執行分數，同步後傳 LINE 到手機'),
                 ('部署：先本機，雲端視隱私再決定', '部署：目前本機；雲端是下一步')]:
    sub('ppt/slides/slide14.xml', old, new)

# 10/14 data: cover screenshot with the score card; trend numbers from site.json (trends, hrv)
files['ppt/media/image1.png'] = open('presentation/images/shot-mobile-home.png', 'rb').read()
for media, shot in (('image7', 'shot-trends-heatmap'), ('image8', 'shot-trends-monthly-hover'), ('image9', 'shot-trends-hrv-padded')):
    files[f'ppt/media/{media}.png'] = open(f'presentation/images/{shot}.png', 'rb').read()
for old, new in [('長期趨勢：1,481 筆活動與 90 晚 HRV', '長期趨勢：1,495 筆活動與 98 晚 HRV'),
                 ('603／693', '609／701'),
                 ('−106 km', '−124 km'),
                 ('今年 1/1–10/6 跑量 vs 去年同一段日期', '今年 1/1–10/14 跑量 vs 去年同一段日期')]:
    sub('ppt/slides/slide10.xml', old, new)

ROW_H = 548640

def table_slide(title, rows):
    x = files['ppt/slides/slide11.xml'].decode()
    x = x.replace('實測：Garmin Coach 資料能讀到什麼', title)
    trs = re.findall(r'<a:tr .*?</a:tr>', x, re.S)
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
    ['分數＋推播', '執行分數；同步到新的跑步就自動傳 LINE（手機已實測）', '首頁、LINE'],
    ['可讀性', '首頁一張分數卡：分數、一句總結、三個數字；時間軸標出偏離與沒跑到', '首頁、活動頁'],
    ['長期維護', '規則參數集中在 rules.json；同步保留原始回應，可重新轉換；104 項測試', '來源與限制頁'],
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
    ['項目', 'Day 1 規劃（10/8）', 'Day 2 實際與原因'],
    ['主軸', '課前看懂課表＋課後逐段對照', '轉向「跑完一眼看懂」：分數＋推播（老師回饋）'],
    ['天氣', '露點分級規則提醒', '刪掉分級，只呈現溫濕度、露點、風向風速'],
    ['登入', 'Garmin、InBody 都在網頁登入', '先做 Garmin（主要資料來源）；InBody 延後'],
    ['資料擷取', 'Claude Code＋MCP 手動擷取', '網頁同步按鈕（終端機不能當介面）'],
    ['AI', 'Claude Code 在本機產生解說', '網站內按鈕呼叫 Claude API，數字由程式核對'],
    ['部署', '先本機，雲端視隱私再決定', '仍是本機：涉及健康資料，雲端待決定'],
])
files['ppt/slides/slide19.xml'] = table_slide('下一步：照原設計做成多人版（Azure）', [
    ['元件', 'Azure 服務', '解決什麼'],
    ['網站＋登入', 'Static Web Apps', '公開網址；內建帳號登入'],
    ['登入、同步、LINE、AI', 'Functions（HTTP）', '手機連得到；LINE 訊息可以「看詳細」'],
    ['跑完自動通知', 'Functions（計時器）', '每 15 分鐘檢查新的跑步，不用按同步'],
    ['每人資料與 LINE 綁定', 'Blob＋Table Storage', '每人資料分開；Garmin 帳號對應 LINE'],
    ['憑證與金鑰', 'Key Vault', '加密保管每個人的 Garmin 登入憑證'],
    ['維運', 'Application Insights＋GitHub Actions', '監控錯誤；推送就自動測試與部署'],
])
files['ppt/slides/slide20.xml'] = table_slide('解決方案：用了哪些技術', [
    ['功能', '技術', '說明'],
    ['網頁介面', 'HTML／CSS／JavaScript（無框架）', '手機與電腦都能用；圖表用 SVG 自己畫'],
    ['本機伺服器', 'Python 標準函式庫 http.server', '登入、同步、LINE、AI 都是網頁按鈕'],
    ['讀 Garmin 資料', 'python-garminconnect＋fitparse', '只讀：活動、天氣、FIT 檔、Coach 課表'],
    ['資料管線與分數', 'build.py（標準函式庫）＋rules.json', '快照＋sha256；分數規則集中在一個檔案'],
    ['跑後推播', 'LINE Messaging API（Flex Message）', '分數與一句總結傳到手機、手錶'],
    ['AI 回顧', 'Claude API（Sonnet 5.5）＋JSON Schema', 'AI 只用程式算好的數字，逐一核對'],
])

layout = re.search(r'<Relationship [^>]*slideLayout[^>]*/>', files['ppt/slides/_rels/slide11.xml.rels'].decode()).group(0)
rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/'
        f'package/2006/relationships">{layout}</Relationships>').encode()
files['ppt/slides/_rels/slide16.xml.rels'] = files['ppt/slides/_rels/slide17.xml.rels'] = files['ppt/slides/_rels/slide18.xml.rels'] = files['ppt/slides/_rels/slide19.xml.rels'] = files['ppt/slides/_rels/slide20.xml.rels'] = files['ppt/slides/_rels/slide21.xml.rels'] = files['ppt/slides/_rels/slide22.xml.rels'] = files['ppt/slides/_rels/slide23.xml.rels'] = rels

ct = files['[Content_Types].xml'].decode()
for n in (16, 17, 18, 19, 20, 21, 22, 23):
    ct = ct.replace('</Types>', f'<Override PartName="/ppt/slides/slide{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>')
files['[Content_Types].xml'] = ct.encode()
pr = files['ppt/_rels/presentation.xml.rels'].decode()
for rid, n in (('rId22', 16), ('rId23', 17), ('rId24', 18), ('rId25', 19), ('rId26', 20), ('rId27', 21), ('rId28', 22), ('rId29', 23)):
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
# technology (275) and deployment (276) slides open the 系統設計 section, before the architecture slide
p = p.replace('<p:sldId id="259" r:id="rId6"/>', '<p:sldId id="275" r:id="rId26"/><p:sldId id="276" r:id="rId27"/><p:sldId id="277" r:id="rId28"/><p:sldId id="278" r:id="rId29"/><p:sldId id="259" r:id="rId6"/>')
p = p.replace('<p14:sldId id="259"/>', '<p14:sldId id="275"/><p14:sldId id="276"/><p14:sldId id="277"/><p14:sldId id="278"/><p14:sldId id="259"/>')
assert p.count('271') == 2 and p.count('272') == 2
files['ppt/presentation.xml'] = p.encode()

files['ppt/media/qr-demo.png'] = open('presentation/qr-demo.png', 'rb').read()
files['ppt/media/qr-line.png'] = open('presentation/qr-line.png', 'rb').read()
ct = files['[Content_Types].xml'].decode()
if 'Extension="png"' not in ct:
    ct = ct.replace('<Default ', '<Default Extension="png" ContentType="image/png"/><Default ', 1)
files['[Content_Types].xml'] = ct.encode()
sz = re.search(r'<p:sldSz cx="(\d+)" cy="(\d+)"', files['ppt/presentation.xml'].decode())
W, H = int(sz.group(1)), int(sz.group(2))
RIGHT = W - 731520  # same margin as the title's left edge

def _text(sid, x, y, cx, cy, lines, align):
    paras = ''.join(
        f'<a:p><a:pPr algn="{align}"><a:spcBef><a:spcPts val="{200 if i else 0}"/></a:spcBef></a:pPr><a:r><a:rPr lang="zh-TW" altLang="en-US" sz="{sz}"{" b=\"1\"" if bold else ""} dirty="0">'
        f'<a:solidFill><a:schemeClr val="{clr}"/></a:solidFill></a:rPr><a:t>{t}</a:t></a:r></a:p>'
        for i, (t, sz, bold, clr) in enumerate(lines))
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="QR caption"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="b"><a:noAutofit/></a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')

def _card(x, y, size):
    pad = 70000
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="902" name="QR card"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{size}" cy="{size}"/></a:xfrm><a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val 6000"/></a:avLst></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p></p:txBody></p:sp>'
            f'<p:pic><p:nvPicPr><p:cNvPr id="900" name="QR code" descr="QR code"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="rIdQR"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{x + pad}" y="{y + pad}"/><a:ext cx="{size - 2 * pad}" cy="{size - 2 * pad}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')

DEMO = [('掃描試用示範版', 1200, True, 'bg1'), ('合成資料・不含個人紀錄', 1000, False, 'bg2'), ('coach-log-demo.vercel.app', 900, False, 'bg2')]
BOT = [('先加入 LINE bot', 1200, True, 'bg1'), ('等一下一起收跑後通知', 1000, False, 'bg2'), ('Coach-Log・@358lslxt', 900, False, 'bg2')]

def add_qr(n, image, LINES):
    rel = f'ppt/slides/_rels/slide{n}.xml.rels'
    files[rel] = files[rel].decode().replace('</Relationships>', f'<Relationship Id="rIdQR" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{image}"/></Relationships>').encode()
    name = f'ppt/slides/slide{n}.xml'
    x = files[name].decode()
    if n == 1:  # cover: a column right of the screenshot (its group spans x 7.13M–9.83M, bottom 6.28M on the slide)
        left = 9830000 + 300000
        size = RIGHT - left
        top = 6280000 - size
        add = _text(901, left, top - 820000, size + 200000, 760000, LINES, 'l') + _card(left, top, size)
    else:     # closing slide: card at the right margin, bottom on the footer line, caption to its left
        size = 1300000
        top = 5120640 + 365760 - size
        add = _card(RIGHT - size, top, size) + _text(901, RIGHT - size - 2700000, top, 2500000, 760000, LINES, 'r')
    i = x.rindex('</p:spTree>')
    files[name] = (x[:i] + add + x[i:]).encode()

# deployment diagram (px on a 2000-wide canvas → EMU)
PX = 6096
BOLD = ' b="1"'
_ids = iter(range(1000, 1200))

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

W_, L_, M_ = 'FFFFFF', 'E8F1EE', 'D6D3CB'
shapes = ''.join([
    _box(70, 215, 1130, 600, None, [('① 你的筆電：本機部署（伺服器只接受這台電腦的連線）', 1300, True, '52514E')], dashed=True),
    _box(110, 290, 330, 210, '1C2B26', [('瀏覽器：網站', 1600, True, W_), ('HTML／CSS／JS', 1200, False, M_), ('目標用戶在這裡操作', 1200, False, M_)]),
    _box(560, 290, 330, 210, '3B7B69', [('本機伺服器', 1600, True, W_), ('server.py（Python）', 1200, False, L_), ('登入・同步・LINE・AI', 1200, False, L_)]),
    _box(560, 600, 330, 190, '54514C', [('資料管線', 1600, True, W_), ('build.py＋rules.json', 1200, False, M_), ('快照＋sha256 → site.json', 1200, False, M_)]),
    _box(110, 600, 330, 190, 'F1EFE9', [('只留在這台電腦', 1300, True, '1A1A18'), ('.env.local：LINE、Claude 金鑰', 1100, False, '52514E'), ('Garmin 憑證限本人讀取', 1100, False, '52514E'), ('經緯度存檔前刪除', 1100, False, '52514E')]),
    _box(1370, 215, 560, 150, '54514C', [('Garmin Connect（雲端）', 1500, True, W_), ('活動・天氣・FIT・Coach 課表，只讀', 1150, False, M_)]),
    _box(1370, 395, 560, 150, '4A3AA7', [('Claude API（Sonnet 5.5）', 1500, True, W_), ('練後回顧；數字由程式核對', 1150, False, 'DCD8F3')]),
    _box(1370, 575, 560, 150, '2E8B57', [('LINE Messaging API', 1500, True, W_), ('Flex 訊息：分數＋一句總結', 1150, False, L_)]),
    _box(1370, 790, 560, 120, '1C2B26', [('手機 LINE → Garmin 手錶', 1500, True, W_), ('跑完收到通知，再點進網站看詳細', 1150, False, M_)]),
    _box(110, 860, 330, 110, 'F1EFE9', [('GitHub', 1400, True, '1A1A18'), ('程式碼（不含真實資料）', 1100, False, '52514E')]),
    _box(560, 860, 620, 110, '8E5B1F', [('② Vercel（雲端）：示範版，只能看', 1400, True, W_), ('合成資料；沒有登入、同步、LINE、AI', 1100, False, 'F3E6D6')]),
    _arrow(440, 395, 560, 395, '按按鈕', 450, 345, 120),
    _arrow(725, 500, 725, 600, '存快照、重建', 740, 525, 200),
    _arrow(560, 700, 440, 470, 'site.json', 480, 505, 140),
    _arrow(890, 330, 1370, 290, '讀取（只讀）', 1212, 240, 160),
    _arrow(890, 400, 1370, 470, '寫回顧', 1225, 462, 120),
    _arrow(890, 470, 1370, 650, '推播', 1225, 612, 100),
    _arrow(1650, 725, 1650, 790),
    _arrow(440, 915, 560, 915, '自動部署', 428, 842, 190),
])
x21 = files['ppt/slides/slide11.xml'].decode().replace('實測：Garmin Coach 資料能讀到什麼', '部署方式：系統怎麼跑起來')
x21 = re.sub(r'<p:graphicFrame>.*?</p:graphicFrame>', '', x21, flags=re.S)
i21 = x21.rindex('</p:spTree>')
files['ppt/slides/slide21.xml'] = (x21[:i21] + shapes + x21[i21:]).encode()

# after-the-run flow: watch → sync → score → LINE → details; where the keys live
W_, M_, L_ = 'FFFFFF', 'D6D3CB', 'E8F1EE'
steps = [('① 跑完', '從手錶的 Coach 課表開始跑；手錶上傳到 Garmin Connect', '54514C', M_),
         ('② 同步', '按「同步 Garmin」，或開「自動同步」每 15 分鐘一次', '3B7B69', L_),
         ('③ 算分數', '下載 FIT 檔，逐圈比對課表目標（rules.json）', '1C2B26', M_),
         ('④ LINE 推播', '有新的跑步就自動傳：分數＋一句總結', '2E8B57', L_),
         ('⑤ 看詳細', '手機、手錶收到通知；回網站看逐段對照與 AI 解說', '4A3AA7', 'DCD8F3')]
flow = ''
for k, (t1, t2, fill, sub) in enumerate(steps):
    x = 90 + k * 370
    flow += _box(x, 250, 320, 230, fill, [(t1, 1700, True, W_), (t2, 1200, False, sub)])
    if k < 4:
        flow += _arrow(x + 320, 365, x + 370, 365)
flow += _box(90, 560, 880, 260, 'F1EFE9', [
    ('金鑰放在哪裡', 1500, True, '1A1A18'),
    ('LINE channel access token、你的 LINE user ID、Claude API key', 1200, False, '52514E'),
    ('都放在這台電腦的 .env.local（不進 git）；伺服器啟動時讀入', 1200, False, '52514E'),
    ('Claude 金鑰也能在同步頁貼上：先驗證，通過才儲存，之後只顯示末四碼', 1200, False, '52514E')])
flow += _box(1030, 560, 880, 260, 'F1EFE9', [
    ('什麼時候用到 Claude API', 1500, True, '1A1A18'),
    ('按「產生 AI 解說」時，或打開「AI 自動解說」後每次同步時', 1200, False, '52514E'),
    ('分數、總結、LINE 通知都是程式做的，不需要 AI', 1200, False, '52514E'),
    ('AI 只拿到程式算好的數字，每個數字核對後才發布（Sonnet 5.5）', 1200, False, '52514E')])
flow += _box(90, 860, 1820, 90, None, [('Garmin 不會主動通知第三方網站，所以要同步才知道有新的跑步；多人雲端版用 Azure Functions 的計時器做同一件事。', 1200, False, '52514E')])
x22 = files['ppt/slides/slide11.xml'].decode().replace('實測：Garmin Coach 資料能讀到什麼', '跑完之後：從手錶到 LINE 通知')
x22 = re.sub(r'<p:graphicFrame>.*?</p:graphicFrame>', '', x22, flags=re.S)
i22 = x22.rindex('</p:spTree>')
files['ppt/slides/slide22.xml'] = (x22[:i22] + flow + x22[i22:]).encode()

files['ppt/slides/slide23.xml'] = table_slide('Code Review：程式怎麼分工', [
    ['檔案', '做什麼', '看點'],
    ['build.py（1,594 行）', '快照 → 核對 → 計算分數 → site.json', '只用標準函式庫；每個數字都能追回是哪份快照'],
    ['rules.json', '分數與提醒規則的參數', '改規則不用改程式（單一來源）'],
    ['sync.py（654 行）', 'Garmin 登入、同步、格式轉換', '只讀；原始回應另存，經緯度先刪'],
    ['server.py（383 行）', '網頁按鈕的 API、自動同步、自動解說', '只接受本機連線；失敗都回清楚的中文訊息'],
    ['ai.py（445 行）', 'Claude API 解說與數字核對', 'AI 寫出不在清單上的數字就不發布'],
    ['site/js（3,491 行）', '網頁畫面（沒有用框架）', '桌面、手機、深色模式都檢查過'],
    ['tests（117 項）', '建置、分數、同步、LINE、AI', '不連網，外部服務用替身測'],
])

x19 = files['ppt/slides/slide19.xml'].decode()
i19 = x19.rindex('</p:spTree>')
note = _text(950, 548640, 5500000, W - 2 * 548640, 600000, [
    ('同一套程式、兩種部署：本機版（現在完成，給會架環境的人，資料不離開自己的電腦）；Azure 雲端版（下一步，給一般跑者，登入就能用）。', 1400, True, 'tx1')], 'l')
files['ppt/slides/slide19.xml'] = (x19[:i19] + note + x19[i19:]).encode()

add_qr(1, 'qr-line.png', BOT)
add_qr(15, 'qr-demo.png', DEMO)

with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as out:
    out.writestr('[Content_Types].xml', files.pop('[Content_Types].xml'))
    for n, b in files.items():
        out.writestr(n, b)
print('wrote', dst)
