import { h } from '../dom.js';
import { pace, dayLabel } from '../format.js';
import { planSentence } from './common.js';

// 「名詞」 page: what Garmin's workout names, heart-rate zones and after-run numbers mean, in plain words,
// with the English term the watch shows. Examples come from the runner's own data when there is some.
// Ranges and descriptions are paraphrased from the Forerunner 955 owner's manual (running-dynamics colour
// gauges, heart-rate zone calculations, Training Effect); they describe Garmin's scales, not targets.

const Z = ['var(--z1)', 'var(--z2)', 'var(--z3)', 'var(--z4)', 'var(--z5)'];
const G = { purple: 'var(--gz-purple)', blue: 'var(--gz-blue)', green: 'var(--gz-green)', orange: 'var(--gz-orange)', red: 'var(--gz-red)' };

const WORKOUTS = [
  { key: 'recovery', lab: (v1) => `明顯低於 VT1（${v1} bpm 以下，越輕越好）`, en: 'Recovery', zh: '恢復跑', level: 1, zone: 'Z1–Z2', talk: '可以輕鬆聊天', names: ['Recovery'], benefit: 'RECOVERY',
    what: '很慢、很短的跑，通常排在辛苦的課之後。',
    why: '讓身體從前幾天的課恢復、維持跑感。它不是用來進步的，跑快了反而失去意義。' },
  { key: 'base', lab: (v1) => `低於 VT1（${v1} bpm 以下）`, en: 'Base', zh: '基礎有氧跑', level: 2, zone: 'Z2', talk: '可以說完整的句子', names: ['Base'], benefit: 'AEROBIC_BASE',
    what: '穩定、輕鬆的配速跑，是 Garmin Coach 排最多的課。',
    why: '累積有氧能力：心肺、微血管、用脂肪供能的效率。大部分的進步來自這種「不累」的跑。' },
  { key: 'long', lab: (v1) => `低於 VT1（${v1} bpm 以下）；後段可能略高`, en: 'Long Run', zh: '長距離跑（LSD）', level: 2, zone: 'Z2', talk: '可以說完整的句子', names: ['Long Run'],
    what: 'LSD 是 Long Slow Distance：比平常跑得久，但一樣輕鬆。LSD 是跑者的說法，Garmin Coach 叫 Long Run。',
    why: '練耐力，也練長時間的補給和專注；半馬、全馬最重要的課。' },
  { key: 'tempo', lab: (v1, v2) => `VT1 到 VT2 之間（${v1}–${v2} bpm）`, en: 'Tempo', zh: '節奏跑', level: 3, zone: 'Z3', talk: '只能說短句', names: ['Tempo'], benefit: 'TEMPO',
    what: '「舒服地辛苦」的配速，持續 20–40 分鐘，或分成幾段。',
    why: '提高能長時間維持的速度。' },
  { key: 'threshold', lab: (v1, v2) => `接近 VT2（約 ${v2 - 5}–${v2} bpm）`, en: 'Threshold', zh: '閾值跑', level: 4, zone: 'Z4', talk: '只能說幾個字', names: ['Threshold'], benefit: 'LACTATE_THRESHOLD',
    what: '接近乳酸閾值的強度：再快一點，疲勞就會很快累積。通常分段，例如 3 × 10 分鐘。',
    why: '把閾值往上推，比賽配速才撐得住。Garmin 跑後的主要效益叫 Lactate Threshold。' },
  { key: 'vo2max', lab: (v1, v2) => `高於 VT2（${v2} bpm 以上）`, en: 'VO2 Max', zh: '最大攝氧量間歇', level: 5, zone: 'Z5', talk: '說不出話', names: ['VO2 Max', 'Intervals'], benefit: 'VO2MAX',
    what: '3–5 分鐘的快跑，中間慢跑休息，重複幾趟；也常叫 Intervals（間歇跑）。',
    why: '提高心肺能送到肌肉的最大氧氣量（VO2 Max）。' },
  { key: 'anaerobic', lab: (v1, v2) => `高於 VT2；每趟太短，以配速為準`, en: 'Anaerobic', zh: '無氧間歇', level: 6, zone: 'Z5', talk: '說不出話', names: ['Anaerobic'], benefit: 'ANAEROBIC_CAPACITY',
    what: '30 秒到 2 分鐘的很快跑，中間休息比較久。',
    why: '練短時間的高強度輸出。Garmin 跑後的主要效益叫 Anaerobic Capacity。' },
  { key: 'sprint', lab: () => '看配速（心率來不及反應）', en: 'Sprint', zh: '衝刺', level: 7, zone: '看配速，不看心率', talk: '—', names: ['Sprint'], benefit: 'ANAEROBIC_SPEED',
    what: '10–30 秒接近全力的衝刺，每趟之間休息到完全恢復。',
    why: '練神經肌肉、步頻與爆發力。每趟太短，心率還來不及升上去就結束了，所以 Coach 用配速當目標，不用心率。' },
];

