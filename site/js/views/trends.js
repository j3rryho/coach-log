import { h, s } from '../dom.js';
import { clock, dayLabel, km } from '../format.js';
import { layer, taggedSection } from './common.js';

// Garmin activity type → [label, color token]; anything else is "類型未知"
const TYPES = {
  running: ['路跑', '--cat-1'],
  track_running: ['田徑場', '--cat-2'],
  treadmill_running: ['跑步機', '--cat-3'],
  trail_running: ['越野跑', '--cat-2'],
  strength_training: ['重訓', '--cat-4'],
};
const typeInfo = (type) => TYPES[type] ?? [`類型未知（${type}）`, '--cat-5'];
const HEAT = [
  [0, 'cell-empty', '無活動紀錄'],
  [1, '--heat-1', '1–30 分'],
  [30 * 60, '--heat-2', '30–60 分'],
  [60 * 60, '--heat-3', '60–90 分'],
  [90 * 60, '--heat-4', '90 分以上'],
];

/** Long-term view: consistency heatmap, month-vs-month balance, weekly volume. */
export function renderTrends(ctx) {
  const t = ctx.site.trends;
  const head = h('div', { class: 'page-head' }, h('div', { class: 'eyebrow' }, 'Trends'), h('h1', {}, '長期趨勢'),
    h('div', { class: 'sub' }, layer('calc'), h('span', {}, '圖上每個數字都由 build.py 從活動清單計算')));
  if (!t) {
    return { title: '長期趨勢', node: h('div', {}, head, h('div', { class: 'card', style: 'margin-top:16px' },
      h('p', { style: 'margin:0' }, '還沒有活動清單快照。'), h('p', { class: 'note' }, '擷取 get_activities_by_date 後重新執行 build.py。'))) };
  }
  return {
    title: '長期趨勢',
    node: h('div', {}, head, heatmapBlock(t), balanceBlock(t), weeklyBlock(ctx),
      h('p', { class: 'note' }, '靈感來自 COROS MCP 的儀表板範例；這裡只畫已擷取的資料。HRV、壓力、睡眠目前沒有快照，所以沒有相關圖表，也不推論恢復與表現的關係。')),
  };
}

// ── 1. Consistency heatmap (GitHub-style) ──────────────────────────────

function heatColor(row) {
  if (!row.main_covered && !row.count) return null; // not captured: unknown
  if (!row.count) return HEAT[0];
  let pick = HEAT[1]; // an activity with a missing duration still counts as active
  for (const bin of HEAT.slice(1)) if (row.total_s >= bin[0]) pick = bin;
  return pick;
}

function heatmapBlock(t) {
  const first = new Date(`${t.first}T00:00:00`);
  const offset = (first.getDay() + 6) % 7; // Monday = 0
  const weeks = Math.ceil((offset + t.calendar.length) / 7);
  // a few weeks of data get bigger cells; a year stays GitHub-sized and scrolls on phones
  const CELL = weeks <= 10 ? 26 : weeks <= 26 ? 18 : 13;
  const GAP = 4;
  const left = 22;
  const top = 18;
  const width = left + weeks * (CELL + GAP) + 28; // room for the last month label
  const height = top + 7 * (CELL + GAP);
  const svg = s('svg', { width, height, role: 'img', 'aria-label': `每日訓練時間熱圖，${t.first} 到 ${t.last}；數值見下方說明與每週摘要` });
  ['一', '', '三', '', '五', '', '日'].forEach((label, i) => {
    if (label) svg.append(s('text', { x: 0, y: top + i * (CELL + GAP) + CELL / 2 + 4 }, label));
  });
  let lastMonth = '';
  t.calendar.forEach((row, i) => {
    const pos = offset + i;
    const col = Math.floor(pos / 7);
    const x = left + col * (CELL + GAP);
    const y = top + (pos % 7) * (CELL + GAP);
    const month = row.date.slice(5, 7);
    if (month !== lastMonth && (pos % 7 === 0 || i === 0)) {
      svg.append(s('text', { x, y: 12 }, `${Number(month)} 月`));
      lastMonth = month;
    }
    const bin = heatColor(row);
    const title = !bin
      ? `${dayLabel(row.date)}：沒有擷取活動清單（未知）`
      : `${dayLabel(row.date)}：${row.count ? `${row.count} 筆、${clock(row.total_s)}` : '無活動紀錄'}${row.missing_duration ? `（${row.missing_duration} 筆缺時間）` : ''}`;
    const rect = s('rect', {
      x, y, width: CELL, height: CELL, rx: 3,
      class: !bin ? 'cell-none' : bin[1].startsWith('--') ? null : bin[1],
      style: bin && bin[1].startsWith('--') ? `fill:var(${bin[1]})` : null,
    }, s('title', {}, title));
    svg.append(rect);
  });
  const legend = h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;color:var(--ink-2);margin-top:8px' },
    HEAT.map(([, token, label]) => h('span', {}, h('span', { class: 'legend-swatch', style: token.startsWith('--') ? `background:var(${token})` : 'background:var(--surface-2)' }), label)),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'border:1px dashed var(--line)' }), '沒有擷取（未知，不是休息日）'));
  const pct = t.covered_main_days ? Math.round((t.active_days / t.covered_main_days) * 100) : 0;
  return taggedSection(
    '訓練連續紀錄',
    ['calc'],
    h('p', { class: 'trend-stats' },
      h('span', {}, h('b', {}, t.active_days), `／${t.covered_main_days} 天有活動（${pct}%）`),
      h('span', {}, h('b', {}, t.longest_streak.days), `天最長連續${t.longest_streak.end ? `（到 ${dayLabel(t.longest_streak.end)}）` : ''}`)),
    h('div', { class: 'card' }, h('div', { class: 'heatmap' }, svg), legend),
    h('p', { class: 'note' }, `顏色是當天所有已擷取活動的總時間（跑步、重訓，以及清單中類型未知的活動）。期間 ${t.first} 到 ${t.last}；「無活動紀錄」只代表擷取的清單裡沒有，不等於確定休息（例如沒戴錶的活動）。沒擷取的日子會中斷連續紀錄。`)
  );
}

