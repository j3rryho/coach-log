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
  slide.addText('課前看懂 Garmin Coach 課表\n課後對照實績，每句 AI 解說都能追溯', { placeholder: 'body' });
  text(slide, 'GAE265 個人專題 · 2026-10-08 · 何世耀', { x: 0.8, y: 5.6, w: 7, h: 0.4, fontSize: 16, color: C.background2 });
  addPicture(slide, 'shot-mobile-plan', { x: 9.4, y: 0.7, w: 3.1, h: 6.1 }, { center: true });
  const note = '大家好，我的專題叫 Coach Log。我用 Garmin 手錶跟著 Garmin Coach 的課表備賽。這個網站做兩件事：跑步前，幫我看懂今天這堂課；跑完後，對照我實際跑得怎樣。AI 寫的每一句話都能點開看依據。右邊是手機上的課表頁，就是 10/8、也就是今天要跑的 Tempo。（約 30 秒）';
  slide.addNotes(note);
  notes.push({ title: '封面', note });
}

// ── 2. Problem ────────────────────────────────────────────────────────
pres.addSection({ title: '問題與流程' });
{
  const slide = content('問題與流程', '手錶給了課表，卻沒告訴我做得怎樣',
    '先講問題。第一，Coach 只給步驟和一個代碼，例如 TEMPO，為什麼這樣排沒有說明。第二，課表在 Coach、每一圈在 FIT 檔、訓練效果在 Connect，要對照得自己翻。第三，Coach 每天凌晨會重排、換掉課表的 UUID，API 又只給當週，過了那天就讀不到原本的課表。所以我要的是：訓前看懂、訓後對照，而且資料要留得住。（約 45 秒）');
  const items = [
    ['課表看不懂理由', 'Coach 只給步驟與排課代碼\n例如 TEMPO、ANAEROBIC_SPEED\nApp 裡的說明 API 讀不到'],
    ['計畫與實際分散', '課表在 Coach\n每圈資料在 FIT 檔\n訓練效果在 Connect'],
    ['課表一直在變', 'Coach 每天凌晨重排、換 UUID\nAPI 只回當週\n過了那天就讀不到'],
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
    { text: '訓前　', options: { bold: true } }, { text: '今天這堂要怎麼跑？每一段的目標是什麼？', options: { breakLine: true } },
    { text: '訓後　', options: { bold: true } }, { text: '我做的是不是這堂課？哪一段偏離、偏多少？' },
  ], { x: 2.6, y: 5.4, w: 9.8, h: 1.1, fontSize: 17 });
}

// ── 3. Flow ───────────────────────────────────────────────────────────
{
  const slide = content('問題與流程', '使用流程：課前 → 課後 → 趨勢 → 來源與限制',
    '整個網站照這四步走。第一步課前：課表頁顯示 Coach 的步驟，以及跑步前就寫好的 AI 解說。第二步課後：活動頁先判斷這筆跑步是不是這堂課，再逐段對照計畫和實際。第三步長期趨勢：趨勢頁的訓練熱圖、今年與去年比較、夜間 HRV，以及 InBody 身體組成，都只當背景，不拿來解釋單次訓練。第四步來源與限制：每個數字從哪個快照來、哪些資料過期或缺漏、哪些提醒因此停用。（約 50 秒）');
  const steps = [
    ['課前理解', '課表頁', ['Coach 課表步驟・原始', '步驟加總 vs 預估・程式', '課前 AI 解說與限制'], C.accent1],
    ['課後對照', '活動頁', ['三種配對狀態', '逐段計畫 vs 實際・程式', 'AI 訓後回顧'], C.accent3],
    ['長期趨勢', '趨勢頁・身體組成', ['訓練熱圖、今年 vs 去年', '夜間 HRV（只並排）', 'InBody 標準範圍與誤差'], C.accent5],
    ['來源與限制', '來源與限制頁', ['資料狀態與缺漏', '情境提醒與停用原因', '快照 sha256、已知限制'], C.accent4],
  ];
  steps.forEach(([head, page, items, color], i) => {
    const x = 0.6 + i * 3.08;
    card(slide, x, 1.6, 2.85, 3.6, `flow-${i + 1}`);
    numberBadge(slide, i + 1, x + 0.3, 1.85, color);
    text(slide, head, { x: x + 0.3, y: 2.55, w: 2.4, h: 0.5, fontSize: 21, bold: true });
    text(slide, page, { x: x + 0.3, y: 3.05, w: 2.4, h: 0.4, fontSize: 13, bold: true, color });
    text(slide, bullets(items), { x: x + 0.3, y: 3.55, w: 2.4, h: 2.5, fontSize: 14, color: C.accent3 });
    if (i < steps.length - 1) text(slide, '→', { x: x + 2.83, y: 3.5, w: 0.27, h: 0.5, fontSize: 20, bold: true, color: C.accent3, align: 'center' });
  });
  caption(slide, '使用者：用 Garmin Coach 備賽的跑者（我自己）。網站只在本機執行，沒有站內聊天。', { x: 0.6, y: 5.6, w: 12.1, h: 0.4, fontSize: 13 });
}

