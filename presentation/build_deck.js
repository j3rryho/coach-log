// Build presentation/2026-10-08-project-demo.pptx (editable, 16:9, 臺灣正體中文).
//   cd presentation && npm install && node capture.mjs && node build_deck.js
// Screenshots come from capture.mjs (real data → images/ is git-ignored).
// Speaker notes are embedded per slide and mirrored in speaker-notes.md.
const fs = require('fs');
const path = require('path');
const pptxgen = require('pptxgenjs');
const { applyTheme } = require('./lib/apply_theme.js');

const OUT = path.join(__dirname, '2026-10-08-project-demo.pptx');
const IMG = (name) => path.join(__dirname, 'images', `${name}.png`);

const THEME = {
  name: 'Coach Log',
  headFontFace: 'Microsoft JhengHei',
  bodyFontFace: 'Microsoft JhengHei',
  colors: {
    dk1: '1A1A18', // ink
    lt1: 'FFFFFF',
    dk2: '0F2A25', // deep teal-black for dark slides
    lt2: 'F1F0EB', // light panel
    accent1: '0E7C66', // brand teal = Garmin raw data
    accent2: '4A3AA7', // violet = AI interpretation
    accent3: '52514E', // slate = program-computed
    accent4: '9A5B00', // amber = warn
    accent5: '2A78D6', // chart blue
    accent6: '1D7A45', // ok green
    hlink: '0E7C66',
    folHlink: '4A3AA7',
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE'; // 13.333 × 7.5 in
pres.title = 'Coach Log：Garmin Coach 課表、實際訓練與可追溯的 AI 解說';
pres.subject = 'GAE265 個人專題 2026-10-08';
pres.author = '何世耀';
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const W = 13.333;
const H = 7.5;

// ── Layouts ───────────────────────────────────────────────────────────
pres.defineSlideMaster({
  title: 'TITLE_DARK',
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.8, y: 2.2, w: 7.6, h: 1.3, fontSize: 48, bold: true, color: C.background1, valign: 'bottom', align: 'left', margin: 0 }, text: '' } },
    { placeholder: { options: { name: 'body', type: 'body', x: 0.8, y: 3.65, w: 7.6, h: 1.4, fontSize: 22, color: C.background2, valign: 'top', align: 'left', margin: 0 }, text: '' } },
  ],
});
pres.defineSlideMaster({
  title: 'CONTENT',
  background: { color: C.background1 },
  margin: [0.5, 0.6, 0.6, 0.6],
  slideNumber: { x: 12.3, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: C.accent3, align: 'right' },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 32, bold: true, color: C.text1, valign: 'middle', margin: 0 }, text: '' } },
    { text: { text: 'Coach Log · GAE265 個人專題 · 2026-10-08', options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent3, margin: 0 } } },
  ],
});

// ── Helpers ───────────────────────────────────────────────────────────
function pngSize(file) {
  const buf = fs.readFileSync(file);
  return { w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) };
}

/** Fit an image inside a box (no distortion), anchored top-left or centered. */
function addPicture(slide, name, box, { center = false, frame = true } = {}) {
  const file = IMG(name);
  const { w: pw, h: ph } = pngSize(file);
  const scale = Math.min(box.w / pw, box.h / ph);
  const w = pw * scale;
  const h = ph * scale;
  const x = center ? box.x + (box.w - w) / 2 : box.x;
  const y = center ? box.y + (box.h - h) / 2 : box.y;
  if (frame) {
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: x - 0.06, y: y - 0.06, w: w + 0.12, h: h + 0.12, rectRadius: 0.08,
      fill: { color: C.background1 }, line: { color: 'DDDBD3', width: 0.75 },
      shadow: { type: 'outer', color: '000000', opacity: 0.12, blur: 8, offset: 2, angle: 90 },
      objectName: `${name}-frame`,
    });
  }
  slide.addImage({ path: file, x, y, w, h, objectName: name, altText: `網站截圖：${name}` });
  return { x, y, w, h };
}

function text(slide, value, opts) {
  slide.addText(value, { isTextBox: true, margin: 0, color: C.text1, fontSize: 16, valign: 'top', ...opts });
}

function caption(slide, value, opts) {
  text(slide, value, { fontSize: 12, color: C.accent3, ...opts });
}

/** Rounded tag like the website's layer chips. */
function tag(slide, label, color, x, y, w = 1.55) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.36, rectRadius: 0.18, fill: { color }, line: { color, width: 0 }, objectName: `tag-${label}` });
  text(slide, label, { x, y, w, h: 0.36, fontSize: 12, bold: true, color: C.background1, align: 'center', valign: 'middle' });
}

function card(slide, x, y, w, h, name, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: name });
}

