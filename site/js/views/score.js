import { h, s } from '../dom.js';
import { dayLabel, km, clock } from '../format.js';
import { layer } from './common.js';

// Execution score views. The score, headline and summary are computed by build.py
// (rules.json); these functions only lay them out.

const TONE = { 優秀: 'ok', 良好: 'ok', 尚可: 'warn', 偏離: 'off' };
const STATUS = {
  in: ['在目標內', 'in'],
  fast: ['比課表快', 'off'],
  slow: ['比課表慢', 'off'],
  high: ['心率偏高', 'off'],
  low: ['心率偏低', 'off'],
  mixed: ['時快時慢', 'off'],
  missing: ['沒有跑到', 'off'],
  rest: ['休息', 'rest'],
  open: ['沒有目標', 'rest'],
};

export function gradePill(execution) {
  return h('span', { class: ['pill', TONE[execution.grade]] }, execution.grade);
}

/** Compact "80% 良好" pill for the training log. */
export function scorePill(execution) {
  return h('span', { class: ['pill', TONE[execution.grade]], title: execution.headline }, `${execution.score}% ${execution.grade}`);
}

function ring(score) {
  const r = 38;
  const c = 2 * Math.PI * r;
  return s(
    'svg',
    { class: 'score-ring', viewBox: '0 0 92 92', width: 92, height: 92, role: 'img', 'aria-label': `執行分數 ${score}%` },
    s('circle', { cx: 46, cy: 46, r, class: 'track' }),
    s('circle', { cx: 46, cy: 46, r, class: 'value', 'stroke-dasharray': `${(c * score) / 100} ${c}`, transform: 'rotate(-90 46 46)' }),
    s('text', { x: 46, y: 52, 'text-anchor': 'middle' }, `${score}%`)
  );
}

/** Version A — home page: ring + headline + one-paragraph summary + three numbers. */
export function scoreCard(activity, execution) {
  const scored = execution.steps.filter((st) => st.score !== null && st.score !== undefined);
  const main = scored.find((st) => !['warmup', 'cooldown', 'recovery'].includes(st.kind));
  const gap = main && paceGap(main);
  return h(
    'div',
    { class: 'card score-card' },
    h('div', { class: 'eyebrow' }, '最近一次跑步 · ', dayLabel(activity.date)),
    h(
      'div',
      { class: 'score-top' },
      ring(execution.score),
      h(
        'div',
        { class: 'score-text' },
        h('div', { class: 'score-title' }, h('span', {}, `${execution.workout ?? activity.name}　執行分數 ${execution.score}%`), gradePill(execution)),
        h('p', { class: 'score-headline' }, execution.headline),
        h('p', { class: 'score-summary' }, execution.summary)
      )
    ),
    h(
      'div',
      { class: 'score-metrics' },
      metric('落在目標內', `${execution.in_range_laps}／${execution.scored_laps} 圈`),
      metric(main ? `${main.label}` : '主課', gap ?? (main ? STATUS[main.status][0] : '—')),
      metric('距離／時間', `${km(activity.distance_m, 2)} km · ${clock(activity.duration_s)}`)
    ),
    h('p', { class: 'note' }, h('a', { href: `#/activity/${activity.id}` }, '看逐段對照與 AI 回顧 →'))
  );
}

function metric(label, value) {
  return h('div', { class: 'metric' }, h('span', {}, label), h('b', {}, value));
}

/** "快 7 秒/km" style gap between the main step's average and the nearer target edge. */
function paceGap(st) {
  if (!st.target || st.target.type !== 'pace' || !st.actual?.pace_s_per_km) return null;
  const p = st.actual.pace_s_per_km;
  if (p < st.target.fast_s_per_km) return `快 ${Math.round(st.target.fast_s_per_km - p)} 秒/km`;
  if (p > st.target.slow_s_per_km) return `慢 ${Math.round(p - st.target.slow_s_per_km)} 秒/km`;
  return '在目標內';
}

/** Version B — activity page: segment timeline (width = planned time) + summary. */
export function scoreTimeline(execution) {
  const blocks = execution.segments?.length ? execution.segments : execution.steps.map((st) => ({ label: st.label, status: st.status, seconds: st.planned_s }));
  const total = blocks.reduce((n, b) => n + (b.seconds || 0), 0) || 1;
  return h(
    'section',
    { class: 'section' },
    h(
      'div',
      { class: 'section-head' },
      h('div', { style: 'display:flex;gap:8px;align-items:center' }, h('h2', {}, '執行分數'), layer('calc')),
      h('span', { class: 'score-big' }, `${execution.score}%`, ' ', gradePill(execution))
    ),
    h(
      'div',
      { class: 'card' },
      h('p', { class: 'score-headline', style: 'margin-top:0' }, execution.headline),
      h(
        'div',
        { class: 'timeline', role: 'img', 'aria-label': execution.steps.map((st) => `${st.label}：${STATUS[st.status][0]}`).join('，') },
        // width follows the time actually spent; very short reps get a minimum so they stay visible
        blocks.map((b) =>
          h('div', { class: ['seg', STATUS[b.status][1]], style: `flex:${Math.max(b.seconds || 0, total * 0.012)}`, title: `${b.label}：${STATUS[b.status][0]}` })
        )
      ),
      h(
        'div',
        { class: 'timeline-labels' },
        execution.steps
          .filter((st) => st.status !== 'rest')
          .map((st) => h('span', {}, `${st.label} `, h('b', { class: STATUS[st.status][1] }, STATUS[st.status][1] === 'in' ? '✓' : STATUS[st.status][0])))
      ),
      h('p', { class: 'score-summary' }, execution.summary),
      h(
        'p',
        { class: 'note legend' },
        h('span', { class: 'swatch in' }), '在目標內　',
        h('span', { class: 'swatch off' }), '偏離目標　',
        h('span', { class: 'swatch rest' }), '休息或沒有目標'
      ),
      h(
        'details',
        { class: 'how' },
        h('summary', {}, '分數怎麼算'),
        h(
          'p',
          { class: 'note' },
          '每一圈的平均配速（或心率）落在手錶執行的課表目標內就是 100 分；超出範圍時依超出幅度扣分，偏快和偏慢都扣。',
          `主課合計占 ${Math.round(execution.main_share * 100)}%，熱身、緩和合計占 ${Math.round((1 - execution.main_share) * 100)}%；每超出目標邊界 1% 扣 ${execution.penalty_per_pct} 分。`,
          `規則版本 v${execution.rule_version}，參數在 rules.json；這不是 Garmin 的 execution score，也不考慮天氣。`
        )
      )
    )
  );
}

/** Home page card when the latest run had no workout to compare against. */
export function noScoreCard(activity) {
  return h(
    'div',
    { class: 'card score-card' },
    h('div', { class: 'eyebrow' }, '最近一次跑步 · ', dayLabel(activity.date)),
    h('div', { class: 'score-title' }, h('span', {}, activity.name), h('span', { class: 'pill' }, '沒有課表可比')),
    h('p', { class: 'score-summary' }, `${km(activity.distance_m, 2)} km · ${clock(activity.duration_s)}。這次不是從手錶課表啟動，所以不給執行分數。`),
    h('p', { class: 'note' }, h('a', { href: `#/activity/${activity.id}` }, '看這次跑步 →'))
  );
}