// ── 4. Integration trade-offs ─────────────────────────────────────────
pres.addSection({ title: '系統設計' });
{
  const slide = content('系統設計', '整合取捨：一個網站，只搬設計不搬處方',
    '這次我手上有三個東西。coach-log 是主網站，保留它的路由和視覺。training-advisor 是我另一個規則引擎專案，有 18 條規則；我只搬它的設計：資料可用性和停用原因、規則的 ID、版本和來源，以及 InBody 誤差帶這一條。熱天配速放寬、營養、傷病、負荷處方這些會改課表的規則，刻意不搬，因為這個網站只附加提醒，不改 Garmin 的課表。running_page 的目錄已經不存在，我只記成待驗證，沒有重建。也沒有加 FastAPI，靜態流程就夠了。（約 60 秒）');
  const head = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } });
  const rows = [
    [head('專案'), head('角色'), head('採用'), head('不採用・原因')],
    ['coach-log', '唯一主網站', '路由、視覺、快照 → build.py → 靜態 JSON', '—'],
    ['training-advisor', '能力參考（原件唯讀）', '資料可用性與停用原因；規則 ID／版本／來源；InBody 誤差帶', '其餘 16 條處方類規則、仲裁引擎、FastAPI、LLM 敘事：會改課表或需要個人預設'],
    ['running_page', '待驗證', '—', '目錄已不存在；不重建、不阻擋其他工作'],
  ];
  slide.addTable(rows, {
    x: 0.6, y: 1.55, w: 12.1, colW: [2.2, 2.3, 3.9, 3.7], fontSize: 14, color: HEX.dk1,
    border: { type: 'solid', pt: 0.75, color: 'DDDBD3' }, fill: { color: HEX.lt1 }, valign: 'middle', margin: [0.08, 0.12, 0.08, 0.12],
    rowH: [0.5, 0.75, 1.25, 0.75], objectName: 'integration-table',
  });
  card(slide, 0.6, 5.3, 12.1, 1.35, 'principle');
  text(slide, [
    { text: '原則　', options: { bold: true, color: C.accent1 } },
    { text: 'MCP 一律唯讀；提醒只附加、不改寫 Garmin 課表或快照；不加新框架、不加付費 API；整合後不依賴相鄰專案路徑。', options: {} },
  ], { x: 0.95, y: 5.45, w: 11.4, h: 1.05, fontSize: 16, valign: 'middle' });
}

