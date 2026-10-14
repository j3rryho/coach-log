import { h, s } from '../dom.js';
import { dayLabel, stamp } from '../format.js';
import { highlightsCard, layer, sourceNote, taggedSection } from './common.js';

const UNITS = {
  weight_kg: 'kg',
  percent_body_fat: '%',
  skeletal_muscle_mass_kg: 'kg',
  body_fat_mass_kg: 'kg',
  total_body_water_kg: 'kg',
  bmi: '',
};
const TRENDS = ['weight_kg', 'percent_body_fat', 'skeletal_muscle_mass_kg', 'body_fat_mass_kg'];
const RANGE_ORDER = ['weight_kg', 'skeletal_muscle_mass_kg', 'body_fat_mass_kg', 'percent_body_fat', 'bmi'];
const VERDICT = { below: ['低於標準範圍', 'warn', '低於標準'], within: ['標準範圍內', 'ok', '標準內'], above: ['高於標準範圍', 'warn', '高於標準'] };
const fmt = (v, d = 1) => (v === null || v === undefined ? '—' : Number(v).toFixed(d));
const md = (iso) => `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}`;

/** Draw at the container's real width (labels stay readable on phones). */
function responsive(draw, className = '') {
  const host = h('div', { class: className });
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

export function renderBody(ctx) {
  const body = ctx.site.body;
  const headNode = h('div', { class: 'page-head' }, h('div', { class: 'eyebrow' }, 'InBody'), h('h1', {}, '身體組成'),
    h('div', { class: 'sub' }, layer('inbody'), layer('calc')));
  if (!body || !body.latest) {
    return {
      title: '身體組成',
      node: h('div', {}, headNode, h('div', { class: 'card', style: 'margin-top:16px' }, h('p', { style: 'margin:0' }, '還沒有 InBody 快照。'),
        h('p', { class: 'note' }, '用 InBody MCP 的 list_scans 擷取後重新執行 build.py。'))),
    };
  }
  const spread = body.max_same_day_spread;
  return {
    title: '身體組成',
    node: h(
      'div',
      {},
      headNode,
      highlightsCard(body.highlights),
      h('div', { class: 'card', style: 'margin-top:16px' },
        h('p', { style: 'margin:0' }, '身體組成是長期趨勢的補充，不拿來解釋某一次訓練或比賽的表現。'),
        h('p', { class: 'note' }, `同一天連續量測，體脂率最多相差 ${spread.percent_body_fat} 個百分點、骨骼肌量 ${spread.skeletal_muscle_mass_kg} kg（程式計算）；小於這個幅度的變化先當作量測誤差。`),
        body.unavailable_fields.length > 0 &&
          h('p', { class: 'note' }, `機型 ${body.latest.equipment} 的完整量測裡，${body.unavailable_fields.join('、')} 等欄位都是 0（家用機不量），網站只用摘要欄位。`)),
      rangeBlock(ctx, body),
      compositionBlock(body),
      trendBlock(body),
      changeBlock(body),
      timingBlock(body),
      tableBlock(body),
      sourceNote(ctx, [body.src, body.detail_src].filter(Boolean)),
      body.total_scans_in_account &&
        h('p', { class: 'note' }, `帳號共有 ${body.total_scans_in_account} 筆量測；這裡只擷取最近 ${body.scans.length} 筆（資料最小化）。`)
    ),
  };
}

// ── 1. Latest scan against InBody's own standard ranges (result-sheet style) ──

function rangeBlock(ctx, body) {
  const detail = body.detail;
  const latest = body.latest;
  if (!detail || !body.detail_matches_latest) {
    return taggedSection(`最近一次 · ${dayLabel(latest.date)}`, ['inbody'],
      h('div', { class: 'stats', style: 'grid-template-columns:repeat(auto-fit,minmax(130px,1fr))' },
        Object.entries(body.fields).map(([key, label]) => h('div', { class: 'stat' }, h('div', { class: 'label' }, label), h('div', { class: 'value num' }, latest[key] ?? '—', h('small', {}, UNITS[key]))))),
      h('p', { class: 'note' }, detail ? '完整量測（get_scan）不是最近這一次，標準範圍不套用到這裡。' : '沒有擷取完整量測（get_scan），所以沒有 InBody 的標準範圍。'));
  }
  const rows = RANGE_ORDER.filter((k) => detail.metrics[k]?.value != null);
  const chart = responsive((W) => {
    const labelW = W < 520 ? 74 : 110;
    const valueW = W < 520 ? 0 : 130;
    const rowH = W < 520 ? 58 : 46;
    const H = rows.length * rowH + 22;
    const x0 = labelW + 8;
    const x1 = W - valueW - 12;
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': '最近一次量測與 InBody 標準範圍；數值見右側與下方表格' });
    rows.forEach((key, i) => {
      const m = detail.metrics[key];
      const y = 10 + i * rowH;
      const barY = y + (W < 520 ? 22 : 10);
      const r = m.range;
      // scale: the standard range sits in the middle 40% of the track, like the InBody result sheet
      const span = r ? r.high - r.low : Math.abs(m.value) * 0.4 || 1;
      const lo = r ? r.low - span * 0.75 : m.value - span;
      const hi = r ? r.high + span * 0.75 : m.value + span;
      const minV = Math.min(lo, m.value - span * 0.1);
      const maxV = Math.max(hi, m.value + span * 0.1);
      const x = (v) => x0 + ((v - minV) / (maxV - minV)) * (x1 - x0);
      svg.append(s('text', { x: 0, y: barY + 12, style: 'font-size:13px;fill:var(--ink)' }, body.fields[key]));
      svg.append(s('rect', { x: x0, y: barY, width: x1 - x0, height: 16, rx: 8, style: 'fill:var(--surface-2)' }));
      if (r) {
        svg.append(s('rect', { x: x(r.low), y: barY, width: x(r.high) - x(r.low), height: 16, style: 'fill:var(--ok-wash);stroke:var(--ok);stroke-width:1' }));
        svg.append(s('text', { x: x(r.low), y: barY + 30, 'text-anchor': 'middle', style: 'font-size:11px' }, fmt(r.low)));
        svg.append(s('text', { x: x(r.high), y: barY + 30, 'text-anchor': 'middle', style: 'font-size:11px' }, fmt(r.high)));
      }
      const tone = m.verdict === 'within' ? '--ok' : m.verdict ? '--warn' : '--ink-2';
      svg.append(s('line', { x1: x(m.value), x2: x(m.value), y1: barY - 4, y2: barY + 20, style: `stroke:var(${tone});stroke-width:3;stroke-linecap:round` },
        s('title', {}, `${body.fields[key]} ${fmt(m.value)} ${UNITS[key]}${r ? `；InBody 標準 ${fmt(r.low)}–${fmt(r.high)}` : ''}`)));
      const label = `${fmt(m.value)}${UNITS[key] ? ` ${UNITS[key]}` : ''}`;
      if (valueW) {
        svg.append(s('text', { x: W - valueW, y: barY + 12, style: 'font-size:14px;font-weight:600;fill:var(--ink)' }, label));
        if (m.verdict) svg.append(s('text', { x: W - valueW + 68, y: barY + 12, style: `font-size:12px;fill:var(${tone})` }, VERDICT[m.verdict][2]));
      } else {
        svg.append(s('text', { x: x1, y: y + 12, 'text-anchor': 'end', style: `font-size:13px;font-weight:600;fill:var(${tone})` },
          `${label}${m.verdict ? ` · ${VERDICT[m.verdict][2]}` : ''}`));
      }
    });
    return svg;
  });
  const flagged = rows.filter((k) => detail.metrics[k].verdict && detail.metrics[k].verdict !== 'within');
  return taggedSection(
    `最近一次 · ${dayLabel(latest.date)}`,
    ['inbody'],
    h('div', { class: 'card' },
      h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink-2);margin-bottom:8px' },
        h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--ok-wash);border:1px solid var(--ok)' }), 'InBody 標準範圍'),
        h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--ok);width:4px' }), '這次的數值，和標準範圍比較')),
      chart),
    h('p', { class: 'note' },
      `標準範圍是 InBody 依身高與性別給的（完整量測 ${stamp(detail.datetime)} 的原始欄位），不是醫療診斷。`,
      flagged.length ? `${flagged.map((k) => `${body.fields[k]} ${VERDICT[detail.metrics[k].verdict][0]}`).join('、')}。` : '五項都在標準範圍內。',
      detail.metrics.bmi?.verdict === 'above' ? 'BMI 只看身高與體重，不分肌肉和脂肪；同一次量測的體脂率在標準範圍內。' : ''),
    sourceNote(ctx, detail.src, '範圍來源')
  );
}