// Garmin Coach's workout_type codes, translated word by word. Garmin does not publish what they mean.
const CODES = {
  BASE: 'Base（基礎）', TEMPO: 'Tempo（節奏）', RECOVERY: 'Recovery（恢復）', ANAEROBIC_SPEED: '無氧・速度：Sprint 課',
  REST_POSTPONED_BASE: '休息延後的 Base', AEROBIC_LOW_SHORTAGE_BASE: '低強度有氧不足 → Base',
  RUNNING_HISTORY_SHORTENED_BASE: '依跑步紀錄縮短的 Base', TRAINING_READINESS_BASE: '依訓練準備度排的 Base',
  BEFORE_EVENT_TEMPO: '賽前的 Tempo', FORCED_REST: '強制休息', EASY_WEEK_LOAD_REST: '輕鬆週・負荷休息',
};

const ZONES = [
  { pct: '50–60%', feel: '很輕鬆，呼吸平順', use: '暖身、緩和、恢復' },
  { pct: '60–70%', feel: '輕鬆，呼吸稍深，還能聊天', use: '有氧基礎（Base、Long Run）' },
  { pct: '70–80%', feel: '中等，說話開始吃力', use: '有氧能力（Tempo）' },
  { pct: '80–90%', feel: '快、有點不舒服，呼吸用力', use: '乳酸閾值與速度（Threshold）' },
  { pct: '90–100%', feel: '接近全力，撐不久', use: '最大攝氧量與無氧（VO2 Max、Anaerobic）' },
];

// Forerunner 955 colour gauges (chest-strap values), ascending; lo inclusive, hi exclusive
const band = (color, lo, hi, text) => ({ color: G[color], lo, hi, text });
const GAUGES = {
  cadence: [band('red', null, 153, '<153'), band('orange', 153, 164, '153–163'), band('green', 164, 174, '164–173'),
    band('blue', 174, 184, '174–183'), band('purple', 184, null, '>183')],
  gct: [band('purple', null, 218, '<218'), band('blue', 218, 249, '218–248'), band('green', 249, 278, '249–277'),
    band('orange', 278, 309, '278–308'), band('red', 309, null, '>308')],
  balance: [band('red', null, null, '左 52.3+'), band('orange', null, null, '左 50.8+'), band('green', null, null, '50/50 ±0.7'),
    band('orange', null, null, '右 50.8+'), band('red', null, null, '右 52.3+')],
  vo: [band('purple', null, 6.4, '<6.4'), band('blue', 6.4, 8.2, '6.4–8.1'), band('green', 8.2, 9.8, '8.2–9.7'),
    band('orange', 9.8, 11.6, '9.8–11.5'), band('red', 11.6, null, '>11.5')],
  vr: [band('purple', null, 6.1, '<6.1'), band('blue', 6.1, 7.5, '6.1–7.4'), band('green', 7.5, 8.7, '7.5–8.6'),
    band('orange', 8.7, 10.2, '8.7–10.1'), band('red', 10.2, null, '>10.1')],
};