// ── 5. Architecture ───────────────────────────────────────────────────
{
  const slide = content('系統設計', '架構：本機產生解說，網站只讀靜態檔',
    '架構和上次一樣分兩邊。左邊是我的電腦：Claude Code 接 garmin_mcp 和 inbody-api-mcp，帳號登入只在這裡。每次讀到的原始回應都存成快照，記下工具、參數、時間和 sha256；新的擷取不會覆蓋舊的。解說分課前和課後，也寫成 JSON。build.py 負責計算、核對和產生情境提醒，真實和示範資料輸出到兩個不同的檔案。右邊網站只讀這兩個檔，不碰登入，也不呼叫 AI。所以網站上的 AI 解說是「預先產生的快照」，不是即時聊天。（約 55 秒）');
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
  box('原始快照', '每次擷取都保留', 4.8, R3, 1.85, BH, C.accent1, 'n-raw');
  box('AI 解說', '課前／課後（附依據）', 6.95, R3, 1.9, BH, C.accent2, 'n-insight');
  box('build.py', '計算＋核對＋提醒', 9.0, R3, 1.45, BH, C.accent3, 'n-build');
  line(7.15, R2 + BH, 5.9, R3, 'a-claude-raw');
  line(7.9, R2 + BH, 7.9, R3, 'a-claude-insight');
  line(8.85, R3 + BH / 2, 9.0, R3 + BH / 2, 'a-insight-build');
  // raw → build.py routed under the row
  line(5.72, R3 + BH, 5.72, R3 + BH + 0.32, 'a-raw-down', false);
  line(5.72, R3 + BH + 0.32, 9.72, R3 + BH + 0.32, 'a-raw-across', false);
  line(9.72, R3 + BH + 0.32, 9.72, R3 + BH, 'a-raw-up');
  // web side
  box('site.json', 'real／demo 分開', 10.95, R3, 1.8, BH, C.text1, 'n-sitejson');
  box('網站', 'HTML／CSS／JS', 10.95, R1, 1.8, BH, C.accent1, 'n-site');
  line(10.45, R3 + BH / 2, 10.95, R3 + BH / 2, 'a-build-site');
  line(11.85, R3, 11.85, R1 + BH, 'a-sitejson-site');
  caption(slide, '網站只讀 site.json\n不碰登入、不呼叫 AI', { x: 10.95, y: 6.1, w: 1.85, h: 0.6, align: 'center' });
}

// ── 6. Layers & what is checked ───────────────────────────────────────
{
  const slide = content('系統設計', '五層資料，以及 build.py 核對的範圍',
    '網站上每一塊都標了它屬於哪一層。原始資料直接來自 MCP；程式計算是 build.py 算的，包括配速、加總、逐段對照、配對狀態；規則判斷是情境提醒；AI 推論是 Claude Code 寫的；個人觀察是我自己填的 RPE。這裡要講清楚 build.py 核對的範圍：它會檢查 AI 引用的原始值、計算值、白名單算式和綁定欄位，任何一筆不對就停止建置；算式不再用 eval，只能做四則運算和幾個函式。但它不能證明 AI 的推論是對的，測試通過也不代表規則有科學或醫療效力。（約 60 秒）');
  const layers = [
    ['原始資料', C.accent1, 'MCP 快照\n＋sha256'],
    ['程式計算', C.accent3, '配速、加總\n逐段對照、配對'],
    ['規則判斷', C.accent4, '情境提醒\n只附加不改寫'],
    ['AI 推論', C.accent2, '課前解說\n訓後回顧'],
    ['個人觀察', C.accent3, 'RPE 等自填\n沒有儀器量測'],
  ];
  layers.forEach(([head, color, body], i) => {
    const x = 0.6 + i * 2.46;
    card(slide, x, 1.55, 2.25, 1.85, `layer-${i + 1}`);
    tag(slide, head, color, x + 0.25, 1.8, 1.75);
    text(slide, body, { x: x + 0.25, y: 2.4, w: 1.85, h: 1.1, fontSize: 15, color: C.accent3, align: 'center' });
  });
  card(slide, 0.6, 3.75, 5.9, 2.5, 'checked', C.background2);
  text(slide, 'build.py 會核對', { x: 0.95, y: 3.95, w: 5.3, h: 0.4, fontSize: 16, bold: true, color: C.accent6 });
  text(slide, bullets(['引用的原始值＝快照裡的值（sha256 相符）', '引用的計算值＝程式自己算的值', '算式只用白名單（四則、比較、round 等）', '課前解說要寫在跑步前，引用的快照要早於撰寫']), { x: 0.95, y: 4.4, w: 5.4, h: 1.9, fontSize: 14 });
  card(slide, 6.8, 3.75, 5.9, 2.5, 'not-checked', C.background2);
  text(slide, '不會、也不能證明', { x: 7.15, y: 3.95, w: 5.3, h: 0.4, fontSize: 16, bold: true, color: C.accent4 });
  text(slide, bullets(['AI 的自然語言推論是否正確', 'Garmin 為什麼這樣排課（不公開）', '規則的科學或醫療效力', 'InBody 變化與單次表現的因果']), { x: 7.15, y: 4.4, w: 5.4, h: 1.9, fontSize: 14 });
}