// ── 2. What the weight is made of ─────────────────────────────────────

function compositionBlock(body) {
  const c = body.detail?.composition;
  if (!c || c.weight_kg == null || c.body_fat_mass_kg == null || c.fat_free_mass_kg == null || !body.detail_matches_latest) return null;
  const parts = [
    ['體脂肪', c.body_fat_mass_kg, '--cat-4'],
    ['去脂體重（肌肉、水分、骨骼等）', c.fat_free_mass_kg, '--cat-1'],
  ];
  const total = c.body_fat_mass_kg + c.fat_free_mass_kg;
  const chart = responsive((W) => {
    const H = 100;
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': `體重 ${c.weight_kg} kg：體脂肪 ${c.body_fat_mass_kg} kg、去脂體重 ${c.fat_free_mass_kg} kg` });
    let x = 0;
    parts.forEach(([label, kg, token]) => {
      const w = (kg / total) * W;
      svg.append(s('rect', { x, y: 0, width: Math.max(w - 2, 1), height: 40, rx: 6, style: `fill:var(${token})` }, s('title', {}, `${label} ${fmt(kg)} kg`)));
      const pct = Math.round((kg / total) * 100);
      const text = w > 150 ? `${label.split('（')[0]} ${fmt(kg)} kg · ${pct}%` : `${pct}%`;
      svg.append(s('text', { x: x + 8, y: 25, style: 'font-size:13px;font-weight:600;fill:#fff' }, text));
      x += w;
    });
    // fat-free mass contains muscle and water; they overlap, so they are drawn as brackets, not added
    const ffx = (c.body_fat_mass_kg / total) * W;
    const bracket = (kg, label, row) => {
      const w = (kg / total) * W;
      const y = 58 + row * 22;
      svg.append(s('line', { x1: ffx, x2: ffx + w, y1: y, y2: y, style: 'stroke:var(--ink-2);stroke-width:2' }));
      svg.append(s('line', { x1: ffx + w, x2: ffx + w, y1: y - 4, y2: y + 4, style: 'stroke:var(--ink-2);stroke-width:2' }));
      const text = `${label} ${fmt(kg)} kg`;
      const fits = ffx + w + 6 + text.length * 12 < W; // rough CJK width; otherwise label goes inside, right-aligned
      svg.append(s('text', fits ? { x: ffx + w + 6, y: y + 4, style: 'font-size:12px;fill:var(--ink-2)' }
        : { x: ffx + w - 4, y: y - 4, 'text-anchor': 'end', style: 'font-size:12px;fill:var(--ink-2)' }, text));
    };
    if (c.skeletal_muscle_mass_kg) bracket(c.skeletal_muscle_mass_kg, '其中骨骼肌', 0);
    if (c.total_body_water_kg) bracket(c.total_body_water_kg, '其中總體水分', 1);
    return svg;
  });
  return taggedSection(
    `體重 ${fmt(c.weight_kg)} kg 由什麼組成`,
    ['inbody', 'calc'],
    h('div', { class: 'card' }, chart,
      h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink-2);margin-top:6px' },
        parts.map(([label, kg, token]) => h('span', {}, h('span', { class: 'legend-swatch', style: `background:var(${token})` }), `${label} ${fmt(kg)} kg`)))),
    h('p', { class: 'note' }, '體重＝體脂肪＋去脂體重（InBody 的 BFM 與 FFM 欄位）',
      c.sum_check_kg ? `，兩者相加與體重差 ${c.sum_check_kg} kg（四捨五入）` : '，兩者相加剛好等於體重',
      '。骨骼肌與總體水分都包含在去脂體重裡、彼此重疊（肌肉本身含水），所以畫成括號而不是相加。')
  );
}

