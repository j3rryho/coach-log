import { h, s, clear } from '../dom.js';
import { bpm, clock, pace } from '../format.js';

const HEIGHT = 240;
const M = { top: 22, right: 12, bottom: 28, left: 36 };

/**
 * Heart rate per lap, laid out on elapsed time so long and short laps keep
 * their real width. Avg HR is a line (series 1), max HR dots (series 2);
 * the Coach target is a neutral band over the laps that belong to the workout.
 * The lap table under the chart is the table view.
 */
export function lapChart(laps, { band = null, refs = [] } = {}) {
  const host = h('div');
  const tip = h('div', { class: 'tooltip', hidden: true });
  const legend = h(
    'div',
    { class: 'legend' },
    h('span', { class: 'key' }, h('span', { class: 'swatch', style: 'background:var(--series-1)' }), '每圈平均心率'),
    h('span', { class: 'key' }, h('span', { class: 'swatch dot', style: 'background:var(--series-2)' }), '每圈最高心率'),
    band && h('span', { class: 'key' }, h('span', { class: 'swatch band' }), `Coach 目標 ${band.low}–${band.high}`),
    // reference lines are keyed here rather than labeled inline, where they collide with dots on narrow screens
    refs.map((ref) => h('span', { class: 'key' }, h('span', { class: 'swatch', style: 'background:var(--ink-2);height:1px' }), `${ref.label} ${ref.value}`))
  );
  const root = h('figure', { class: 'chart', style: 'margin:0' }, legend, host, tip);

  let lastWidth = 0;
  const fit = () => {
    const width = Math.round(host.clientWidth);
    if (width && width !== lastWidth) {
      lastWidth = width;
      draw(width);
    }
  };
  new ResizeObserver(fit).observe(host);
  // First draw right after the view is mounted; ResizeObserver can lag (or not run in background tabs).
  setTimeout(fit, 0);

  function draw(width) {
    const total = laps.reduce((sum, lap) => sum + lap.time_s, 0);
    const spans = [];
    let t = 0;
    for (const lap of laps) {
      spans.push({ lap, t0: t, t1: t + lap.time_s, mid: t + lap.time_s / 2 });
      t += lap.time_s;
    }
    const inPlan = spans.filter((sp) => sp.lap.workout_step !== null && sp.lap.workout_step !== undefined);
    const planEnd = inPlan.length ? inPlan[inPlan.length - 1].t1 : null;

    const values = laps.flatMap((l) => [l.avg_hr, l.max_hr]).filter(Boolean);
    const lo = Math.floor((Math.min(...values, band?.low ?? Infinity, ...refs.map((r) => r.value)) - 6) / 10) * 10;
    const hi = Math.ceil((Math.max(...values, band?.high ?? -Infinity, ...refs.map((r) => r.value)) + 4) / 10) * 10;
    const pw = width - M.left - M.right;
    const ph = HEIGHT - M.top - M.bottom;
    const x = (sec) => M.left + (sec / total) * pw;
    const y = (v) => M.top + (1 - (v - lo) / (hi - lo)) * ph;

    const svg = s('svg', { width, height: HEIGHT, role: 'img', 'aria-label': '每圈平均與最高心率；完整數值見下方圈數表' });

    // grid + y ticks
    for (let v = lo; v <= hi; v += 10) {
      svg.append(
        s('line', { x1: M.left, x2: width - M.right, y1: y(v), y2: y(v), stroke: 'var(--grid)', 'stroke-width': 1 }),
        s('text', { x: M.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v)
      );
    }
    // x ticks every 10 min (5 if short)
    const step = total > 1500 ? 600 : 300;
    for (let sec = 0; sec <= total; sec += step) {
      svg.append(s('text', { x: x(sec), y: HEIGHT - 8, 'text-anchor': 'middle' }, `${sec / 60}′`));
    }

    if (band) {
      const bandEnd = planEnd ?? total;
      svg.append(
        s('rect', { x: x(0), width: x(bandEnd) - x(0), y: y(band.high), height: y(band.low) - y(band.high), fill: 'var(--band)' })
      );
    }
    if (planEnd !== null && planEnd < total) {
      svg.append(
        s('line', { x1: x(planEnd), x2: x(planEnd), y1: M.top - 4, y2: M.top + ph, stroke: 'var(--muted)', 'stroke-width': 1 }),
        s('text', { x: x(planEnd) - 4, y: M.top - 8, 'text-anchor': 'end' }, '課表結束 →')
      );
    }
    for (const ref of refs) {
      svg.append(
        s('line', { x1: M.left, x2: width - M.right, y1: y(ref.value), y2: y(ref.value), stroke: 'var(--ink-2)', 'stroke-width': 1 })
      );
    }

    // avg HR line + dots, max HR dots
    const avgPts = spans.filter((sp) => sp.lap.avg_hr);
    svg.append(
      s('polyline', {
        points: avgPts.map((sp) => `${x(sp.mid)},${y(sp.lap.avg_hr)}`).join(' '),
        fill: 'none',
        stroke: 'var(--series-1)',
        'stroke-width': 2,
        'stroke-linejoin': 'round',
        'stroke-linecap': 'round',
      })
    );
    const marks = s('g');
    for (const sp of spans) {
      if (sp.lap.max_hr) marks.append(dot(x(sp.mid), y(sp.lap.max_hr), 'var(--series-2)'));
      if (sp.lap.avg_hr) marks.append(dot(x(sp.mid), y(sp.lap.avg_hr), 'var(--series-1)'));
    }
    svg.append(marks);

    // direct label: the single highest value only
    const peak = spans.reduce((a, b) => ((b.lap.max_hr ?? 0) > (a.lap.max_hr ?? 0) ? b : a));
    if (peak.lap.max_hr) {
      svg.append(s('text', { x: x(peak.mid) + 8, y: y(peak.lap.max_hr) + 4, style: 'fill:var(--ink-2)' }, `最高 ${peak.lap.max_hr}`));
    }

    // hover: crosshair + tooltip, hit area = the whole lap column
    const cross = s('line', { y1: M.top, y2: M.top + ph, stroke: 'var(--ink-2)', 'stroke-width': 1, visibility: 'hidden' });
    svg.append(cross);
    for (const sp of spans) {
      const show = () => {
        cross.setAttribute('x1', x(sp.mid));
        cross.setAttribute('x2', x(sp.mid));
        cross.setAttribute('visibility', 'visible');
        clear(tip).append(
          h('div', {}, h('b', {}, `第 ${sp.lap.n} 圈`), ' · ', sp.lap.workout_step === null || sp.lap.workout_step === undefined ? '課表外' : `課表步驟 ${sp.lap.workout_step + 1}`),
          h('div', {}, `${clock(sp.lap.time_s)} · ${(sp.lap.distance_m / 1000).toFixed(2)} km · ${pace(sp.lap.pace_s_per_km)} /km`),
          h('div', {}, '平均 ', h('b', {}, bpm(sp.lap.avg_hr)), ' · 最高 ', h('b', {}, bpm(sp.lap.max_hr)), ' bpm')
        );
        tip.hidden = false;
        const left = Math.min(Math.max(x(sp.mid) - 80, 0), width - tip.offsetWidth);
        tip.style.left = `${left}px`;
        tip.style.top = `${legend.offsetHeight + M.top + 4}px`;
      };
      const hide = () => {
        cross.setAttribute('visibility', 'hidden');
        tip.hidden = true;
      };
      svg.append(
        s('rect', {
          x: x(sp.t0),
          width: Math.max(x(sp.t1) - x(sp.t0), 1),
          y: M.top,
          height: ph,
          fill: 'transparent',
          onpointerenter: show,
          onpointermove: show,
          onpointerdown: show,
          onpointerleave: hide,
        })
      );
    }
    clear(host).append(svg);
  }

  return root;
}

function dot(cx, cy, color) {
  return s('circle', { cx, cy, r: 4.5, fill: color, stroke: 'var(--surface)', 'stroke-width': 2 });
}

/**
 * One measure over dates (a single series, so no legend: the card title names it).
 * Points are daily means; the tooltip shows how many scans were averaged.
 */
export function lineChart(points, { unit = '', digits = 1 } = {}) {
  const host = h('div');
  const tip = h('div', { class: 'tooltip', hidden: true });
  const root = h('figure', { class: 'chart', style: 'margin:0' }, host, tip);
  const height = 150;
  const m = { top: 12, right: 10, bottom: 24, left: 38 };
  let lastWidth = 0;
  const fit = () => {
    const width = Math.round(host.clientWidth);
    if (width && width !== lastWidth) {
      lastWidth = width;
      draw(width);
    }
  };
  new ResizeObserver(fit).observe(host);
  setTimeout(fit, 0);

  function draw(width) {
    const days = points.map((p) => Date.parse(`${p.date}T00:00:00`));
    const t0 = Math.min(...days);
    const t1 = Math.max(...days);
    const values = points.map((p) => p.value);
    const pad = Math.max((Math.max(...values) - Math.min(...values)) * 0.25, 0.3);
    const lo = Math.min(...values) - pad;
    const hi = Math.max(...values) + pad;
    const pw = width - m.left - m.right;
    const ph = height - m.top - m.bottom;
    const x = (t) => m.left + (t1 === t0 ? pw / 2 : ((t - t0) / (t1 - t0)) * pw);
    const y = (v) => m.top + (1 - (v - lo) / (hi - lo)) * ph;
    const svg = s('svg', { width, height, role: 'img', 'aria-label': '趨勢圖；數值見下方表格' });
    for (const v of [lo + (hi - lo) * 0.2, (lo + hi) / 2, hi - (hi - lo) * 0.2]) {
      svg.append(
        s('line', { x1: m.left, x2: width - m.right, y1: y(v), y2: y(v), stroke: 'var(--grid)', 'stroke-width': 1 }),
        s('text', { x: m.left - 6, y: y(v) + 4, 'text-anchor': 'end' }, v.toFixed(digits))
      );
    }
    const first = points[0];
    const last = points[points.length - 1];
    svg.append(
      s('text', { x: x(days[0]), y: height - 6, 'text-anchor': 'start' }, first.date.slice(5).replace('-', '/')),
      s('text', { x: x(days[days.length - 1]), y: height - 6, 'text-anchor': 'end' }, last.date.slice(5).replace('-', '/')),
      s('polyline', {
        points: points.map((p, i) => `${x(days[i])},${y(p.value)}`).join(' '),
        fill: 'none',
        stroke: 'var(--series-1)',
        'stroke-width': 2,
        'stroke-linejoin': 'round',
        'stroke-linecap': 'round',
      })
    );
    points.forEach((p, i) => {
      const show = () => {
        clear(tip).append(
          h('div', {}, h('b', {}, p.date)),
          h('div', {}, `${p.value.toFixed(digits)} ${unit}`, p.scans > 1 ? `（${p.scans} 次量測平均）` : '')
        );
        tip.hidden = false;
        tip.style.left = `${Math.min(Math.max(x(days[i]) - 70, 0), width - tip.offsetWidth)}px`;
        tip.style.top = `${Math.max(y(p.value) - 64, 0)}px`;
      };
      const hide = () => {
        tip.hidden = true;
      };
      svg.append(
        dot(x(days[i]), y(p.value), 'var(--series-1)'),
        s('circle', { cx: x(days[i]), cy: y(p.value), r: 14, fill: 'transparent', onpointerenter: show, onpointerdown: show, onpointerleave: hide })
      );
    });
    clear(host).append(svg);
  }
  return root;
}