// ── 7. Pre-run briefing ───────────────────────────────────────────────
pres.addSection({ title: '實際畫面' });
{
  const slide = content('實際畫面', '課前解說：跑步前就寫好，綁定那一版課表',
    '這是今天 10/8 的 Tempo。左邊是課前解說，10/6 中午寫的，那時還沒跑。它綁的是課表快照，不是活動，所以沒有活動紀錄也能顯示。內容分三塊：Garmin 給的資料、AI 推論的可能目的（標明是推論），以及限制，例如步驟加總 59 分、Garmin 預估 56 分，差 3 分原因未驗證。右邊是這一天的四份快照：10/5 中午它還是 Base，晚上變成 Tempo，UUID 也換了。點舊版本，網站會說這份解說只適用於另一版。（約 60 秒）');
  addPicture(slide, 'shot-plan-pre', { x: 0.6, y: 1.5, w: 5.4, h: 5.2 });
  const hist = addPicture(slide, 'shot-plan-history', { x: 6.5, y: 1.5, w: 6.2, h: 2.0 });
  const old = addPicture(slide, 'shot-plan-old', { x: 6.5, y: hist.y + hist.h + 0.3, w: 6.2, h: 0.6 });
  tag(slide, 'AI 推論', C.accent2, 6.5, old.y + old.h + 0.35, 1.4);
  text(slide, bullets(['寫於 10/6 11:55，資料截至 10/6 11:45', '33 筆依據已核對來源與綁定數值', '舊版本不被新擷取覆蓋', '跑後才寫的解說一律標「回溯解說」']), { x: 6.5, y: old.y + old.h + 0.9, w: 6.2, h: 1.8, fontSize: 15 });
}

// ── 8. Post-run comparison ────────────────────────────────────────────
{
  const slide = content('實際畫面', '課後對照：先確認是不是這堂課，再逐段比較',
    '跑完之後的第一個問題是：這筆跑步是不是那堂課？同一天有跑步不算數，只能算「候選」。10/5 的 Sprint 是「已確認」，因為手錶是從課表啟動的，FIT 檔內嵌的課表名稱和步驟結構，跟跑步前 12:10 存的快照一致。另外 Garmin 的 completed 欄位跑完還是 false，所以不拿來判斷。下面是逐段對照，完全由程式計算：熱身、緩和在目標內，7 趟衝刺全部比目標快端還快。（約 55 秒）');
  const pair = addPicture(slide, 'shot-pairing', { x: 0.6, y: 1.5, w: 8.7, h: 1.45 });
  addPicture(slide, 'shot-compare', { x: 0.6, y: pair.y + pair.h + 0.3, w: 8.7, h: 6.75 - (pair.y + pair.h + 0.3) });
  text(slide, '已確認', { x: 9.8, y: 1.55, w: 2.9, h: 0.7, fontSize: 32, bold: true, color: C.accent6 });
  text(slide, 'FIT 內嵌課表的名稱與步驟結構\n＝跑步前的 Coach 快照', { x: 9.8, y: 2.25, w: 2.9, h: 0.8, fontSize: 13, color: C.accent3 });
  text(slide, '7/7', { x: 9.8, y: 3.25, w: 2.9, h: 0.9, fontSize: 54, bold: true, color: C.accent4 });
  text(slide, '趟衝刺比目標快端還快', { x: 9.8, y: 4.15, w: 2.9, h: 0.45, fontSize: 14, color: C.accent3 });
  caption(slide, '同日只算候選\ncompleted 欄位不採用\n\n休息計畫 7 段、FIT 只記 6 段\n照實呈現，原因未驗證', { x: 9.8, y: 4.9, w: 2.95, h: 1.8 });
}