export const DYNAMICS = [
  { key: 'cadence', field: 'cadence_spm', en: 'Cadence', zh: '步頻', unit: 'spm', digits: 0, gauge: 'cadence',
    what: '每分鐘跑幾步，左右腳都算（spm = steps per minute）。',
    read: '同一個人跑得越快，步頻通常越高；身高較高的人步頻通常稍低。' },
  { key: 'stride', field: 'stride_m', en: 'Stride Length', zh: '步幅', unit: 'm', digits: 2,
    what: '一步跨多遠：一腳落地到另一腳落地的距離。',
    read: '速度＝步頻 × 步幅。想跑快不是只能把步子拉大；跨太大，腳落在身體前方，反而像在踩煞車。' },
  { key: 'gct', field: 'gct_ms', en: 'Ground Contact Time', zh: '觸地時間', unit: 'ms', digits: 0, gauge: 'gct',
    what: '每一步腳踩在地上的時間，單位是毫秒（1 秒＝1000 毫秒）。',
    read: '跑得越快通常越短；輕鬆跑比較長是正常的，不用刻意縮短。' },
  { key: 'balance', field: null, en: 'Ground Contact Time Balance', zh: '觸地時間平衡', unit: '%', gauge: 'balance',
    what: '左右腳觸地時間的比例，50% 對 50% 代表完全對稱。',
    read: '偏差變大可能和疲勞、舊傷或跑姿有關，適合和自己以前比；要有能分辨左右的感測器（例如 HRM-Pro）才量得到。' },
  { key: 'vo', field: 'vo_cm', en: 'Vertical Oscillation', zh: '垂直振幅', unit: 'cm', digits: 1, gauge: 'vo',
    what: '每一步身體（胸前的感測器）上下彈多高。',
    read: '彈得高代表有些力氣用在往上，而不是往前；要和步幅一起看，所以有下面的垂直比。' },
  { key: 'vr', field: 'vr_pct', en: 'Vertical Ratio', zh: '垂直比', unit: '%', digits: 1, gauge: 'vr',
    what: '垂直振幅 ÷ 步幅：每往前跑一步，身體上下彈了步幅的百分之幾。',
    read: '越低通常代表跑得越「省」。它和身高無關，比垂直振幅更適合拿來和別人比。' },
  { key: 'power', field: 'power_w', en: 'Running Power', zh: '跑步功率', unit: 'W', digits: 0,
    what: '每秒輸出多少能量（瓦）。上坡、逆風時，同樣的配速功率會更高。',
    read: '心率要一段時間才反應，功率沒有延遲，適合控制短間歇；不同品牌、不同裝置的功率不能互相比。' },
];

const TE = [
  [0, '沒有效果', 'No Benefit'], [1, '少量效果', 'Minor Benefit'], [2, '維持體能', 'Maintaining'],
  [3, '提升體能', 'Improving'], [4, '大幅提升', 'Highly Improving'], [5, '過量', 'Overreaching'],
];

/** Where `value` sits on a gauge of equal-width colour bands, 0–1 (open-ended bands as wide as their neighbour). */
function gaugePos(bands, value) {
  const i = bands.findIndex((b) => b.hi == null || value < b.hi);
  const b = bands[i];
  const width = b.lo != null && b.hi != null ? b.hi - b.lo
    : b.hi == null ? bands[i - 1].hi - bands[i - 1].lo : bands[i + 1].hi - bands[i + 1].lo;
  const lo = b.lo ?? b.hi - width;
  const inside = Math.min(1, Math.max(0, (value - lo) / width));
  return Math.min(0.98, Math.max(0.02, (i + inside) / bands.length));
}

export function gauge(kind, value, label) {
  const bands = GAUGES[kind];
  const mark = value != null && bands.every((b) => b.lo != null || b.hi != null)
    ? h('span', { class: 'gauge-mark', style: `left:${(gaugePos(bands, value) * 100).toFixed(1)}%` }, h('span', {}, label))
    : null;
  return h('div', { class: 'gauge', role: 'img', 'aria-label': `Garmin 色條：${bands.map((b) => b.text).join('、')}${mark ? `；${label}` : ''}` },
    h('div', { class: 'gauge-bar' }, bands.map((b) => h('span', { style: `background:${b.color}` })), mark),
    h('div', { class: 'gauge-labels' }, bands.map((b) => h('span', {}, b.text))));
}

function fixed(value, digits) {
  return value == null ? null : Number(value).toFixed(digits);
}

/** The newest run that has running dynamics, with its activity. */
function latestDynamics(ctx) {
  for (const a of ctx.site.activities) {
    const d = ctx.site.details[String(a.id)];
    if (d?.dynamics) return { a, d };
  }
  return null;
}

function anchor(key) {
  return `#/glossary/${key}`;
}

function term(key, title, ...children) {
  return h('article', { class: 'card term', id: `g-${key}` }, h('h3', {}, ...title), ...children);
}

function en(text) {
  return h('span', { class: 'term-en' }, text);
}