function numberBadge(slide, n, x, y, color = C.accent1) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.55, h: 0.55, fill: { color }, line: { color, width: 0 }, objectName: `badge-${n}` });
  text(slide, String(n), { x, y, w: 0.55, h: 0.55, fontSize: 18, bold: true, color: C.background1, align: 'center', valign: 'middle' });
}

function bullets(items, opts = {}) {
  return items.map((t, i) => ({ text: t, options: { bullet: { indent: 18 }, breakLine: i < items.length - 1, paraSpaceAfter: 6, ...opts } }));
}

const notes = [];
function content(section, title, note) {
  const slide = pres.addSlide({ masterName: 'CONTENT', sectionTitle: section });
  slide.addText(title, { placeholder: 'title' });
  slide.addNotes(note);
  notes.push({ title, note });
  return slide;
}

// ── 1. Title ──────────────────────────────────────────────────────────
pres.addSection({ title: '開場' });
{
  const slide = pres.addSlide({ masterName: 'TITLE_DARK', sectionTitle: '開場' });
  slide.addText('Coach Log', { placeholder: 'title' });
  slide.addText('把 Garmin Coach 課表、實際訓練\n與可追溯的 AI 解說放在同一個地方', { placeholder: 'body' });
  text(slide, 'GAE265 個人專題 · 2026-10-08 · 何世耀', { x: 0.8, y: 5.6, w: 7, h: 0.4, fontSize: 16, color: C.background2 });
  addPicture(slide, 'shot-mobile-home', { x: 9.4, y: 0.7, w: 3.1, h: 6.1 }, { center: true });
  const note = '大家好，我的專題叫 Coach Log。我用 Garmin Forerunner 955 Solar 跟著 Garmin Coach 的課表備賽，這個網站把「Coach 開的課表」「我實際跑出來的資料」和「AI 的解說」放在一起，而且每一句 AI 說的話都能點開看依據。右邊是網站在手機上的樣子，等一下會現場展示。（約 30 秒）';
  slide.addNotes(note);
  notes.push({ title: '封面', note });
}

// ── 2. Problem ────────────────────────────────────────────────────────
pres.addSection({ title: '問題與價值' });
{
  const slide = content('問題與價值', '手錶給了課表，卻沒告訴我做得怎樣',
    '先講問題。Garmin Coach 每天會給我一堂課，但三件事讓我很難從中學到東西：第一，課表只有步驟和一個代碼，像 ANAEROBIC_SPEED，為什麼這樣排沒有說明；第二，課表在 Coach、每一圈的資料在 FIT 檔、天氣和訓練效果在 Connect，要對照得自己翻；第三，Coach 每天重排，API 只給當週，過了那天就讀不到原本的課表。所以我想要的是：訓前看懂今天怎麼跑、訓後知道有沒有照表、差在哪裡。（約 50 秒）');
  const items = [
    ['課表看不懂理由', 'Coach 只給步驟與排課代碼\n例如 ANAEROBIC_SPEED\nApp 裡的說明 API 讀不到'],
    ['計畫與實際分散', '課表在 Coach\n每圈資料在 FIT 檔\n天氣與訓練效果在 Connect'],
    ['過了就讀不到', 'Coach 每天重排、只回當週\n過去那堂課的 UUID\n與排課代碼都拿不到'],
  ];
  items.forEach(([head, body], i) => {
    const x = 0.6 + i * 4.1;
    card(slide, x, 1.55, 3.8, 3.3, `problem-${i + 1}`);
    numberBadge(slide, i + 1, x + 0.35, 1.85);
    text(slide, head, { x: x + 0.35, y: 2.6, w: 3.2, h: 0.5, fontSize: 20, bold: true });
    text(slide, body, { x: x + 0.35, y: 3.2, w: 3.2, h: 1.5, fontSize: 15, color: C.accent3, lineSpacingMultiple: 1.15 });
  });
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 5.2, w: 12.1, h: 1.45, rectRadius: 0.12, fill: { color: C.background1 }, line: { color: 'DDDBD3', width: 1 }, objectName: 'scenario' });
  text(slide, '使用情境', { x: 0.95, y: 5.42, w: 2, h: 0.4, fontSize: 14, bold: true, color: C.accent1 });
  text(slide, [
    { text: '訓前　', options: { bold: true } }, { text: '今天這堂要怎麼跑？目標是什麼？', options: { breakLine: true } },
    { text: '訓後　', options: { bold: true } }, { text: '我有照課表嗎？哪一段偏離、偏多少？' },
  ], { x: 2.6, y: 5.4, w: 9.8, h: 1.1, fontSize: 17 });
}

