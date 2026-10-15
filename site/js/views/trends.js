import { h, s } from '../dom.js';
import { clock, dayLabel, km } from '../format.js';
import { highlightsCard, layer, sourceNote, taggedSection } from './common.js';

// display groups computed by build.py (TYPE_GROUPS) → [label, color token]
const GROUPS = {
  road: ['路跑', '--cat-1'],
  track: ['田徑場', '--cat-2'],
  treadmill: ['跑步機', '--cat-3'],
  strength: ['重訓', '--cat-4'],
  cycling: ['單車', '--cat-6'],
  walk: ['走路／健行', '--cat-7'],
  other: ['其他（呼吸、冥想等）', '--cat-5'],
  unknown: ['類型未知', '--cat-5'],
};
const GROUP_ORDER = Object.keys(GROUPS);
const HEAT = [
  [0, null, '無訓練紀錄'],
  [1, '--heat-1', '1–30 分'],
  [30 * 60, '--heat-2', '30–60 分'],
  [60 * 60, '--heat-3', '60–90 分'],
  [90 * 60, '--heat-4', '90 分以上'],
];

/** Draw an SVG at the container's real pixel width so labels stay readable on phones. */
function responsive(draw) {
  const host = h('div');
  let last = 0;
  const fit = () => {
    const width = Math.round(host.clientWidth);
    if (width && width !== last) {
      last = width;
      host.replaceChildren(draw(width));
    }
  };
  new ResizeObserver(fit).observe(host);
  setTimeout(fit, 0);
  return host;
}

const hours = (sec) => `${(sec / 3600).toFixed(sec >= 36000 ? 0 : 1)} 小時`;
const md = (iso) => `${Number(iso.slice(5, 7))}/${Number(iso.slice(8))}`;

/** Long-term view: consistency heatmap, year-over-year balance, monthly and weekly volume, HRV. */
export function renderTrends(ctx) {
  const t = ctx.site.trends;
  const head = h('div', { class: 'page-head' }, h('div', { class: 'eyebrow' }, 'Trends'), h('h1', {}, '長期趨勢'),
    h('div', { class: 'sub' }, layer('raw'), layer('calc'), h('span', {}, '圖上每個數字都由 build.py 從 Garmin 快照計算')));
  if (!t) {
    return { title: '長期趨勢', node: h('div', {}, head, h('div', { class: 'card', style: 'margin-top:16px' },
      h('p', { style: 'margin:0' }, '還沒有活動清單快照。'), h('p', { class: 'note' }, ctx.server ? '到「同步」頁按「同步 Garmin」後就會出現。' : '擷取 get_activities_by_date 後重新執行 build.py。'))) };
  }
  const lists = [...new Set(ctx.site.sources.filter((src) => src.tool === 'get_activities_by_date').map((src) => src.ref))];
  return {
    title: '長期趨勢',
    node: h('div', {}, head, highlightsCard(t.highlights), heatmapBlock(t), balanceBlock(t), monthlyBlock(t), weeklyBlock(t), hrvBlock(ctx),
      h('p', { class: 'note' }, `活動清單來源：${lists.length} 份快照（完整清單在「來源與限制」頁）。`),
      h('p', { class: 'note' }, '版面參考 COROS MCP 的儀表板範例；這裡只畫已擷取的資料，並把「沒有擷取」與「沒有活動」分開。不計算 HRV 與表現的相關，也不推論因果。')),
  };
}

// ── 1. Consistency heatmap (GitHub-style) ──────────────────────────────

function heatBin(row) {
  if (!row.main_covered) return undefined; // not captured: unknown
  if (!row.training_count) return HEAT[0];
  let pick = HEAT[1]; // a session with a missing duration still counts as active
  for (const bin of HEAT.slice(1)) if (row.training_s >= bin[0]) pick = bin;
  return pick;
}