function ladder() {
  return h('div', { class: 'ladder', role: 'list' },
    WORKOUTS.map((w) => h('a', { class: 'ladder-row', role: 'listitem', href: anchor(w.key) },
      h('span', { class: 'ladder-name' }, w.en, h('small', {}, w.zh)),
      h('span', { class: 'ladder-track' }, h('span', { class: 'ladder-bar', style: `width:${(w.level / 7) * 100}%;background:${Z[Math.min(w.level, 5) - 1]}` })),
      h('span', { class: 'ladder-zone' }, w.zone))),
    h('div', { class: 'ladder-axis' }, h('span', {}, '輕鬆'), h('span', {}, '越來越辛苦，時間越來越短 →'), h('span', {}, '全力')));
}

function hrCeiling(steps) {
  const all = steps.flatMap((s) => (s.kind === 'repeat' ? s.steps ?? [] : [s]));
  const highs = all.filter((s) => s.target?.type === 'hr').map((s) => s.target.high);
  return highs.length ? Math.max(...highs) : null;
}

function example(ctx, w, lab) {
  const snap = [...ctx.site.workout_snapshots].reverse().find((s) => w.names.includes(s.name) && s.detail?.steps?.length);
  if (!snap) return null;
  const ceiling = hrCeiling(snap.detail.steps);
  const above = lab && ['recovery', 'base', 'long'].includes(w.key) && ceiling && ceiling > lab.vt1_bpm ? ceiling - lab.vt1_bpm : null;
  return h('p', { class: 'note' }, 'Coach 給你排的：',
    h('a', { href: `#/plan/${snap.date}/${encodeURIComponent(snap.id)}` }, `${dayLabel(snap.date)} ${snap.name}`),
    `｜${planSentence(snap.detail.steps, snap.detail.main_label)}`,
    above ? `。心率上限 ${ceiling}，比你的 VT1（${lab.vt1_bpm}）高 ${above} bpm` : '');
}

function workoutsSection(ctx) {
  const lab = ctx.site.profile?.lab?.vt1_bpm && ctx.site.profile.lab.vt2_bpm ? ctx.site.profile.lab : null;
  const codes = [...new Set(ctx.site.workout_snapshots.map((s) => s.workout_type).filter(Boolean))].sort();
  return h('section', { class: 'section', id: 'g-workouts' },
    h('div', { class: 'section-head' }, h('h2', {}, '課表類型：Coach 排的是什麼課')),
    h('p', { class: 'muted' }, '越往下越辛苦、每段越短。「說話測試」最簡單：跑的時候還能說幾個字，大概就知道在哪個強度。'),
    ladder(),
    h('div', { class: 'terms' }, WORKOUTS.map((w) => term(w.key, [w.en, ' ', h('span', { class: 'term-zh' }, w.zh)],
      h('p', {}, w.what),
      h('p', { class: 'kv-line' }, h('b', {}, '為什麼練：'), w.why),
      h('p', { class: 'kv-line' }, h('b', {}, '說話測試：'), w.talk, h('b', { style: 'margin-left:12px' }, '大約心率區間：'), w.zone),
      lab ? h('p', { class: 'kv-line' }, h('b', {}, '依你的實驗室閾值：'), w.lab(lab.vt1_bpm, lab.vt2_bpm), h('span', { class: 'term-en' }, ' 個人實測')) : null,
      example(ctx, w, lab)))),
    codes.length ? h('details', { class: 'card', style: 'margin-top:12px' },
      h('summary', {}, `Coach 的排課代碼（你的課表裡出現過 ${codes.length} 種）`),
      h('p', { class: 'note' }, 'Garmin 沒有公開這些代碼的定義；下面只是照字面翻譯，不代表知道 Coach 為什麼這樣排。'),
      h('ul', { class: 'plain-list' }, codes.map((c) => h('li', {}, h('code', {}, c), '：', CODES[c] ?? '（沒有對照）')))) : null);
}

function zoneBar(zones) {
  const top = zones[4].high ?? zones[4].low + 15;
  const total = top - zones[0].low;
  return h('div', { class: 'zonebar' },
    zones.map((z, i) => h('div', { class: 'zonebar-seg', style: `flex:${((z.high ?? top) - z.low + 1) / total};background:${Z[i]}` },
      h('b', {}, `Z${z.zone}`), h('span', {}, z.high ? `${z.low}–${z.high}` : `${z.low}+`))));
}