// ── 3. Trends with same-day range and the standard band ───────────────

function trendChart(body, key) {
  const pts = body.daily.filter((d) => d[key] != null);
  const range = body.detail_matches_latest ? body.detail?.metrics[key]?.range : null;
  return responsive((W) => {
    const H = 170;
    const M = { top: 12, right: 10, bottom: 24, left: 38 };
    const vals = pts.flatMap((d) => [d[`${key}_min`], d[`${key}_max`], d[key]]).filter((v) => v != null);
    let lo = Math.min(...vals);
    let hi = Math.max(...vals);
    const pad = Math.max((hi - lo) * 0.3, key === 'percent_body_fat' ? 0.6 : 0.4);
    lo -= pad;
    hi += pad;
    const t = pts.map((d) => Date.parse(`${d.date}T00:00:00`));
    const t0 = Math.min(...t);
    const t1 = Math.max(...t);
    const x = (v) => M.left + (t1 === t0 ? (W - M.left - M.right) / 2 : ((v - t0) / (t1 - t0)) * (W - M.left - M.right));
    const y = (v) => M.top + (1 - (v - lo) / (hi - lo)) * (H - M.top - M.bottom);
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': `${body.fields[key]}趨勢；數值見每日數值表` });
    // the band is only drawn when one of its edges is inside the chart; otherwise it would just tint everything
    if (range && (range.low > lo || range.high < hi)) {
      const top = Math.min(Math.max(range.high, lo), hi);
      const bottom = Math.max(Math.min(range.low, hi), lo);
      if (top > bottom) svg.append(s('rect', { x: M.left, y: y(top), width: W - M.left - M.right, height: y(bottom) - y(top), style: 'fill:var(--ok-wash)' }));
    }
    const ticks = [lo + (hi - lo) * 0.15, (lo + hi) / 2, hi - (hi - lo) * 0.15];
    ticks.forEach((v) => {
      svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(v), y2: y(v), style: 'stroke:var(--grid)' }));
      svg.append(s('text', { x: M.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v.toFixed(1)));
    });
    svg.append(s('polyline', { points: pts.map((d, i) => `${x(t[i])},${y(d[key])}`).join(' '), style: 'fill:none;stroke:var(--series-1);stroke-width:2' }));
    pts.forEach((d, i) => {
      if (d.scans > 1 && d[`${key}_max`] > d[`${key}_min`]) {
        svg.append(s('line', { x1: x(t[i]), x2: x(t[i]), y1: y(d[`${key}_min`]), y2: y(d[`${key}_max`]), style: 'stroke:var(--series-1);stroke-width:6;stroke-linecap:round;opacity:.3' }));
      }
      svg.append(s('circle', { cx: x(t[i]), cy: y(d[key]), r: 3.5, style: 'fill:var(--series-1)' },
        s('title', {}, `${d.date}：平均 ${fmt(d[key])}${UNITS[key]}（${d.scans} 次，${fmt(d[`${key}_min`])}–${fmt(d[`${key}_max`])}）`)));
    });
    svg.append(s('text', { x: x(t[0]), y: H - 6 }, md(pts[0].date)));
    svg.append(s('text', { x: x(t[t.length - 1]), y: H - 6, 'text-anchor': 'end' }, md(pts[pts.length - 1].date)));
    return svg;
  });
}