// ── 9. Long-term trends ───────────────────────────────────────────────
{
  const slide = content('實際畫面', '長期趨勢：1,481 筆活動與 90 晚 HRV',
    '第三步是長期趨勢。我把 Garmin 帳號從 2024 年 11 月第一筆到現在的 1,481 筆活動全部擷取下來。上面是訓練熱圖，一格一天，顏色是跑步加重訓的時間：693 天裡有 603 天有訓練，最長連續 53 天。重點是「沒有擷取」和「沒有活動」分開畫，沒擷取的日子不會被當成休息日。左下是每月跑量，今年和去年同期比較，滑過去才顯示數字；上方的累計兩年都算到 10/6，日期相同才能比，今年少了 106 公里。右下是夜間 HRV 90 晚和當天訓練時間，只是並排呈現，我沒有計算相關，也不推論誰影響誰。這一頁的版面參考了 COROS MCP 的儀表板範例，但只畫我真的有擷取的資料。（約 60 秒）');
  const heat = addPicture(slide, 'shot-trends-heatmap', { x: 0.6, y: 1.5, w: 7.7, h: 2.7 });
  addPicture(slide, 'shot-trends-monthly-hover', { x: 0.6, y: heat.y + heat.h + 0.3, w: 5.5, h: 6.75 - (heat.y + heat.h + 0.3) });
  addPicture(slide, 'shot-trends-hrv', { x: 6.45, y: heat.y + heat.h + 0.3, w: 4.4, h: 6.75 - (heat.y + heat.h + 0.3) });
  text(slide, '603／693', { x: 8.75, y: 1.5, w: 4.0, h: 0.75, fontSize: 36, bold: true, color: C.accent1 });
  text(slide, '天有跑步或重訓（87%）', { x: 8.75, y: 2.25, w: 4.0, h: 0.4, fontSize: 14, color: C.accent3 });
  text(slide, '−106 km', { x: 8.75, y: 2.85, w: 4.0, h: 0.75, fontSize: 36, bold: true, color: C.accent4 });
  text(slide, '今年 1/1–10/6 跑量 vs 去年同一段日期', { x: 8.75, y: 3.6, w: 4.0, h: 0.4, fontSize: 14, color: C.accent3 });
  tag(slide, '程式計算', C.accent3, 11.05, heat.y + heat.h + 0.35, 1.5);
  caption(slide, '沒擷取的日子\n不當休息日\n\nHRV 只並排\n不算相關、\n不推因果', { x: 11.05, y: heat.y + heat.h + 0.9, w: 1.7, h: 2.0, fontSize: 12 });
}

// ── 10. Context reminders, sources & limits ───────────────────────────
pres.addSection({ title: '驗收與限制' });
{
  const slide = content('驗收與限制', '情境提醒與限制：只提醒，不改課表',
    '首頁有情境提醒，設計從 training-advisor 搬來，每條規則有 ID、版本、來源和限制。例如 CL-DATA-02 提醒這週有好幾天的課表換過 UUID；CL-DATA-04 提醒有跑步當天沒有課表快照，網站不會把它們當成休息日或輕鬆跑。資料狀態不只看檔案有沒有，還看必要欄位、涵蓋日期和用途：天氣只有活動當下的歷史資料，不能當預報，所以熱天提醒停用並寫出原因。提醒只附加說明，不會修改 Garmin 的課表或快照，這點有測試保證。右邊是實測 Garmin Coach 得到的限制。（約 55 秒）');
  const alerts = addPicture(slide, 'shot-alerts', { x: 0.6, y: 1.5, w: 6.4, h: 3.0 });
  tag(slide, '規則判斷', C.accent4, 0.6, alerts.y + alerts.h + 0.3, 1.6);
  text(slide, bullets(['7 條規則，各有 ID、版本、來源、限制', '資料過期或缺必要欄位 → 相依規則停用並寫原因', '熱天提醒停用：只有歷史天氣，沒有預報', '不移植配速放寬、營養、傷病、負荷處方']),
    { x: 0.6, y: alerts.y + alerts.h + 0.8, w: 6.4, h: 6.75 - (alerts.y + alerts.h + 0.8), fontSize: 14 });
  text(slide, '實測得到的限制', { x: 7.4, y: 1.55, w: 5.3, h: 0.45, fontSize: 18, bold: true, color: C.accent1 });
  text(slide, bullets([
    'Coach API 只回當週；沒在當天擷取 → 課表永久未知',
    '每天凌晨與跑完後重排、換 UUID；completed 不可靠',
    '配速目標單位 m/s，low／high 與直覺相反',
    '只有從課表啟動的活動，FIT 才有逐段資料',
    'Garmin 不公開排課理由：AI 只能推論並標明',
    '缺值保留未知（null），不當 0；未知類型不當輕鬆跑',
    'InBody 沒有量測條件資料，只作長期背景',
  ]), { x: 7.4, y: 2.1, w: 5.3, h: 4.6, fontSize: 15 });
}