function versusLab(z, lab) {
  const high = z.high ?? 999;
  if (high < lab.vt1_bpm) return '低於 VT1';
  if (z.low <= lab.vt1_bpm) return `跨過 VT1（${lab.vt1_bpm}）`;
  if (high < lab.vt2_bpm) return 'VT1 到 VT2 之間';
  if (z.low <= lab.vt2_bpm) return `跨過 VT2（${lab.vt2_bpm}）`;
  return '高於 VT2';
}

function labCard(lab, zones) {
  const bottom = zones?.[0]?.low ?? 90;
  const top = lab.max_hr_bpm ?? zones?.[4]?.high ?? lab.vt2_bpm + 20;
  const seg = (from, to, color, title, text) => h('div', { class: 'zonebar-seg', style: `flex:${Math.max(1, to - from)};background:${color}` },
    h('b', {}, title), h('span', {}, text));
  return h('div', { class: 'card', id: 'g-lab' },
    h('p', { style: 'margin-top:0' }, h('b', {}, '你的實驗室閾值（個人實測）')),
    h('div', { class: 'zonebar' },
      seg(bottom, lab.vt1_bpm, Z[1], '低強度', `< ${lab.vt1_bpm}`),
      seg(lab.vt1_bpm, lab.vt2_bpm, Z[2], '中強度', `${lab.vt1_bpm}–${lab.vt2_bpm}`),
      seg(lab.vt2_bpm, top, Z[4], '高強度', `> ${lab.vt2_bpm}`)),
    h('p', {}, h('b', {}, 'VT1（第一換氣閾值）'), `約 ${lab.vt1_bpm} bpm：呼吸開始明顯加深的點，低於它可以跑很久。`,
      h('b', { style: 'margin-left:6px' }, 'VT2（第二換氣閾值）'), `約 ${lab.vt2_bpm} bpm：再往上就撐不久，接近 Garmin 說的乳酸閾值。`),
    h('p', { class: 'note' }, [lab.date && `${lab.date} `, lab.source, lab.max_hr_bpm && `；最高心率 ${lab.max_hr_bpm}${lab.max_hr_note ? `（${lab.max_hr_note}）` : ''}`].filter(Boolean).join(''),
      '。這是你提供的實測值，網站只拿來對照，不會改手錶的設定。'));
}

function zonesSection(ctx) {
  const hz = ctx.site.hr_zones;
  const lab = ctx.site.profile?.lab?.vt1_bpm && ctx.site.profile.lab.vt2_bpm ? ctx.site.profile.lab : null;
  const basis = !hz ? null
    : hz.basis === 'settings'
      ? `你的手錶設定：依 ${hz.method_label ?? hz.method}` + [hz.max_hr && `最大心率 ${hz.max_hr}`, hz.resting_hr && `安靜心率 ${hz.resting_hr}`, hz.lthr && `閾值心率 ${hz.lthr}`].filter(Boolean).map((t) => `、${t}`).join('') + ' bpm。'
      : 'Garmin 在你某次跑步時使用的區間（還沒同步到手錶的區間設定，同步後會換成設定值）。';
  // floors that are not the default 50/60/70/80/90 % of max HR were set by hand
  const adjusted = hz?.basis === 'settings' && hz.method === 'HR_MAX' && hz.max_hr
    && hz.zones.some((z, i) => Math.abs(z.low - Math.round(hz.max_hr * (0.5 + 0.1 * i))) > 2);
  return h('section', { class: 'section', id: 'g-zones' },
    h('div', { class: 'section-head' }, h('h2', {}, '心率區間 Z1–Z5（Heart Rate Zones）')),
    lab ? labCard(lab, hz?.zones) : null,
    hz ? h('div', { class: 'card' }, h('p', { style: 'margin-top:0' }, h('b', {}, '你的手錶區間（bpm）')), zoneBar(hz.zones), h('p', { class: 'note' }, basis,
      adjusted ? ' 五區的邊界有手動調整過，所以和下表「預設：最大心率的百分比」換算出來的不一樣；手錶和本站都以你設定的 bpm 為準。' : '')) : null,
    h('div', { class: 'table-wrap' }, h('table', { class: 'zones-table' },
      h('thead', {}, h('tr', {}, h('th', {}, '區間'), h('th', {}, '預設：最大心率的'), hz ? h('th', {}, '你的 bpm') : null,
        hz && lab ? h('th', {}, '對照實驗室') : null, h('th', {}, '感覺'), h('th', {}, '練什麼'))),
      h('tbody', {}, ZONES.map((z, i) => h('tr', {},
        h('td', {}, h('span', { class: 'zone-dot', style: `background:${Z[i]}` }), `Z${i + 1}`),
        h('td', {}, z.pct),
        hz ? h('td', {}, hz.zones[i].high ? `${hz.zones[i].low}–${hz.zones[i].high}` : `${hz.zones[i].low}+`) : null,
        hz && lab ? h('td', {}, versusLab(hz.zones[i], lab)) : null,
        h('td', {}, z.feel), h('td', {}, z.use)))))),
    term('zone-basis', ['區間是怎麼算的？', en('Zones Based On')],
      h('p', {}, 'Garmin 有三種算法，在手錶上選（BPM 是直接手動輸入每一區）：'),
      h('ul', { class: 'plain-list' },
        h('li', {}, h('b', {}, '%Max HR（最大心率的百分比）：'), '預設。只看最大心率，最簡單；但用年齡估的最大心率常常差很多，最好用比賽或實驗室實測的值。'),
        h('li', {}, h('b', {}, '%HRR（心率儲備 Heart Rate Reserve）：'), '把安靜心率也算進去：（最大 − 安靜）× 百分比 ＋ 安靜。安靜心率低、體能好的人，用它通常比較貼近感覺。'),
        h('li', {}, h('b', {}, '%LTHR（乳酸閾值心率）：'), '以閾值心率當 100%，最貼近訓練強度；要先測出閾值心率（手錶有引導測驗 Lactate Threshold test，或實驗室）。')),
      h('p', { class: 'note' }, '在 Forerunner 955 上改：長按上鍵 → User Profile → Heart Rate & Power Zones → Heart Rate → Zones → Based On。可以只替跑步另設一組（sport profile）。')));
}