function heatmapBlock(t) {
  const first = new Date(`${t.first}T00:00:00`);
  const offset = (first.getDay() + 6) % 7; // Monday = 0
  const weeks = Math.ceil((offset + t.calendar.length) / 7);
  const CELL = weeks <= 10 ? 26 : weeks <= 26 ? 18 : 12;
  const GAP = weeks <= 26 ? 4 : 3;
  const left = 22;
  const top = 18;
  const width = left + weeks * (CELL + GAP) + 36;
  const height = top + 7 * (CELL + GAP);
  const svg = s('svg', { width, height, role: 'img', 'aria-label': `每日訓練時間熱圖，${t.first} 到 ${t.last}` });
  ['一', '', '三', '', '五', '', '日'].forEach((label, i) => {
    if (label) svg.append(s('text', { x: 0, y: top + i * (CELL + GAP) + CELL / 2 + 4 }, label));
  });
  let lastMonth = '';
  t.calendar.forEach((row, i) => {
    const pos = offset + i;
    const x = left + Math.floor(pos / 7) * (CELL + GAP);
    const y = top + (pos % 7) * (CELL + GAP);
    const month = row.date.slice(0, 7);
    if (month !== lastMonth && (pos % 7 === 0 || i === 0)) {
      const m = Number(month.slice(5));
      svg.append(s('text', { x, y: 12 }, m === 1 || i === 0 ? `${month.slice(0, 4)}/${m}` : `${m}`));
      lastMonth = month;
    }
    const bin = heatBin(row);
    const others = row.other_s ? `；另有走路／單車等 ${clock(row.other_s)}` : '';
    const title = bin === undefined
      ? `${dayLabel(row.date)}：沒有擷取活動清單（未知）`
      : `${row.date}：${row.training_count ? `訓練 ${row.training_count} 筆、${clock(row.training_s)}` : '無跑步或重訓紀錄'}${others}${row.missing_duration ? `（${row.missing_duration} 筆缺時間）` : ''}`;
    svg.append(s('rect', {
      x, y, width: CELL, height: CELL, rx: CELL > 14 ? 3 : 2,
      class: bin === undefined ? 'cell-none' : bin[1] ? null : 'cell-empty',
      style: bin && bin[1] ? `fill:var(${bin[1]})` : null,
    }, s('title', {}, title)));
  });
  const scroller = h('div', { class: 'heatmap', tabindex: '0', 'aria-label': '訓練熱圖，可左右捲動' }, svg);
  setTimeout(() => (scroller.scrollLeft = scroller.scrollWidth), 0); // newest weeks in view first
  const legend = h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;color:var(--ink-2);margin-top:8px' },
    HEAT.map(([, token, label]) => h('span', {}, h('span', { class: 'legend-swatch', style: token ? `background:var(${token})` : 'background:var(--surface-2)' }), label)),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'border:1px dashed var(--line)' }), '沒有擷取（未知，不是休息日）'));
  const pct = t.covered_main_days ? Math.round((t.active_days / t.covered_main_days) * 100) : 0;
  return taggedSection(
    '訓練連續紀錄',
    ['calc'],
    h('p', { class: 'trend-stats' },
      h('span', {}, h('b', {}, t.active_days), `／${t.covered_main_days} 天有跑步或重訓（${pct}%）`),
      h('span', {}, h('b', {}, t.longest_streak.days), `天最長連續${t.longest_streak.end ? `（到 ${t.longest_streak.end}）` : ''}`)),
    h('div', { class: 'card' }, scroller, legend),
    h('p', { class: 'note' }, `顏色是當天跑步＋重訓的總時間；走路、通勤單車等列在每格的提示中，不計入顏色。期間 ${t.first}（帳號第一筆活動）到 ${t.last}。「無訓練紀錄」只代表擷取的清單裡沒有，不等於確定休息；沒擷取的日子會中斷連續紀錄。`)
  );
}

// ── 2. Year-over-year balance (double-ring doughnut) ───────────────────