// ── 11. Acceptance ────────────────────────────────────────────────────
{
  const slide = content('驗收與限制', '驗收：58 項測試，逐項對應需求',
    '驗收方式是把每一條需求對應到測試或實際畫面。測試共 58 項，只用 Python 標準函式庫，在 Python 3.9 和 3.14 都通過。重點是「錯的東西會不會被擋下來」：錯誤的引用、錯誤的數值、不允許的算式，以及跑完才寫卻標成課前的解說，都會讓建置失敗。網站在桌面和 375 像素寬都檢查過，分頁可以用方向鍵操作。表格最右邊一欄區分：用真實資料實測過的，以及只用合成示範資料驗證的。（約 55 秒）');
  const head = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 } } });
  const rows = [
    [head('驗收項目'), head('證據'), head('資料')],
    ['沒有活動也能顯示課前解說', '測試＋課表頁 10/8', '真實＋示範'],
    ['同日多筆、UUID 變更、未配對', '測試 9 項＋課表頁', '真實；同日兩筆為示範'],
    ['缺資料不當休息、未知類型不當輕鬆跑', '測試 3 項', '示範'],
    ['過期或缺欄位 → 停用相依提醒並說明', '測試 2 項（--as-of 可重現）', '示範'],
    ['提醒不修改課表或快照', '比對內容與所有檔案 sha256', '示範'],
    ['錯誤引用／數值／算式、時序錯誤被拒絕', '測試 16 項', '示範＋真實'],
    ['既有頁面與跑後解說不受影響', '舊測試 17 項；10/4、10/5 解說通過', '真實'],
    ['窄螢幕、鍵盤、空狀態、載入失敗', '瀏覽器實測', '真實＋示範'],
  ];
  slide.addTable(rows, {
    x: 0.6, y: 1.5, w: 12.1, colW: [4.6, 4.2, 3.3], fontSize: 14, color: HEX.dk1,
    border: { type: 'solid', pt: 0.75, color: 'DDDBD3' }, fill: { color: HEX.lt1 }, rowH: 0.52, valign: 'middle', margin: [0.05, 0.12, 0.05, 0.12],
    objectName: 'acceptance-table',
  });
  caption(slide, '沒有驗證：AI 推論本身是否正確、規則的科學或醫療效力、Windows 上的字型。', { x: 0.6, y: 6.4, w: 12.1, h: 0.4, fontSize: 13 });
}

// ── 12. Status & next ─────────────────────────────────────────────────
pres.addSection({ title: '結語' });
{
  const slide = content('結語', '現況與下一步',
    '最後整理現況。已實作而且用真實資料實測過的：課表快照與歷次版本、10/8 Tempo 的課前解說、10/5 Sprint 的已確認配對和逐段對照、情境提醒與資料狀態。只用合成示範資料驗證的：同一天兩筆跑步、未知類型、缺距離這些邊界情況。還沒做的：今天跑完 Tempo 之後補訓後回顧、本機的 RPE 和筆記、行程衝突，以及部署，部署前要先決定哪些健康資料可以公開。最後再強調一次：網站上的 AI 解說都是預先產生的快照，不是即時聊天。謝謝大家。（約 50 秒）');
  const rows = [
    ['已實作・真實資料實測', 'accent6', ['課表快照與歷次版本（UUID 變更）', '10/8 Tempo 課前解說（跑步前寫）', '10/5 Sprint 已確認配對＋逐段對照', '趨勢頁：1,481 筆活動、HRV 90 晚']],
    ['示範資料（合成）', 'accent4', ['同日兩筆：已確認＋候選', '未知類型、缺距離、未配對', '固定基準時間，可重現']],
    ['規劃中・未完成', 'accent3', ['10/8 跑完後補訓後回顧', '本機 RPE／筆記、行程衝突', '每天自動擷取快照', '部署（先決定健康資料是否公開）']],
  ];
  rows.forEach(([head, color, items], i) => {
    const y = 1.5 + i * 1.5;
    card(slide, 0.6, y, 12.1, 1.28, `row-${i + 1}`);
    tag(slide, head, C[color], 0.9, y + 0.46, 2.6);
    const left = items.slice(0, Math.ceil(items.length / 2));
    const right = items.slice(Math.ceil(items.length / 2));
    text(slide, bullets(left), { x: 3.8, y: y + 0.2, w: 4.4, h: 0.95, fontSize: 15, valign: 'middle' });
    if (right.length) text(slide, bullets(right), { x: 8.35, y: y + 0.2, w: 4.25, h: 0.95, fontSize: 15, valign: 'middle' });
  });
  text(slide, 'AI 解說是本機預先產生的快照，不是站內即時聊天；Garmin 不公開排課理由，AI 只能推論並標明。', { x: 0.6, y: 6.15, w: 12.1, h: 0.5, fontSize: 16, color: C.accent2, bold: true });
}