// ── 3. Users & value ──────────────────────────────────────────────────
{
  const slide = content('問題與價值', '給用 Garmin Coach 備賽的跑者',
    '目標使用者先是我自己：用 Garmin Coach 備賽的跑者。我的目標賽是 12 月 20 日台北馬拉松半馬，目標 1 小時 32 分 30 秒，這兩個數字是網站從 Garmin 行事曆讀出來的。產品價值是三件事：課前看懂、課後對照、每句話都能追溯。第三點是這個專題最在意的：AI 很容易講得頭頭是道，但數字錯了沒人知道，所以我把「數字」交給程式、把「解讀」交給 AI，而且每一句都要附依據。（約 50 秒）');
  card(slide, 0.6, 1.55, 4.6, 5.1, 'user-card', C.text2);
  text(slide, '目標使用者', { x: 0.95, y: 1.85, w: 4, h: 0.4, fontSize: 14, bold: true, color: C.background2 });
  text(slide, '用 Garmin Coach 備賽的跑者\n想知道「為什麼這樣練」', { x: 0.95, y: 2.3, w: 3.95, h: 1.2, fontSize: 20, bold: true, color: C.background1 });
  text(slide, '12/20', { x: 0.95, y: 3.75, w: 3.9, h: 0.9, fontSize: 54, bold: true, color: C.background1 });
  text(slide, '台北馬拉松半馬・Coach 計畫終點', { x: 0.95, y: 4.65, w: 3.9, h: 0.4, fontSize: 14, color: C.background2 });
  text(slide, '1:32:30', { x: 0.95, y: 5.15, w: 3.9, h: 0.8, fontSize: 40, bold: true, color: C.background1 });
  text(slide, '目標時間・來自 Garmin 行事曆', { x: 0.95, y: 5.95, w: 3.9, h: 0.4, fontSize: 14, color: C.background2 });
  const values = [
    ['課前看懂', '把 Coach 的步驟、目標與代碼整理成看得懂的課表，\n並附上 AI 推論的訓練目的', C.accent1],
    ['課後對照', '逐步比較計畫與實際：每段時間、配速與心率是否落在目標內', C.accent3],
    ['每句可追溯', 'AI 的每句話都能展開依據：來自哪個工具、欄位與快照', C.accent2],
  ];
  values.forEach(([head, body, color], i) => {
    const y = 1.55 + i * 1.72;
    numberBadge(slide, i + 1, 5.7, y + 0.15, color);
    text(slide, head, { x: 6.5, y: y + 0.12, w: 6, h: 0.5, fontSize: 22, bold: true });
    text(slide, body, { x: 6.5, y: y + 0.66, w: 6.2, h: 0.9, fontSize: 16, color: C.accent3 });
  });
}