function dynamicsSection(ctx, latest) {
  const d = latest?.d.dynamics;
  const who = latest ? h('p', { class: 'muted' }, '下面的「你」是最近一次有跑步動態的跑步：',
    h('a', { href: `#/activity/${latest.a.id}` }, `${dayLabel(latest.a.date)} ${latest.a.name}`), '。') : null;
  const speed = d?.cadence_spm && d?.stride_m ? (d.cadence_spm * d.stride_m) / 60 : null;
  return h('section', { class: 'section', id: 'g-dynamics' },
    h('div', { class: 'section-head' }, h('h2', {}, '跑步動態（Running Dynamics）：腳步和身體怎麼動')),
    h('p', { class: 'muted' }, '色條是 Garmin 手冊裡的分級（Forerunner 955、胸前感測器）：拿你和其他跑者比，綠色是中間 40%，紫色、藍色是前段。它不是目標，配速、身高、地形都會影響。這些數字大多要戴胸帶或跑步動態感測器（例如 HRM-Pro）才有。'),
    who,
    speed ? h('div', { class: 'card formula' },
      h('b', {}, '速度＝步頻 × 步幅'),
      h('p', {}, `${fixed(d.cadence_spm, 1)} 步／分 × ${fixed(d.stride_m, 2)} m ＝ 每分鐘 ${Math.round(speed * 60)} m，換成配速是每公里 ${pace(1000 / speed)}。`),
      h('p', { class: 'note' }, '想跑快，可以加快步頻、也可以拉長步幅；大多數人是兩者一起變。')) : null,
    h('div', { class: 'terms' }, DYNAMICS.map((m) => {
      const value = m.field ? d?.[m.field] : null;
      const mine = value != null ? `你：${fixed(value, m.digits)} ${m.unit}` : null;
      return term(m.key, [m.zh, en(m.en)],
        h('p', {}, m.what),
        m.gauge ? gauge(m.gauge, value, mine) : mine ? h('p', { class: 'mine' }, mine) : null,
        h('p', { class: 'kv-line' }, h('b', {}, '怎麼看：'), m.read));
    }), economyTerm(ctx)));
}