function arc(cx, cy, r0, r1, a0, a1) {
  const p = (r, a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  const large = a1 - a0 > Math.PI ? 1 : 0;
  const [x0, y0] = p(r1, a0);
  const [x1, y1] = p(r1, a1);
  const [x2, y2] = p(r0, a1);
  const [x3, y3] = p(r0, a0);
  return `M${x0} ${y0}A${r1} ${r1} 0 ${large} 1 ${x1} ${y1}L${x2} ${y2}A${r0} ${r0} 0 ${large} 0 ${x3} ${y3}Z`;
}

function ring(svg, span, groups, r0, r1, name) {
  let a = 0;
  for (const g of groups) {
    const sec = span.by_group[g] ?? 0;
    if (!sec || !span.total_s) continue;
    const share = sec / span.total_s;
    const [label, token] = GROUPS[g];
    svg.append(s('path', { d: arc(120, 120, r0, r1, a, a + Math.min(share * Math.PI * 2, Math.PI * 2 - 0.0001)), style: `fill:var(${token});stroke:var(--surface);stroke-width:1.5` },
      s('title', {}, `${name} ${label}：${hours(sec)}（${Math.round(share * 100)}%）`)));
    a += share * Math.PI * 2;
  }
}

function balanceBlock(t) {
  const { this: cur, previous: prev } = t.yoy;
  const prevOk = prev.covered_days === prev.days && prev.count > 0;
  const groups = GROUP_ORDER.filter((g) => cur.by_group[g] || prev.by_group[g]);
  const svg = s('svg', { viewBox: '0 0 240 240', role: 'img', 'aria-label': '今年與去年同期各運動類型時間佔比；數值見表格' });
  ring(svg, cur, groups, 82, 116, cur.start.slice(0, 4));
  if (prevOk) ring(svg, prev, groups, 44, 78, prev.start.slice(0, 4));
  svg.append(s('text', { x: 120, y: 114, 'text-anchor': 'middle', style: 'font-size:12px;fill:var(--muted)' }, prevOk ? '外環／內環' : '今年'));
  svg.append(s('text', { x: 120, y: 133, 'text-anchor': 'middle', style: 'font-size:14px;font-weight:600;fill:var(--ink)' },
    prevOk ? `${cur.start.slice(0, 4)}／${prev.start.slice(0, 4)}` : cur.start.slice(0, 4)));
  const spans = prevOk ? [cur, prev] : [cur];
  const head = (sp) => `${sp.start.slice(0, 4)}（${md(sp.start)}–${md(sp.end)}）${sp.covered_days < sp.days ? ` 擷取 ${sp.covered_days}/${sp.days} 天` : ''}`;
  const table = h('table', {},
    h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, '類型'), spans.map((sp) => h('th', { scope: 'col' }, head(sp))))),
    h('tbody', {},
      groups.map((g) => {
        const [label, token] = GROUPS[g];
        return h('tr', {}, h('td', {}, h('span', { class: 'legend-swatch', style: `background:var(${token})` }), label),
          spans.map((sp) => h('td', { class: 'num' }, sp.by_group[g] ? `${hours(sp.by_group[g])}（${Math.round((sp.by_group[g] / sp.total_s) * 100)}%）` : '—')));
      }),
      h('tr', {}, h('td', { style: 'font-weight:600' }, '合計'), spans.map((sp) => h('td', { class: 'num', style: 'font-weight:600' }, `${hours(sp.total_s)} · ${sp.count} 筆`)))));
  return taggedSection(
    '運動類型平衡：今年 vs 去年同期',
    ['calc'],
    h('div', { class: 'card donut-wrap' }, svg, h('div', { class: 'table-wrap' }, table)),
    h('p', { class: 'note' },
      prevOk
        ? `外環 ${head(cur)}、內環 ${head(prev)}，同一段日期，以活動時間計算佔比。`
        : `去年同期只擷取到 ${prev.covered_days}/${prev.days} 天，不畫內環，避免拿不完整的資料比較。`,
      '走路與單車多半是通勤或日常，時間計入但強度不同。')
  );
}

// ── Hover / tap / keyboard tooltip shared by the bar charts ───────────