// ── 4. Architecture ───────────────────────────────────────────────────
pres.addSection({ title: '系統設計' });
{
  const slide = content('系統設計', '系統架構：本機產生解說，網站只讀靜態檔',
    '架構分兩邊。左邊虛線框是我的電腦：手錶同步到 Garmin Connect，InBody 體脂計同步到 InBody App，我在 Claude Code 裡接了兩個 MCP——garmin_mcp 和 inbody-api-mcp——帳號登入都在這邊。Claude Code 把每次讀到的原始回應存成快照，並記下工具、參數、時間和 sha256；解說也寫成 JSON。接著 build.py（只用 Python 標準函式庫）驗證和計算，輸出一個 site.json。右邊的網站只讀這個檔，不碰任何登入，也不呼叫 AI。（約 60 秒）');
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: 1.45, w: 10.15, h: 5.35, rectRadius: 0.15, fill: { color: C.background1 }, line: { color: C.accent3, width: 1, dashType: 'dash' }, objectName: 'region-local' });
  caption(slide, '本機：Claude Code 與帳號登入只在這裡', { x: 0.75, y: 1.55, w: 6, h: 0.35, bold: true });
  const box = (label, sub, x, y, w, h, color, name) => {
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color }, line: { color, width: 0 }, objectName: name });
    text(slide, label, { x: x + 0.08, y: y + h / 2 - 0.4, w: w - 0.16, h: 0.42, fontSize: 14, bold: true, color: C.background1, align: 'center', valign: 'middle' });
    text(slide, sub, { x: x + 0.08, y: y + h / 2 + 0.04, w: w - 0.16, h: 0.36, fontSize: 11, color: C.background1, align: 'center', valign: 'top' });
  };
  const line = (x1, y1, x2, y2, name, arrow = true) => slide.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1,
    line: { color: C.accent3, width: 1.5, ...(arrow ? { endArrowType: 'triangle' } : {}) }, objectName: name,
  });
  const R1 = 2.0, R2 = 3.3, R3 = 5.05, BH = 0.95;
  box('Forerunner 955', '手錶', 0.8, R1, 1.75, BH, C.accent3, 'n-watch');
  box('Garmin Connect', '帳號', 2.8, R1, 1.75, BH, C.accent3, 'n-connect');
  box('garmin_mcp', 'MCP（唯讀）', 4.8, R1, 1.85, BH, C.accent1, 'n-garmin-mcp');
  box('InBody H20N', '體脂計', 0.8, R2, 1.75, BH, C.accent3, 'n-inbody');
  box('InBody App', '帳號', 2.8, R2, 1.75, BH, C.accent3, 'n-inbody-app');
  box('inbody-api-mcp', 'MCP（唯讀）', 4.8, R2, 1.85, BH, C.accent1, 'n-inbody-mcp');
  box('Claude Code', '本機對話＋MCP', 6.95, R1, 1.9, R2 + BH - R1, C.text2, 'n-claude');
  line(2.55, R1 + BH / 2, 2.8, R1 + BH / 2, 'a-watch');
  line(4.55, R1 + BH / 2, 4.8, R1 + BH / 2, 'a-connect');
  line(2.55, R2 + BH / 2, 2.8, R2 + BH / 2, 'a-inbody');
  line(4.55, R2 + BH / 2, 4.8, R2 + BH / 2, 'a-inbody-app');
  line(6.65, R1 + BH / 2, 6.95, R1 + BH / 2, 'a-garmin-mcp');
  line(6.65, R2 + BH / 2, 6.95, R2 + BH / 2, 'a-inbody-mcp');
  box('原始快照', 'raw＋sha256', 4.8, R3, 1.85, BH, C.accent1, 'n-raw');
  box('AI 解說', 'insights（附依據）', 6.95, R3, 1.9, BH, C.accent2, 'n-insight');
  box('build.py', '驗證＋計算', 9.0, R3, 1.45, BH, C.accent3, 'n-build');
  line(7.15, R2 + BH, 5.9, R3, 'a-claude-raw');
  line(7.9, R2 + BH, 7.9, R3, 'a-claude-insight');
  line(8.85, R3 + BH / 2, 9.0, R3 + BH / 2, 'a-insight-build');
  // raw → build.py routed under the row
  line(5.72, R3 + BH, 5.72, R3 + BH + 0.32, 'a-raw-down', false);
  line(5.72, R3 + BH + 0.32, 9.72, R3 + BH + 0.32, 'a-raw-across', false);
  line(9.72, R3 + BH + 0.32, 9.72, R3 + BH, 'a-raw-up');
  // web side
  box('site.json', '靜態資料', 10.95, R3, 1.8, BH, C.text1, 'n-sitejson');
  box('網站', 'HTML／CSS／JS', 10.95, R1, 1.8, BH, C.accent1, 'n-site');
  line(10.45, R3 + BH / 2, 10.95, R3 + BH / 2, 'a-build-site');
  line(11.85, R3, 11.85, R1 + BH, 'a-sitejson-site');
  caption(slide, '網站只讀 site.json\n不碰登入、不呼叫 AI', { x: 10.95, y: 6.1, w: 1.85, h: 0.6, align: 'center' });
}

// ── 5. Three layers ───────────────────────────────────────────────────
{
  const slide = content('系統設計', '三層資料：數字交給程式，解讀交給 AI',
    '這張是整個專題的核心原則。資料分三層：最左邊是 Garmin 原始資料，例如 Coach API 給的衝刺目標是 6.416 和 5.555 公尺每秒；中間是程式計算，build.py 把它排序、換算成每公里 2 分 36 到 3 分，再拿 FIT 每一圈的資料比對，算出 7 趟衝刺全部比目標快；最右邊才是 AI 解讀，例如「衝得比課表更用力，刺激從速度偏向無氧容量」，而且會標明這是推論。AI 寫的每一句都要引用依據，build.py 會重新核對，數字對不上就不會發布。（約 60 秒）');
  const cols = [
    ['Garmin 原始資料', C.accent1, '直接來自 MCP 快照\n只做單位換算與排序', ['Coach API：衝刺 target_value_low 6.416 m/s、high 5.555 m/s', 'FIT 檔：7 段衝刺圈，每圈速度與心率']],
    ['程式計算', C.accent3, 'build.py 由原始資料計算\nAI 不產生任何數字', ['依速度排序換算 → 目標 2:36–3:00 /km', '7/7 段比目標快端還快；平均 2:29 /km']],
    ['AI 解讀', C.accent2, 'Claude Code 撰寫\n推論一律標明是推論', ['「衝得比課表更用力，刺激從速度偏向無氧容量」（推論）', '每句引用依據，由 build.py 核對']],
  ];
  cols.forEach(([head, color, sub, examples], i) => {
    const x = 0.6 + i * 4.1;
    card(slide, x, 1.55, 3.8, 3.85, `layer-${i + 1}`);
    tag(slide, head, color, x + 0.3, 1.8, 2.0);
    text(slide, sub, { x: x + 0.3, y: 2.35, w: 3.25, h: 0.7, fontSize: 14, color: C.accent3 });
    text(slide, '10/5 Sprint 的例子', { x: x + 0.3, y: 3.1, w: 3.25, h: 0.35, fontSize: 12, bold: true, color });
    text(slide, bullets(examples), { x: x + 0.3, y: 3.5, w: 3.3, h: 1.8, fontSize: 15 });
  });
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 5.65, w: 12.1, h: 1.05, rectRadius: 0.12, fill: { color: C.text2 }, line: { color: C.text2, width: 0 }, objectName: 'gate' });
  text(slide, [
    { text: '驗證關卡  ', options: { bold: true, color: C.background1 } },
    { text: '五種依據：Garmin 原始值、程式計算值、程式重算、個人背景（須寫來源）、bind（圖表上的目標值）——build.py 逐筆核對，任何一筆對不上就停止建置。', options: { color: C.background2 } },
  ], { x: 0.95, y: 5.8, w: 11.5, h: 0.8, fontSize: 15, valign: 'middle' });
}