/** Easy runs (Base / Long Run): metres per heartbeat, the proxy for economy a Forerunner 955 can give. */
function economyRows(ctx) {
  // the workout the watch actually ran (FIT) first; a same-day snapshot only when the pairing is confirmed
  // (a run on a Base day that was not started from it can be anything)
  const easy = (a) => {
    const p = a.pairing;
    const name = p?.fit_workout ?? (p?.status === 'confirmed' ? ctx.snapshots.get(p.snapshot_id)?.name : null);
    return name ? ['Base', 'Long Run'].includes(name) : /(^|- )(Base|Long Run)$/.test(a.name);
  };
  return ctx.site.activities
    .filter((a) => a.kind === 'run' && a.avg_hr && a.distance_m && a.duration_s && easy(a))
    .slice(0, 6)
    .map((a) => ({ a, perBeat: a.distance_m / (a.avg_hr * (a.duration_s / 60)), temp: ctx.site.details[String(a.id)]?.weather?.temp_c }));
}

function economyTerm(ctx) {
  const rows = economyRows(ctx);
  return term('economy', ['跑步經濟性', en('Running Economy')],
    h('p', {}, '同樣的速度用掉多少氧氣：每公斤體重跑一公里的耗氧量（ml/kg/km），越低越省力。它和最大攝氧量（VO2 Max）不同：引擎大小一樣的兩個人，經濟性好的跑得更快、更久。'),
    h('p', { class: 'kv-line' }, h('b', {}, 'Garmin：'), '2025 年起 Forerunner 970 搭配 HRM 600 胸帶才有；要累積 4–5 次 30 分鐘以上、平坦的戶外輕鬆跑，用心率、步頻、步幅、觸地時間、垂直振幅，加上每步觸地時速度掉多少（Speed Loss）估算。Forerunner 955 沒有這個指標。'),
    h('p', { class: 'kv-line' }, h('b', {}, '替代看法：'), '每次心跳跑幾公尺（距離 ÷ 總心跳數）。同樣是輕鬆跑，數字變大代表同樣的心跳跑得更遠。熱、累、沒睡好都會讓心率偏高、數字變小，所以只能看長期趨勢，要和溫度一起看；它不是 ml/kg/km，不能和 Garmin 的數字比。'),
    rows.length ? h('div', { class: 'table-wrap' }, h('table', { class: 'zones-table' },
      h('thead', {}, h('tr', {}, h('th', {}, '輕鬆跑'), h('th', {}, '配速'), h('th', {}, '平均心率'), h('th', {}, '每次心跳'), h('th', {}, '氣溫'))),
      h('tbody', {}, rows.map(({ a, perBeat, temp }) => h('tr', {},
        h('td', {}, h('a', { href: `#/activity/${a.id}` }, dayLabel(a.date))),
        h('td', {}, `${pace(a.pace_s_per_km)} /km`), h('td', {}, `${a.avg_hr}`), h('td', {}, `${perBeat.toFixed(2)} m`),
        h('td', {}, temp != null ? `${Math.round(temp)}°C` : '—')))))) : null);
}

function teScale(aerobic, anaerobic) {
  const mark = (v, text, cls) => v != null
    ? h('span', { class: `te-mark ${cls}`, style: `left:${Math.min(98, Math.max(2, (v / 5) * 100)).toFixed(1)}%` }, h('span', {}, `${text} ${v.toFixed(1)}`))
    : null;
  return h('div', { class: 'te' },
    h('div', { class: 'te-bar' }, TE.slice(0, 5).map((t, i) => h('span', { style: `background:${Z[i]}` })), mark(aerobic, '有氧', 'up'), mark(anaerobic, '無氧', 'down')),
    h('div', { class: 'te-labels' }, TE.slice(0, 5).map(([n, zh, label]) => h('span', {}, h('b', {}, `${n}–${n}.9`), h('span', {}, zh), h('small', {}, label)))),
    h('p', { class: 'note' }, '5.0 是 Overreaching（過量）：沒有足夠恢復可能反而有害。'));
}