/** A tooltip inside `host` (position: relative). Each hit target gets pointer, touch and focus handlers. */
function tooltip(host) {
  const tip = h('div', { class: 'tooltip', hidden: true, role: 'status' });
  host.append(tip);
  const show = (lines, x, y, width) => {
    tip.replaceChildren(...lines.map((line, i) => h('div', {}, i === 0 ? h('b', {}, line) : line)));
    tip.hidden = false;
    const w = tip.offsetWidth;
    tip.style.left = `${Math.min(Math.max(x - w / 2, 0), width - w)}px`;
    tip.style.top = `${Math.max(y - tip.offsetHeight - 10, 0)}px`;
  };
  const hide = () => (tip.hidden = true);
  return { show, hide };
}

function hitTarget(svg, rect, label, onShow, onHide) {
  const hit = s('rect', { ...rect, tabindex: 0, role: 'img', 'aria-label': label, class: 'hit', style: 'fill:transparent;cursor:pointer;outline:none' });
  hit.addEventListener('pointerenter', onShow);
  hit.addEventListener('pointerdown', onShow);
  hit.addEventListener('focus', onShow);
  hit.addEventListener('pointerleave', onHide);
  hit.addEventListener('blur', onHide);
  svg.append(hit);
}

const kmText = (m) => `${km(m)} km`;
const signed = (v, digits = 1) => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(digits)}`;

// ── 3. Monthly running distance, this year vs last year (grouped bars) ─

function monthlyBlock(t) {
  const byMonth = new Map(t.months.map((m) => [m.month, m]));
  const year = Number(t.yoy.this.start.slice(0, 4));
  const lastMonth = Number(t.yoy.this.end.slice(5, 7));
  const rows = Array.from({ length: lastMonth }, (_, i) => {
    const key = (y) => `${y}-${String(i + 1).padStart(2, '0')}`;
    return { m: i + 1, cur: byMonth.get(key(year)), prev: byMonth.get(key(year - 1)) };
  });
  if (!rows.some((r) => r.cur || r.prev)) return null;
  // same dates both years (Jan 1 → the latest captured day), computed by build.py
  const { this: ySpan, previous: pSpan } = t.yoy;
  const totals = { cur: ySpan.run_distance_m, prev: pSpan.run_distance_m, curN: ySpan.run_count, prevN: pSpan.run_count };
  const host = h('div', { class: 'chart' });
  const tip = tooltip(host);
  const plot = responsive((W) => {
    const H = 250;
    const M = { top: 12, right: 8, bottom: 28, left: 34 };
    const max = Math.max(...rows.flatMap((r) => [r.cur?.run_distance_m ?? 0, r.prev?.run_distance_m ?? 0]), 1);
    const stepV = max > 100000 ? 50000 : 10000;
    const topV = Math.ceil(max / stepV) * stepV;
    const gw = (W - M.left - M.right) / rows.length;
    const bw = Math.min(gw * 0.36, 26);
    const y = (v) => M.top + (1 - v / topV) * (H - M.top - M.bottom);
    const svg = s('svg', { width: W, height: H, role: 'group', 'aria-label': `每月跑步距離，${year} 與 ${year - 1} 對照；用 Tab 逐月查看數字` });
    for (let v = 0; v <= topV; v += stepV) {
      svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(v), y2: y(v), style: 'stroke:var(--grid)' }));
      svg.append(s('text', { x: M.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v / 1000));
    }
    rows.forEach((r, i) => {
      const gx = M.left + gw * i;
      const cx = gx + gw / 2;
      const band = s('rect', { x: gx + 1, y: M.top, width: gw - 2, height: H - M.top - M.bottom, rx: 4, style: 'fill:var(--surface-2);opacity:0' });
      svg.append(band);
      [[r.prev, cx - bw - 1, '--series-2'], [r.cur, cx + 1, '--series-1']].forEach(([m, x, token]) => {
        if (m) svg.append(s('rect', { x, y: y(m.run_distance_m), width: bw, height: H - M.bottom - y(m.run_distance_m), rx: 2, style: `fill:var(${token})` }));
      });
      svg.append(s('text', { x: cx, y: H - 9, 'text-anchor': 'middle' }, `${r.m}月`));
      const line = (yr, m) => (m ? `${yr}：${kmText(m.run_distance_m)} · ${m.run_count} 次${m.partial ? `（${m.covered_days}/${m.days_in_month} 天）` : ''}` : `${yr}：沒有資料`);
      const lines = [`${r.m} 月`, line(year, r.cur), line(year - 1, r.prev)];
      if (r.cur && r.prev) lines.push(`差 ${signed((r.cur.run_distance_m - r.prev.run_distance_m) / 1000)} km、${signed(r.cur.run_count - r.prev.run_count, 0)} 次`);
      const top = y(Math.max(r.cur?.run_distance_m ?? 0, r.prev?.run_distance_m ?? 0));
      hitTarget(svg, { x: gx, y: M.top, width: gw, height: H - M.top }, lines.join('；'),
        () => { band.style.opacity = 1; tip.show(lines, cx, top, W); },
        () => { band.style.opacity = 0; tip.hide(); });
    });
    return svg;
  });
  host.prepend(plot);
  const legend = h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink-2);margin-bottom:6px' },
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-1)' }), `${year}`),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-2)' }), `${year - 1}`),
    h('span', { class: 'muted' }, '滑過或點一下月份看數字'));
  const partial = rows.filter((r) => r.cur?.partial).map((r) => `${year}/${r.m}`);
  return taggedSection(
    '每月跑量：今年 vs 去年',
    ['calc'],
    h('p', { class: 'trend-stats' },
      h('span', {}, h('b', {}, km(totals.cur, 0)), `km · ${totals.curN} 次（${year}，${md(ySpan.start)}–${md(ySpan.end)}）`),
      h('span', {}, h('b', {}, km(totals.prev, 0)), `km · ${totals.prevN} 次（${year - 1} 同一段日期）`),
      h('span', {}, h('b', {}, `${signed((totals.cur - totals.prev) / 1000, 0)}`), 'km 差距')),
    h('div', { class: 'card' }, legend, host),
    h('p', { class: 'note' }, `上方累計兩年都算到 ${md(ySpan.end)}，日期相同才能比。長條是每月跑步距離（km，含田徑場與跑步機），去年的長條是整個月；`,
      partial.length ? `${partial.join('、')} 還沒結束，那一組長條不能直接比。` : '', '鍵盤可用 Tab 逐月查看。')
  );
}

// ── 4. Weekly volume (last 12 weeks): bars = distance, dots = runs ─────

function weeklyBlock(t) {
  const weeks = [...t.weeks].slice(0, 12).reverse();
  if (!weeks.length) return null;
  // the newest week may still be running: the average uses complete weeks only
  const weekEnd = (w) => { const d = new Date(`${w.week_start}T00:00:00`); d.setDate(d.getDate() + 6); return d; };
  const complete = weeks.filter((w) => weekEnd(w) <= new Date(`${t.last}T00:00:00`));
  const avgWeeks = complete.length ? complete : weeks;
  const avg = avgWeeks.reduce((n, w) => n + w.run_distance_m, 0) / avgWeeks.length;
  const avgLabel = `${avgWeeks.length} 個完整週平均`;
  const host = h('div', { class: 'chart' });
  const tip = tooltip(host);
  const plot = responsive((W) => {
    const maxRuns = Math.max(...weeks.map((w) => w.run_count), 1);
    const bw = (W - 30 - 8) / weeks.length;
    const perRow = Math.max(Math.floor((bw * 0.8) / 9), 1); // dots per row under each bar
    const dotRows = Math.ceil(maxRuns / perRow);
    const H = 210 + dotRows * 9 + 22;
    const M = { top: 14, right: 8, left: 30 };
    const axisY = 200;
    const max = Math.max(...weeks.map((w) => w.run_distance_m), 1);
    const topV = Math.ceil(max / 10000) * 10000;
    const y = (m) => M.top + (1 - m / topV) * (axisY - M.top);
    const svg = s('svg', { width: W, height: H, role: 'group', 'aria-label': '最近 12 週：長條是跑步距離，點是跑步次數；用 Tab 逐週查看數字' });
    for (let v = 0; v <= topV; v += 10000) {
      svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(v), y2: y(v), style: 'stroke:var(--grid)' }));
      svg.append(s('text', { x: M.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v / 1000));
    }
    svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(avg), y2: y(avg), style: 'stroke:var(--ink-2);stroke-dasharray:4 4' }));
    svg.append(s('text', { x: W - M.right, y: y(avg) - 5, 'text-anchor': 'end', style: 'font-size:11px;fill:var(--ink-2)' }, `${avgLabel} ${km(avg)} km`));
    weeks.forEach((w, i) => {
      const gx = M.left + i * bw;
      const cx = gx + bw / 2;
      const band = s('rect', { x: gx + 1, y: M.top, width: bw - 2, height: H - M.top - 4, rx: 4, style: 'fill:var(--surface-2);opacity:0' });
      svg.append(band);
      svg.append(s('rect', { x: cx - bw * 0.32, y: y(w.run_distance_m), width: bw * 0.64, height: Math.max(axisY - y(w.run_distance_m), 0), rx: 3, style: 'fill:var(--series-1)' }));
      // one dot per run, wrapped into rows: the count is read by shape, the exact number is in the tooltip
      for (let k = 0; k < w.run_count; k++) {
        const row = Math.floor(k / perRow);
        const inRow = Math.min(w.run_count - row * perRow, perRow);
        const col = k % perRow;
        svg.append(s('circle', { cx: cx + (col - (inRow - 1) / 2) * 9, cy: axisY + 10 + row * 9, r: 3.2, style: 'fill:var(--series-1)' }));
      }
      if (bw >= 44 || i % 2 === 1) svg.append(s('text', { x: cx, y: H - 6, 'text-anchor': 'middle' }, md(w.week_start)));
      const end = new Date(`${w.week_start}T00:00:00`);
      end.setDate(end.getDate() + 6);
      const lines = [`${md(w.week_start)}–${end.getMonth() + 1}/${end.getDate()}`,
        `跑步 ${kmText(w.run_distance_m)} · ${w.run_count} 次 · ${clock(w.run_time_s)}`,
        w.run_count ? `最長一次 ${kmText(w.longest_run_m)}` : '沒有跑步',
        `重訓 ${w.strength_count} 次${w.strength_count ? ` · ${clock(w.strength_time_s)}` : ''}`,
        `與${avgLabel} ${signed((w.run_distance_m - avg) / 1000)} km`];
      if (!complete.includes(w)) lines.push('這週還沒結束');
      if (w.missing_values) lines.push(`${w.missing_values} 筆缺距離或時間，未計入`);
      hitTarget(svg, { x: gx, y: M.top, width: bw, height: H - M.top }, lines.join('；'),
        () => { band.style.opacity = 1; tip.show(lines, cx, y(w.run_distance_m), W); },
        () => { band.style.opacity = 0; tip.hide(); });
    });
    svg.append(s('text', { x: 0, y: axisY + 13, style: 'font-size:11px' }, '次'));
    return svg;
  });
  host.prepend(plot);
  const legend = h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink-2);margin-bottom:6px' },
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-1)' }), '跑步距離（km）'),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-1);border-radius:50%' }), '每個點＝ 1 次跑步'),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'border-top:2px dashed var(--ink-2);height:0;border-radius:0' }), avgLabel),
    h('span', { class: 'muted' }, '滑過或點一下該週看數字'));
  return taggedSection(
    `每週跑量（最近 ${weeks.length} 週）`,
    ['calc'],
    h('div', { class: 'card' }, legend, host),
    h('p', { class: 'note' }, '長條高度是距離，下方的點是次數（距離與次數分開畫，才不會互相干擾）；週一起算，最新一週可能還沒結束。鍵盤可用 Tab 逐週查看。')
  );
}

// ── 5. HRV ────────────────────────────────────────────────────────────

function hrvBlock(ctx) {
  const hrv = ctx.site.hrv;
  if (!hrv || !hrv.days.length) {
    return taggedSection('夜間 HRV', ['raw'], h('div', { class: 'card' }, h('p', { style: 'margin:0' }, '沒有 HRV 快照。'),
      h('p', { class: 'note' }, '用 Garmin MCP 的 get_hrv_trend 擷取（每次最多 30 天）後重新執行 build.py。')));
  }
  const days = hrv.days;
  const chart = responsive((W) => {
    const H = 300;
    const M = { top: 14, right: 10, bottom: 26, left: 34 };
    const split = 200; // HRV panel above, training minutes below
    const vals = days.flatMap((d) => [d.avg_ms, d.weekly_ms]).filter((v) => v != null);
    const lo = Math.floor((Math.min(...vals) - 4) / 10) * 10;
    const hi = Math.ceil((Math.max(...vals) + 4) / 10) * 10;
    const maxT = Math.max(...days.map((d) => d.training_s ?? 0), 3600);
    const step = (W - M.left - M.right) / days.length;
    const x = (i) => M.left + step * (i + 0.5);
    const y = (v) => M.top + (1 - (v - lo) / (hi - lo)) * (split - M.top - 10);
    const yT = (sec) => H - M.bottom - (sec / maxT) * (H - M.bottom - split - 14);
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': `夜間 HRV ${hrv.first} 到 ${hrv.last}，平均 ${hrv.mean_ms} ms；下方是同日訓練時間` });
    for (let v = lo; v <= hi; v += 10) {
      svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(v), y2: y(v), style: 'stroke:var(--grid)' }));
      svg.append(s('text', { x: M.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v));
    }
    days.forEach((d, i) => {
      if (d.status === 'UNBALANCED') svg.append(s('rect', { x: x(i) - step / 2, y: M.top, width: step, height: split - M.top - 10, style: 'fill:var(--warn-wash)' }));
    });
    const line = (key, style) => {
      const pts = days.map((d, i) => (d[key] == null ? null : `${x(i)},${y(d[key])}`)).filter(Boolean).join(' ');
      svg.append(s('polyline', { points: pts, style: `fill:none;${style}` }));
    };
    line('weekly_ms', 'stroke:var(--series-2);stroke-width:2;stroke-dasharray:5 3');
    line('avg_ms', 'stroke:var(--series-1);stroke-width:1.5');
    days.forEach((d, i) => {
      if (d.avg_ms == null) return;
      svg.append(s('circle', { cx: x(i), cy: y(d.avg_ms), r: step > 6 ? 2.6 : 1.8, style: 'fill:var(--series-1)' },
        s('title', {}, `${d.date}：夜間平均 ${d.avg_ms} ms、7 日平均 ${d.weekly_ms ?? '—'} ms、狀態 ${d.status ?? '—'}；當天訓練 ${d.training_s == null ? '未擷取' : clock(d.training_s)}`)));
    });
    svg.append(s('text', { x: M.left, y: split + 8, style: 'font-size:11px' }, '當天跑步＋重訓時間'));
    days.forEach((d, i) => {
      if (!d.training_s) return;
      svg.append(s('rect', { x: x(i) - step * 0.35, y: yT(d.training_s), width: step * 0.7, height: H - M.bottom - yT(d.training_s), style: 'fill:var(--heat-3)' }));
    });
    let lastMonth = '';
    days.forEach((d, i) => {
      const m = d.date.slice(5, 7);
      if (m !== lastMonth) {
        svg.append(s('text', { x: x(i), y: H - 8 }, `${Number(m)} 月`));
        lastMonth = m;
      }
    });
    return svg;
  });
  const legend = h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink-2);margin-bottom:6px' },
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-1)' }), '夜間平均 HRV（ms）'),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-2)' }), '7 日平均（Garmin）'),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--warn-wash);border:1px solid var(--warn)' }), 'Garmin 狀態 Unbalanced'),
    h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--heat-3)' }), '當天訓練時間'));
  return h('div', {},
    taggedSection(
      '夜間 HRV 與當天訓練',
      ['raw', 'calc'],
      h('p', { class: 'trend-stats' },
        h('span', {}, h('b', {}, hrv.mean_ms), `ms 平均（${hrv.first}–${hrv.last}，${days.length} 晚）`),
        h('span', {}, h('b', {}, hrv.min.avg_ms), `最低（${md(hrv.min.date)}）`),
        h('span', {}, h('b', {}, hrv.max.avg_ms), `最高（${md(hrv.max.date)}）`),
        h('span', {}, h('b', {}, hrv.unbalanced_days), '晚 Unbalanced')),
      h('div', { class: 'card chart' }, legend, chart),
      h('p', { class: 'note' }, 'HRV 是 Garmin 手錶在夜間睡眠時量的（Last Night Avg），7 日平均與狀態（Balanced／Unbalanced）是 Garmin 自己算的。下方訓練時間只是並排呈現：這裡不計算相關，也不推論 HRV 高低和訓練的因果。'),
      sourceNote(ctx, hrv.srcs, 'HRV 來源')
    ),
    weekdayBlock(hrv)
  );
}

function weekdayBlock(hrv) {
  const rows = hrv.weekdays.filter((w) => w.mean_ms != null);
  if (!rows.length) return null;
  const lo = Math.floor((Math.min(...rows.map((r) => r.min_ms)) - 4) / 10) * 10;
  const chart = responsive((W) => {
    const H = 200;
    const M = { top: 26, right: 8, bottom: 26, left: 34 };
    const hi = Math.ceil((Math.max(...rows.map((r) => r.max_ms)) + 2) / 10) * 10;
    const bw = (W - M.left - M.right) / 7;
    const y = (v) => M.top + (1 - (v - lo) / (hi - lo)) * (H - M.top - M.bottom);
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': '各星期幾的夜間 HRV 平均與範圍' });
    for (let v = lo; v <= hi; v += 10) {
      svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(v), y2: y(v), style: 'stroke:var(--grid)' }));
      svg.append(s('text', { x: M.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v));
    }
    hrv.weekdays.forEach((w, i) => {
      const cx = M.left + bw * i + bw / 2;
      if (w.mean_ms != null) {
        const weekend = i >= 5;
        // thin line = min–max of the nights behind the mean
        svg.append(s('line', { x1: cx, x2: cx, y1: y(w.min_ms), y2: y(w.max_ms), style: 'stroke:var(--ink-2);stroke-width:1' }));
        svg.append(s('rect', { x: cx - bw * 0.28, y: y(w.mean_ms) - 3, width: bw * 0.56, height: 6, rx: 2, style: `fill:var(${weekend ? '--cat-1' : '--cat-3'})` },
          s('title', {}, `週${w.weekday}：平均 ${w.mean_ms} ms（${w.n} 晚，範圍 ${w.min_ms}–${w.max_ms}）`)));
        svg.append(s('text', { x: cx, y: y(w.max_ms) - 6, 'text-anchor': 'middle', style: 'fill:var(--ink-2);font-size:11px' }, w.mean_ms));
      }
      svg.append(s('text', { x: cx, y: H - 8, 'text-anchor': 'middle' }, `週${w.weekday}`));
    });
    return svg;
  });
  const ns = rows.map((r) => r.n);
  return taggedSection(
    '星期幾的 HRV',
    ['calc'],
    h('div', { class: 'card chart' }, chart),
    h('p', { class: 'note' }, `色塊是平均、細線是最低到最高；週六、週日用深色。每個星期幾只有 ${Math.min(...ns)}–${Math.max(...ns)} 晚，範圍互相重疊時，平均的差距不代表真的不同。縱軸從 ${lo} ms 開始，不是 0。`)
  );
}