function speakerNotes() {
  const seconds = (note) => Number((note.match(/約 (\d+) 秒/) || [])[1] || 0);
  const total = notes.reduce((sum, n) => sum + seconds(n.note), 0);
  const lines = [
    '# 講稿：Coach Log（GAE265 個人專題，2026-10-08）',
    '',
    '> 由 `presentation/build_deck.js` 產生，與投影片備忘稿同一份來源；要改講稿請改 build_deck.js 再執行 `node build_deck.js`。上一版（10/6 早上）保存在 `presentation/archive/`。',
    '',
    `共 ${notes.length} 頁，逐頁口述約 ${Math.round(total / 60)} 分鐘。若做現場展示，第 7–9 頁改成切到網站（見下一節），口述可縮短。`,
    '',
  ];
  notes.forEach((n, i) => {
    lines.push(`## ${i + 1}. ${n.title}`, '', n.note, '');
  });
  lines.push(
    '## 現場網站展示順序（約 3 分鐘，取代第 7–9 頁）',
    '',
    '事前：專案根目錄執行 `python3 build.py`、`python3 build.py --dataset demo` 與 `node serve.mjs 8123`，瀏覽器開 http://localhost:8123 。',
    '',
    '1. **首頁**：右上角「真實資料」標示；情境提醒；本週課表的「課前解說」徽章與「改過 n 次」。',
    '2. 點本週課表的 **10/8 Tempo** → 課表頁：步驟（原始）、步驟加總 vs 預估（程式）、課前 AI 解說，展開「依據」看來源。',
    '3. 往下：配對「尚未進行」、4 份歷次快照 → 點 10/5 12:10 的「看這一版」，看到「解說只適用於另一版本」。',
    '4. 回首頁 → 訓練日誌的 **10/5 Sprint** → 活動頁：已確認配對與依據 → 課表 vs 實際 → AI 訓後回顧（課表解說分頁標「回溯解說」）。',
    '5. **趨勢**：訓練熱圖（沒擷取的日子是虛線格）→ 每月跑量滑過 5 月看兩年數字 → 每週跑量的點數＝次數 → 夜間 HRV。\n6. **身體組成**：InBody 標準範圍長條、體重組成、變化 vs 同日誤差帶。',
    '7. **來源與限制**：資料狀態（天氣預報＝沒有資料）、規則清單（CL-ENV-01 停用原因）、原始快照 sha256。',
    '8. 點右上角切到 **示範資料**：10/4 同日兩筆（已確認＋候選）、類型未知、距離未知。',
    '9.（時間夠）終端機執行 `python3 -m unittest discover -s tests`（58 項）。',
    '',
    '備案：網站打不開時改用投影片截圖；`presentation/2026-10-08-project-demo.pdf` 是 PDF 備援。截圖擷取於 2026-10-06 中午，首頁的「今天」會隨日期改變。',
    '',
    '## 簡報前檢查',
    '',
    '- 10/8 早上用 Claude Code 重新擷取 Coach 當週課表（`get_garmin_coach_workouts`、新 UUID 的 `get_workout_by_id`），用 `scripts/add_snapshot.py` 登錄後 `python3 build.py`。沒有重新擷取時，網站會顯示課表快照過期（CL-DATA-01）——這也可以當作展示的例子。',
    '- 若 10/8 Tempo 的 UUID 又換了：課前解說仍綁 10/6 的版本，網站會標明；不要把它改標成新版本的課前解說。',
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