// ── 6. Home ───────────────────────────────────────────────────────────
pres.addSection({ title: '實際畫面' });
{
  const slide = content('實際畫面', '首頁：今天要跑什麼、這週怎麼排',
    '接下來是實際畫面，可以的話我直接切到網站展示（展示順序見講稿最後）。首頁最上面是今天的 Coach 課表，跑完會顯示「已完成」並連到那筆活動；右邊是目標賽倒數；下面是 Coach 的本週課表。注意每一塊都標了擷取時間：Coach 每天會重排，所以網站看到的是「擷取當下」的版本。（約 40 秒）');
  addPicture(slide, 'shot-home', { x: 0.6, y: 1.5, w: 8.6, h: 2.8 });
  addPicture(slide, 'shot-week', { x: 0.6, y: 4.55, w: 8.6, h: 2.2 });
  const notesRight = [
    ['今天的課表', '跑完後直接連到\n那筆活動的逐步對照'],
    ['目標賽倒數', '讀自 Garmin 行事曆\n的主要賽事與目標'],
    ['本週課表', 'Coach 每天重排\n所以每塊都標擷取時間'],
  ];
  notesRight.forEach(([head, body], i) => {
    const y = 1.6 + i * 1.7;
    numberBadge(slide, i + 1, 9.65, y);
    text(slide, head, { x: 10.35, y: y + 0.02, w: 2.5, h: 0.45, fontSize: 18, bold: true });
    text(slide, body, { x: 10.35, y: y + 0.5, w: 2.45, h: 1.0, fontSize: 14, color: C.accent3 });
  });
}

// ── 7. Plan vs actual ─────────────────────────────────────────────────
{
  const slide = content('實際畫面', '逐步對照：照表完成，但衝刺比目標快',
    '這是 10/5 晚上的 Sprint。中午我先存了 Coach 的課表快照，晚上跑完再抓 FIT 檔。手錶從課表啟動時，FIT 會內嵌課表步驟，每一圈也會標記屬於哪一步，所以程式可以逐步對照：熱身 5 分 37、緩和 5 分 24 都在目標內；7 趟衝刺平均 2 分 29，最快 2 分 18，全部比目標快端 2 分 36 還快。這張表完全是程式算的，沒有 AI 參與。（約 50 秒）');
  addPicture(slide, 'shot-compare', { x: 0.6, y: 1.5, w: 8.9, h: 4.0 });
  tag(slide, '程式計算', C.accent3, 0.6, 5.85, 1.5);
  caption(slide, '計畫：FIT 內嵌課表（與跑前 12:10 的 Coach 快照一致）；實際：每圈資料加總；判定：每段平均值是否落在目標範圍內。', { x: 2.3, y: 5.85, w: 7.2, h: 0.75, fontSize: 13 });
  text(slide, '7/7', { x: 10.0, y: 1.6, w: 2.7, h: 1.0, fontSize: 60, bold: true, color: C.accent4 });
  text(slide, '趟衝刺都比目標快端\n2:36 /km 還快', { x: 10.0, y: 2.65, w: 2.7, h: 0.8, fontSize: 15, color: C.accent3 });
  text(slide, '2:18', { x: 10.0, y: 3.65, w: 2.7, h: 1.0, fontSize: 60, bold: true, color: C.text1 });
  text(slide, '最快一趟，每公里配速', { x: 10.0, y: 4.7, w: 2.7, h: 0.5, fontSize: 15, color: C.accent3 });
  caption(slide, '休息計畫 7 段，FIT 只記到 6 段\n照實呈現；原因未驗證', { x: 10.0, y: 5.6, w: 2.7, h: 1.0 });
}