// ── 2. Month-vs-month balance (double-ring doughnut) ───────────────────

function arc(cx, cy, r0, r1, a0, a1) {
  const p = (r, a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  const large = a1 - a0 > Math.PI ? 1 : 0;
  const [x0, y0] = p(r1, a0);
  const [x1, y1] = p(r1, a1);
  const [x2, y2] = p(r0, a1);
  const [x3, y3] = p(r0, a0);
  return `M${x0} ${y0}A${r1} ${r1} 0 ${large} 1 ${x1} ${y1}L${x2} ${y2}A${r0} ${r0} 0 ${large} 0 ${x3} ${y3}Z`;
}

function ring(svg, month, types, r0, r1) {
  let a = 0;
  for (const type of types) {
    const sec = month.by_type[type] ?? 0;
    if (!sec || !month.total_s) continue;
    const span = (sec / month.total_s) * Math.PI * 2;
    const [label, token] = typeInfo(type);
    // a full ring cannot be drawn as one arc; nudge the end
    svg.append(s('path', { d: arc(120, 120, r0, r1, a, a + Math.min(span, Math.PI * 2 - 0.0001)), style: `fill:var(${token});stroke:var(--surface);stroke-width:1.5` },
      s('title', {}, `${month.month} ${label}：${clock(sec)}（${Math.round((sec / month.total_s) * 100)}%）`)));
    a += span;
  }
}

function balanceBlock(t) {
  const months = t.months.slice(-2);
  if (!months.length) return null;
  const [inner, outer] = months.length === 2 ? months : [null, months[0]];
  const types = t.types.filter((type) => months.some((m) => m.by_type[type]));
  const svg = s('svg', { viewBox: '0 0 240 240', role: 'img', 'aria-label': '各月份運動類型時間佔比；數值見右側表格' });
  ring(svg, outer, types, 82, 116);
  if (inner) ring(svg, inner, types, 44, 78);
  svg.append(s('text', { x: 120, y: 116, 'text-anchor': 'middle', style: 'font-size:13px;fill:var(--muted)' }, '外環'));
  svg.append(s('text', { x: 120, y: 134, 'text-anchor': 'middle', style: 'font-size:15px;font-weight:600;fill:var(--ink)' }, `${Number(outer.month.slice(5))} 月`));
  const monthLabel = (m) => `${Number(m.month.slice(5))} 月${m.partial ? `（${m.covered_days}/${m.days_in_month} 天）` : ''}`;
  const table = h('table', {},
    h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, '類型'), months.map((m) => h('th', { scope: 'col' }, monthLabel(m))))),
    h('tbody', {},
      types.map((type) => {
        const [label, token] = typeInfo(type);
        return h('tr', {}, h('td', {}, h('span', { class: 'legend-swatch', style: `background:var(${token})` }), label),
          months.map((m) => h('td', { class: 'num' }, m.by_type[type] ? `${clock(m.by_type[type])}（${Math.round((m.by_type[type] / m.total_s) * 100)}%）` : '—')));
      }),
      h('tr', {}, h('td', { style: 'font-weight:600' }, '合計'), months.map((m) => h('td', { class: 'num', style: 'font-weight:600' }, `${clock(m.total_s)} · ${m.count} 筆`)))));
  return taggedSection(
    '運動類型平衡',
    ['calc'],
    h('div', { class: 'card donut-wrap' }, svg, h('div', { class: 'table-wrap' }, table)),
    h('p', { class: 'note' },
      inner ? `外環 ${monthLabel(outer)}、內環 ${monthLabel(inner)}，以訓練時間計算佔比。` : `只有 ${monthLabel(outer)} 的資料。`,
      months.some((m) => m.partial) ? '括號內是有擷取的天數，月份不完整時佔比不能直接比較總量。' : '',
      '只含已擷取的活動清單（目前是跑步類與重訓）；沒有擷取的類型（例如單車、走路）不在圖上。')
  );
}