function effectSection(ctx, latest) {
  const s = latest?.d.summary;
  return h('section', { class: 'section', id: 'g-effect' },
    h('div', { class: 'section-head' }, h('h2', {}, '訓練效果與負荷：這次練到什麼、有多累')),
    h('div', { class: 'terms' },
      term('te', ['訓練效果', en('Training Effect（Aerobic／Anaerobic）')],
        h('p', {}, '0 到 5 分，估計這次跑步對體能的影響，有兩個分數：'),
        h('ul', { class: 'plain-list' },
          h('li', {}, h('b', {}, '有氧（Aerobic）：'), '看心率和整體消耗。穩定的中強度、或 3 分鐘以上的間歇，主要提升有氧。'),
          h('li', {}, h('b', {}, '無氧（Anaerobic）：'), '看心率加上速度或功率。10 秒到 2 分鐘的反覆高強度，主要提升無氧。')),
        teScale(s?.training_effect, s?.anaerobic_training_effect),
        h('p', { class: 'note' }, '剛開始用手錶的前幾次活動，分數可能偏高，因為手錶還在學你的體能；心率量不準（錶帶太鬆）也會影響。')),
      term('benefit', ['主要效益', en('Primary Benefit')],
        h('p', {}, '每次跑完 Garmin 給的一個標籤，說這次主要練到什麼。名稱和上面的課表類型一樣：'),
        h('ul', { class: 'plain-list' }, WORKOUTS.filter((w) => w.benefit).map((w) => h('li', {},
          h('code', {}, w.benefit), '：', h('a', { href: anchor(w.key) }, `${w.en}（${w.zh}）`)))),
        s?.training_effect_label ? h('p', { class: 'mine' }, `你最近那次：${s.training_effect_label}`,
          ...(() => { const w = WORKOUTS.find((x) => x.benefit === s.training_effect_label); return w ? ['（', h('a', { href: anchor(w.key) }, w.en), '）'] : []; })()) : null),
      term('load', ['訓練負荷', en('Training Load')],
        h('p', {}, '這次跑步給身體的總負擔，Garmin 用運動後的額外耗氧量（EPOC）估算。跑得越久、越辛苦，數字越大。'),
        h('p', { class: 'kv-line' }, h('b', {}, '怎麼看：'), '單次的數字用來比較「哪次比較累」；Garmin 會把最近幾天加起來，判斷你練得夠不夠、會不會太多。'),
        s?.training_load ? h('p', { class: 'mine' }, `你最近那次：${Math.round(s.training_load)}`) : null),
      term('execution', ['執行分數', en('Execution Score')],
        h('p', {}, '從手錶的課表開始跑，跑完才有：比較你實際跑的和課表要求的差多少，0–100%。'),
        h('p', { class: 'kv-line' }, h('b', {}, '兩種分數：'), 'Garmin 自己的（算法沒公開），和本站依 rules.json 算的（每圈配速或心率有沒有落在目標內、課表有沒有跑完）。兩個都顯示，不說誰對。')),
      term('dewpoint', ['露點', en('Dew Point')],
        h('p', {}, '空氣冷到這個溫度就會結露。露點越高，空氣裡的水氣越多，汗越難蒸發，跑起來越悶熱。'),
        h('p', { class: 'kv-line' }, h('b', {}, '怎麼看：'), '和溫度、濕度、風一起看；本站只顯示數字，不分級。'))));
}

function index() {
  const groups = [
    ['課表類型', WORKOUTS.map((w) => [w.key, w.en])],
    ['心率', [['zones', 'Z1–Z5'], ['lab', '實驗室閾值'], ['zone-basis', '區間怎麼算']]],
    ['跑步動態', [...DYNAMICS.map((m) => [m.key, m.zh]), ['economy', '跑步經濟性']]],
    ['訓練效果', [['te', '訓練效果'], ['benefit', '主要效益'], ['load', '訓練負荷'], ['execution', '執行分數'], ['dewpoint', '露點']]],
  ];
  return h('nav', { class: 'card glossary-index', 'aria-label': '名詞索引' }, groups.map(([title, items]) =>
    h('div', {}, h('b', {}, title), h('div', { class: 'chips' }, items.map(([key, label]) => h('a', { class: 'chip', href: anchor(key) }, label))))));
}

export function renderGlossary(ctx, key) {
  const latest = latestDynamics(ctx);
  if (key) requestAnimationFrame(() => document.getElementById(`g-${key}`)?.scrollIntoView({ block: 'start' }));
  return {
    title: '名詞',
    node: h('div', { class: 'glossary' },
      h('div', { class: 'page-head' }, h('div', { class: 'eyebrow' }, 'Glossary'), h('h1', {}, '名詞：Garmin 的數字在說什麼'),
        h('div', { class: 'sub' }, h('span', {}, '括號裡是手錶上的英文名稱；範圍與說明整理自 Garmin Forerunner 955 使用手冊'))),
      index(),
      workoutsSection(ctx),
      zonesSection(ctx),
      dynamicsSection(ctx, latest),
      effectSection(ctx, latest)),
  };
}