function inRange(body, key, pts) {
  const range = body.detail_matches_latest ? body.detail?.metrics[key]?.range : null;
  return range && pts.every((d) => d[`${key}_min`] >= range.low && d[`${key}_max`] <= range.high);
}

function trendBlock(body) {
  const keys = TRENDS.filter((k) => body.daily.some((d) => d[k] != null));
  return taggedSection(
    '趨勢',
    ['calc'],
    h('div', { class: 'card', style: 'margin-bottom:12px' },
      h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink-2)' },
        h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-1)' }), '當天平均'),
        h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-1);opacity:.3' }), '當天多次量測的最低–最高'),
        body.detail_matches_latest && h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--ok-wash);border:1px solid var(--ok)' }), 'InBody 標準範圍（最近一次給的）'))),
    h('div', { class: 'multiples' },
      keys.map((key) => {
        const pts = body.daily.filter((d) => d[key] != null);
        const first = pts[0];
        const now = pts[pts.length - 1];
        const delta = now[key] - first[key];
        const noise = body.max_same_day_spread[key];
        const inside = Math.abs(delta) <= noise;
        return h('div', { class: 'card mini' },
          h('h3', {}, body.fields[key]),
          h('div', { class: 'now num' }, fmt(now[key]), h('small', {}, UNITS[key])),
          inRange(body, key, pts) && h('div', { style: 'font-size:12px;color:var(--ok)' }, '這段期間都在 InBody 標準範圍內'),
          h('div', { style: 'font-size:12.5px;color:var(--ink-2);margin:2px 0 4px' },
            `${md(first.date)} 起 ${delta >= 0 ? '+' : ''}${fmt(delta)}${UNITS[key]} `,
            h('span', { class: 'pill' }, inside ? '在誤差內' : '超出同日誤差')),
          trendChart(body, key));
      })),
    h('p', { class: 'note' }, '每個點是當天量測的平均（同一天常連量 2–3 次）；「在誤差內」是指變化沒有超過同一天連量的最大差距。')
  );
}