// ── 8. AI insight ─────────────────────────────────────────────────────
{
  const slide = content('實際畫面', 'AI 解說：每句話都能展開依據',
    '下面是 AI 解說，分三頁：訓後回顧、課表解說、欄位檢查。左邊是訓後回顧的指標，每一項都有「依據」可以展開；右邊是展開後的樣子，例如「緩和跑心率接近 VT2」這一句，引用了程式算的緩和心率 157、個人背景的 VT2 155（標明來源是實驗室測驗），還有天氣。紫色的「AI 解讀」標籤表示這是模型寫的；AI 可以說明可能的訓練目的，但 Garmin 不公開排課理由，所以凡是推論都寫明是推論。（約 60 秒）');
  addPicture(slide, 'shot-review', { x: 0.6, y: 1.5, w: 5.6, h: 5.2 });
  addPicture(slide, 'shot-evidence', { x: 6.6, y: 1.5, w: 6.1, h: 3.7 });
  tag(slide, 'AI 解讀', C.accent2, 6.6, 5.55, 1.4);
  caption(slide, '依據種類：Garmin 原始、程式計算、程式重算、個人背景（例如實驗室 VT2，須寫來源）。這份 Sprint 解說共 68 筆依據，全部通過 build.py 核對。', { x: 8.15, y: 5.5, w: 4.55, h: 1.2, fontSize: 13 });
}

// ── 9. Field check ────────────────────────────────────────────────────
pres.addSection({ title: '實測與限制' });
{
  const slide = content('實測與限制', '實測：Garmin Coach 資料能讀到什麼',
    '這是我實際驗證 MCP 回傳欄位的結果，也是設計上最重要的限制。課表步驟可以完整讀到；但 API 只回當週，過去的課表讀不到，所以流程必須在上課當天存快照。跑完後 Coach 會立刻重排、換掉 UUID，而且當天那堂的 completed 還是 false，所以不能用它判斷有沒有做。配速目標用公尺每秒，而且 low 和 high 跟直覺相反。InBody 家用機只有摘要欄位有值。這些都寫在網站的「欄位檢查」頁。（約 60 秒）');
  const head = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } });
  const rows = [
    [head('項目'), head('實測結果（2026-10-05）'), head('網站怎麼處理')],
    ['Coach 課表清單', '只回當週視窗；過去的課讀不到', '上課當天先存快照'],
    ['課表步驟', '完整：步驟、時長、心率／配速目標、排課代碼', '整理成可讀課表'],
    ['跑完之後', 'Coach 立刻重排並換 UUID；當天 completed 仍為 false', '不用 completed 判斷完成'],
    ['created_date', '時間部分是重排時間，不是建立時間', '只當「重排時間」'],
    ['配速目標', '單位 m/s；Coach API 的 low／high 與直覺相反', '依速度排序後換算 /km'],
    ['活動 FIT 檔', '從課表啟動時內嵌課表，每圈標記所屬步驟', '可逐步對照（限從課表啟動）'],
    ['InBody H20N', '摘要欄位有值；細胞內外液、分節肌肉量為 0', '只用摘要欄位'],
  ];
  slide.addTable(rows, {
    x: 0.6, y: 1.5, w: 12.1, colW: [2.3, 5.9, 3.9], fontSize: 14, color: HEX.dk1,
    border: { type: 'solid', pt: 0.75, color: 'DDDBD3' }, fill: { color: HEX.lt1 }, rowH: 0.6, valign: 'middle', margin: [0.06, 0.12, 0.06, 0.12],
    objectName: 'field-check-table',
  });
}