// ── 3. Weekly volume (bars + count labels) ─────────────────────────────

function weeklyBlock(ctx) {
  const weeks = [...(ctx.site.weeks ?? [])].reverse();
  if (!weeks.length) return null;
  const host = h('div', { class: 'chart' });
  let lastWidth = 0;
  const draw = (W) => {
    const narrow = W / weeks.length < 90; // labels go on two lines
    const H = 230;
    const M = { top: narrow ? 36 : 24, right: 8, bottom: 30, left: 30 };
    const max = Math.max(...weeks.map((w) => w.run_distance_m), 1);
    const top = Math.ceil(max / 10000) * 10000;
    const bw = (W - M.left - M.right) / weeks.length;
    const y = (m) => M.top + (1 - m / top) * (H - M.top - M.bottom);
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': '每週跑步距離長條圖；數值見首頁的每週摘要表' });
    for (let v = 0; v <= top; v += 10000) {
      svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(v), y2: y(v), style: 'stroke:var(--grid)' }));
      svg.append(s('text', { x: M.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v / 1000));
    }
    weeks.forEach((w, i) => {
      const x = M.left + i * bw + bw * 0.18;
      const cx = x + bw * 0.32;
      const bh = H - M.bottom - y(w.run_distance_m);
      svg.append(s('rect', { x, y: y(w.run_distance_m), width: bw * 0.64, height: Math.max(bh, 0), rx: 3, style: 'fill:var(--series-1)' },
        s('title', {}, `${w.week_start} 起的一週：${km(w.run_distance_m)} km、${w.run_count} 次跑步、重訓 ${w.strength_count} 次`)));
      const mark = w.missing_values ? '*' : '';
      if (narrow) {
        svg.append(s('text', { x: cx, y: y(w.run_distance_m) - 20, 'text-anchor': 'middle', style: 'fill:var(--ink-2)' }, `${km(w.run_distance_m)}${mark}`));
        svg.append(s('text', { x: cx, y: y(w.run_distance_m) - 6, 'text-anchor': 'middle' }, `${w.run_count} 次`));
      } else {
        svg.append(s('text', { x: cx, y: y(w.run_distance_m) - 6, 'text-anchor': 'middle', style: 'fill:var(--ink-2)' }, `${km(w.run_distance_m)} km · ${w.run_count} 次${mark}`));
      }
      svg.append(s('text', { x: cx, y: H - 10, 'text-anchor': 'middle' }, `${Number(w.week_start.slice(5, 7))}/${Number(w.week_start.slice(8))}`));
    });
    host.replaceChildren(svg);
  };
  const fit = () => {
    const width = Math.round(host.clientWidth);
    if (width && width !== lastWidth) {
      lastWidth = width;
      draw(width);
    }
  };
  new ResizeObserver(fit).observe(host);
  setTimeout(fit, 0);
  return taggedSection(
    '每週跑量',
    ['calc'],
    h('div', { class: 'card' }, host),
    h('p', { class: 'note' }, '長條是跑步距離（km，週一起算），標籤是距離（km）與次數；橫軸是該週的週一。最新一週可能還沒結束。',
      weeks.some((w) => w.missing_values) ? ' * 該週有活動缺距離或時間，缺值不計入加總。' : '',
      ' 表格版在首頁的「每週摘要」。')
  );
}