// ── 4. Change vs measurement noise (diverging bars) ───────────────────

function changeBlock(body) {
  const daily = body.daily;
  if (daily.length < 2) return null;
  const prev = daily[daily.length - 2];
  const last = daily[daily.length - 1];
  const keys = TRENDS.filter((k) => prev[k] != null && last[k] != null);
  const rows = keys.map((k) => ({ key: k, delta: last[k] - prev[k], noise: body.max_same_day_spread[k] }));
  const chart = responsive((W) => {
    const labelW = W < 520 ? 70 : 100;
    const rowH = 38;
    const H = rows.length * rowH + 26;
    const x0 = labelW + 6;
    const x1 = W - 70;
    const maxAbs = Math.max(...rows.flatMap((r) => [Math.abs(r.delta), r.noise]), 0.5) * 1.2;
    const x = (v) => x0 + ((v + maxAbs) / (2 * maxAbs)) * (x1 - x0);
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': `${prev.date} 到 ${last.date} 的變化與同日量測誤差` });
    svg.append(s('line', { x1: x(0), x2: x(0), y1: 4, y2: H - 20, style: 'stroke:var(--ink-2)' }));
    svg.append(s('text', { x: x(0), y: H - 6, 'text-anchor': 'middle' }, '0'));
    rows.forEach((r, i) => {
      const y = 8 + i * rowH;
      svg.append(s('text', { x: 0, y: y + 15, style: 'font-size:13px;fill:var(--ink)' }, body.fields[r.key]));
      svg.append(s('rect', { x: x(-r.noise), y, width: x(r.noise) - x(-r.noise), height: 22, rx: 4, style: 'fill:var(--surface-2)' },
        s('title', {}, `同日連量最大差距 ±${r.noise}${UNITS[r.key]}`)));
      const inside = Math.abs(r.delta) <= r.noise;
      const a = Math.min(x(0), x(r.delta));
      svg.append(s('rect', { x: a, y: y + 5, width: Math.max(Math.abs(x(r.delta) - x(0)), 2), height: 12, rx: 3, style: `fill:var(${inside ? '--cat-5' : '--series-1'})` }));
      svg.append(s('text', { x: x1 + 8, y: y + 15, style: `font-size:13px;font-weight:600;fill:var(${inside ? '--ink-2' : '--ink'})` },
        `${r.delta >= 0 ? '+' : ''}${fmt(r.delta)}${UNITS[r.key]}`));
    });
    return svg;
  });
  return taggedSection(
    `最近兩次量測日的變化：${md(prev.date)} → ${md(last.date)}`,
    ['calc'],
    h('div', { class: 'card' },
      h('div', { class: 'legend', style: 'display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink-2);margin-bottom:6px' },
        h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--surface-2);border:1px solid var(--line)' }), '同日連量的最大差距（誤差帶）'),
        h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--cat-5)' }), '變化在誤差內'),
        h('span', {}, h('span', { class: 'legend-swatch', style: 'background:var(--series-1)' }), '變化超出誤差')),
      chart),
    h('p', { class: 'note' }, '灰色底是同一天連續量測時出現過的最大差距；變化落在灰色裡，就無法和量測誤差區分。這只描述數字，不推論原因。')
  );
}