// ── 10. InBody + weekly ───────────────────────────────────────────────
{
  const slide = content('實測與限制', '補充：身體組成與每週摘要',
    'P1 的兩個功能。上面是 InBody 頁的趨勢：體重、體脂率、骨骼肌量，每個點是當天量測的平均。我特別把限制寫在頁面上：同一天連量，體脂率最多就差 0.7 個百分點，所以小於這個幅度的變化先當誤差；而且身體組成只當長期趨勢的補充，不拿來解釋某一次訓練的表現。下面是每週摘要，由程式從活動清單加總。（約 40 秒）');
  const trend = addPicture(slide, 'shot-body-trend', { x: 0.6, y: 1.5, w: 7.1, h: 2.4 });
  card(slide, 8.1, 1.44, 4.6, trend.h + 0.12, 'body-limits');
  text(slide, '身體組成的解讀限制', { x: 8.4, y: 1.62, w: 4.1, h: 0.4, fontSize: 16, bold: true, color: C.accent1 });
  text(slide, bullets([
    '同日連量，體脂率最多差 0.7 個百分點；小於此幅度先視為誤差',
    '只用 H20N 有值的摘要欄位',
    '不用來推定單次訓練或比賽表現的原因',
  ]), { x: 8.4, y: 2.08, w: 4.15, h: trend.h - 0.6, fontSize: 14 });
  const weekly = addPicture(slide, 'shot-weekly', { x: 0.6, y: trend.y + trend.h + 0.45, w: 8.6, h: 6.7 - (trend.y + trend.h + 0.45) });
  tag(slide, '程式計算', C.accent3, weekly.x + weekly.w + 0.45, weekly.y + 0.1, 1.5);
  caption(slide, '每週摘要：由程式從活動清單加總（週一到週日）。跑步含田徑場與跑步機；通勤單車不列入。', { x: weekly.x + weekly.w + 0.45, y: weekly.y + 0.65, w: 12.7 - (weekly.x + weekly.w + 0.45), h: 1.6, fontSize: 13 });
}

// ── 11. 測試、隱私與技術挑戰 ──
{
  const slide = content('實測與限制', '測試、隱私與技術挑戰', '測試方面，我寫了 17 個 unittest，只用標準函式庫，重點是「竄改會不會被抓到」：改原始快照、改程式計算值、拿掉依據、圖表目標值和依據不符，都會讓建置失敗；也測了空資料。網站在桌面和 375 像素手機寬度下檢查過，沒有橫向捲動。隱私方面：Garmin 和 InBody 都只讀不寫；真實資料不進 git；另外做了一份合成的示範資料，給沒有帳號的人看，也當測試資料。技術挑戰主要是 MCP 回應太大、Coach 每天重排，以及 FIT 檔有重複和未公開的欄位。（約 60 秒）');
  const rows = [['測試', 'accent1', ['17 項 unittest 通過（標準函式庫）', '竄改任何一筆依據 → 建置失敗', '空資料集可建置並顯示空狀態', '桌面與手機 375 px：7 頁無橫向捲動']], ['隱私', 'accent2', ['Garmin、InBody 一律唯讀', '真實健康資料與截圖不進 git', '示範資料為合成、去識別化', 'InBody 80 筆只取 12 筆，不讀個人檔案']], ['技術挑戰', 'accent4', ['MCP 回應過大 → 存檔後再解析', 'Coach 每天重排 → 快照＋sha256', 'FIT 有重複與未公開的欄位', 'macOS 權限 → 預覽改用 Node 伺服器']]];
  rows.forEach(([head, color, items], i) => {
    const y = 1.5 + i * 1.5;
    card(slide, 0.6, y, 12.1, 1.28, `row-${i + 1}`);
    tag(slide, head, C[color], 0.9, y + 0.46, 2.3);
    const left = items.slice(0, Math.ceil(items.length / 2));
    const right = items.slice(Math.ceil(items.length / 2));
    text(slide, bullets(left), { x: 3.55, y: y + 0.2, w: 4.45, h: 0.95, fontSize: 16, valign: 'middle' });
    if (right.length) text(slide, bullets(right), { x: 8.2, y: y + 0.2, w: 4.3, h: 0.95, fontSize: 16, valign: 'middle' });
  });
}

// ── 12. 現況與下一步 ──
pres.addSection({ title: '結語' });
{
  const slide = content('結語', '現況與下一步', '最後整理現況。已完成的都是用真實資料驗證過的：首頁、活動頁的逐步對照、兩份 AI 解說——10/4 的 Base 和 10/5 的 Sprint——還有課表頁、InBody 頁和資料來源頁。示範資料是合成的，只用來展示與測試。還沒完成的是：每天自動擷取課表快照、真正在跑前產生解說（這次的 Sprint 解說是跑完才寫的）、RPE 與訓練筆記，以及部署，部署前要先決定哪些健康資料可以公開。謝謝大家。（約 50 秒）');
  const rows = [['已完成・真實資料', 'accent6', ['首頁：今天課表、倒數、本週、每週摘要', '活動頁：逐步對照、每圈心率、AI 解說', 'AI 解說 2 份：10/4 Base、10/5 Sprint', '課表頁、InBody 頁、資料來源頁']], ['示範資料', 'accent4', ['--dataset demo：合成、去識別化', '給沒有帳號的人看，也是測試資料', '網站全頁標示「示範資料」']], ['規劃中・未完成', 'accent3', ['每天自動擷取 Coach 課表快照', '跑前產生解說（這次是跑完才寫）', 'RPE、疲勞感與訓練筆記', '部署：先決定健康資料是否公開']]];
  rows.forEach(([head, color, items], i) => {
    const y = 1.5 + i * 1.5;
    card(slide, 0.6, y, 12.1, 1.28, `row-${i + 1}`);
    tag(slide, head, C[color], 0.9, y + 0.46, 2.3);
    const left = items.slice(0, Math.ceil(items.length / 2));
    const right = items.slice(Math.ceil(items.length / 2));
    text(slide, bullets(left), { x: 3.55, y: y + 0.2, w: 4.45, h: 0.95, fontSize: 16, valign: 'middle' });
    if (right.length) text(slide, bullets(right), { x: 8.2, y: y + 0.2, w: 4.3, h: 0.95, fontSize: 16, valign: 'middle' });
  });
  text(slide, 'AI 解讀的限制：Garmin 不公開排課理由，AI 只能推論並標明；身體組成不用來推定單次表現的原因。', { x: 0.6, y: 6.15, w: 12.1, h: 0.5, fontSize: 16, color: C.accent2, bold: true });
}

function speakerNotes() {
  const seconds = (note) => Number((note.match(/約 (\d+) 秒/) || [])[1] || 0);
  const total = notes.reduce((sum, n) => sum + seconds(n.note), 0);
  const lines = [
    '# 講稿：Coach Log（GAE265 個人專題，2026-10-08）',
    '',
    '> 由 `presentation/build_deck.js` 產生，與投影片備忘稿同一份來源；要改講稿請改 build_deck.js 再執行 `node build_deck.js`。',
    '',
    `共 ${notes.length} 頁，逐頁口述約 ${Math.round(total / 60)} 分鐘。若做現場展示，第 6–8 頁改成切到網站（見最後一節），口述可縮短。`,
    '',
  ];
  notes.forEach((n, i) => {
    lines.push(`## ${i + 1}. ${n.title}`, '', n.note, '');
  });
  lines.push(
    '## 現場網站展示順序（約 2–3 分鐘，取代第 6–8 頁）',
    '',
    '事前：專案根目錄執行 `python3 build.py`（真實資料）與 `node serve.mjs 8123`，瀏覽器開 http://localhost:8123 。',
    '',
    '1. **首頁**：指出右上角「真實資料」標示；今天卡片與目標賽倒數；本週課表的「擷取於 …」時間。',
    '2. 點 **10/5 Sprint**（訓練日誌最上方，或本週課表的 10/5）→ 活動頁。',
    '3. **課表 vs 實際**：熱身、緩和符合；7 趟衝刺全部比目標快。強調這張表是「程式計算」。',
    '4. **每圈心率**：說明 10 秒衝刺心率來不及反應。',
    '5. **AI 解說 › 訓後回顧**：展開「衝刺配速」的「依據 ×6」，看到每個數字的來源（程式計算路徑）。',
    '6. 切到 **課表解說**，再切到 **欄位檢查**：跑完後 Coach 換 UUID、completed 仍為 false。',
    '7. 回首頁 → 本週課表點 **10/8 Tempo**：課表頁顯示步驟，AI 課表解說標示「尚未產生」（誠實呈現規劃中的部分）。',
    '8. **身體組成**：趨勢與「不拿來解釋單次表現」的說明。',
    '9. **資料來源**：每份快照的工具、參數、擷取時間、sha256。',
    '10.（時間夠）終端機執行 `python3 build.py` 與 `python3 -m unittest discover -s tests`，展示驗證通過。',
    '',
    '備案：網站打不開時，直接用第 6–10 頁截圖講。截圖擷取於 2026-10-05 23:50（首頁）與 10-06 早上（解說依據、InBody），之後首頁的「今天」會隨日期改變。',
    '',
    '## 簡報前檢查',
    '',
    '- 前一晚或當天早上用 Claude Code 重新擷取 Coach 當週課表（`get_garmin_coach_workouts`、`get_workout_by_id`），否則首頁顯示的是 10/5 擷取的版本（網站會標明擷取時間）。',
    '- 重新執行 `python3 build.py` 確認通過；再 `node presentation/capture.mjs` 更新截圖、`node presentation/build_deck.js` 重建簡報（可選）。',
    '- 投影電腦若沒有「Microsoft JhengHei」字型，PowerPoint 會自動替換，版面可能略有差異。',
    ''
  );
  return lines.join('\n');
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  fs.writeFileSync(path.join(__dirname, 'speaker-notes.md'), speakerNotes());
  console.log(`→ ${path.relative(process.cwd(), OUT)} (${notes.length} slides)`);
})();