// ── 5. When the scans were taken ──────────────────────────────────────

function timingBlock(body) {
  const scans = body.scans.filter((sc) => sc.datetime);
  if (scans.length < 2) return null;
  const mins = (sc) => Number(sc.datetime.slice(11, 13)) * 60 + Number(sc.datetime.slice(14, 16));
  const chart = responsive((W) => {
    const H = 150;
    const M = { top: 10, right: 12, bottom: 24, left: 44 };
    const t = scans.map((sc) => Date.parse(`${sc.date}T00:00:00`));
    const t0 = Math.min(...t);
    const t1 = Math.max(...t);
    const lo = Math.max(Math.floor(Math.min(...scans.map(mins)) / 60) * 60 - 60, 0);
    const hi = Math.min(Math.ceil(Math.max(...scans.map(mins)) / 60) * 60 + 60, 24 * 60);
    const x = (v) => M.left + (t1 === t0 ? (W - M.left - M.right) / 2 : ((v - t0) / (t1 - t0)) * (W - M.left - M.right));
    const y = (m) => M.top + ((m - lo) / (hi - lo)) * (H - M.top - M.bottom);
    const svg = s('svg', { width: W, height: H, role: 'img', 'aria-label': '每次量測的時段' });
    for (let m = lo; m <= hi; m += 120) {
      svg.append(s('line', { x1: M.left, x2: W - M.right, y1: y(m), y2: y(m), style: 'stroke:var(--grid)' }));
      svg.append(s('text', { x: M.left - 6, y: y(m) + 4, 'text-anchor': 'end' }, `${String(m / 60).padStart(2, '0')}:00`));
    }
    scans.forEach((sc, i) => svg.append(s('circle', { cx: x(t[i]), cy: y(mins(sc)), r: 4.5, style: 'fill:var(--series-1);opacity:.8' },
      s('title', {}, `${sc.datetime.replace('T', ' ').slice(0, 16)}：體脂率 ${fmt(sc.percent_body_fat)}%`))));
    svg.append(s('text', { x: x(t0), y: H - 6 }, md(scans[scans.length - 1].date)));
    svg.append(s('text', { x: x(t1), y: H - 6, 'text-anchor': 'end' }, md(scans[0].date)));
    return svg;
  });
  const times = scans.map((sc) => sc.datetime.slice(11, 16)).sort();
  const toMin = (hhmm) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));
  const gap = toMin(times[times.length - 1]) - toMin(times[0]);
  return taggedSection(
    '量測時段',
    ['inbody'],
    h('div', { class: 'card chart' }, chart),
    h('p', { class: 'note' }, `${scans.length} 次量測最早 ${times[0]}、最晚 ${times[times.length - 1]}，相差約 ${Math.round(gap / 6) / 10} 小時。InBody 會受飲水、進食、運動與時段影響；沒有量測條件的紀錄，所以只能看時段，條件視為未知。`)
  );
}

// ── 6. Table (the accessible view of every chart above) ────────────────

function tableBlock(body) {
  return taggedSection(
    '每日數值',
    ['calc'],
    h('div', { class: 'table-wrap' },
      h('table', {},
        h('thead', {}, h('tr', {}, ['日期', '次數', '時段', ...Object.values(body.fields)].map((t) => h('th', { scope: 'col' }, t)))),
        h('tbody', {},
          [...body.daily].reverse().map((d) =>
            h('tr', {}, h('td', {}, d.date), h('td', {}, d.scans), h('td', {}, (d.times ?? []).join('、')),
              Object.keys(body.fields).map((key) => h('td', { class: 'num' }, d[key] !== null ? fmt(d[key]) : '—')))))))
  );
}
