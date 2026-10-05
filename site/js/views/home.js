import { h, clear } from '../dom.js';
import {
  bpm,
  clock,
  dayLabel,
  daysBetween,
  garminLabel,
  km,
  pace,
  span,
  stamp,
  timeOfDay,
  todayIso,
  weekday,
} from '../format.js';
import { sourceNote } from './common.js';

const FILTERS = [
  ['all', '全部'],
  ['run', '跑步'],
  ['strength', '重訓'],
];
let filter = 'all';

export function renderHome(ctx) {
  const today = todayIso();
  return {
    title: '',
    node: h('div', {}, hero(ctx, today), week(ctx, today), log(ctx)),
  };
}

// ── Today + race ───────────────────────────────────────────────────────

function hero(ctx, today) {
  return h('div', { class: 'hero' }, todayCard(ctx, today), raceCard(ctx, today));
}

function todayCard(ctx, today) {
  const days = ctx.site.plan?.days ?? [];
  const day = ctx.planDays.get(today) ?? days.find((d) => d.date > today);
  if (!day) {
    return h('div', { class: 'card' }, h('div', { class: 'eyebrow' }, 'Garmin Coach'),
      h('h1', {}, '沒有可用的課表快照'), h('p', { class: 'muted' }, '需要先擷取當週的 Coach 課表。'));
  }
  const isToday = day.date === today;
  const eyebrow = `${isToday ? '今天' : '下一堂'} · ${dayLabel(day.date)}`;
  if (day.rest) {
    return h('div', { class: 'card' }, h('div', { class: 'eyebrow' }, eyebrow), h('h1', {}, '休息日'),
      h('p', { class: 'muted' }, `Coach 排課代碼 ${day.workout_type}`));
  }
  const detail = day.detail;
  return h(
    'a',
    { class: 'card today', href: `#/plan/${day.date}` },
    h('div', { class: 'eyebrow' }, `${eyebrow} · Garmin Coach`),
    h('h1', {}, day.name),
    detail?.description && h('div', { class: 'desc' }, detail.description),
    h(
      'div',
      { class: 'kv' },
      h('span', {}, '預估 ', h('b', {}, span(day.estimated_duration_s))),
      detail && h('span', {}, '預估訓練效果 ', h('b', {}, `${garminLabel(detail.training_effect_label)} ${detail.estimated_training_effect}`)),
      h('span', { class: 'mono' }, day.workout_type)
    ),
    h('p', { class: 'note' }, '看課表步驟 →')
  );
}

function raceCard(ctx, today) {
  const upcoming = ctx.site.races.filter((r) => r.date >= today);
  const main = upcoming.find((r) => r.primary) ?? upcoming[0];
  if (!main) return h('div', { class: 'card' }, h('div', { class: 'eyebrow' }, '目標賽事'), h('p', { class: 'muted' }, '行事曆上沒有接下來的比賽。'));
  const before = upcoming.filter((r) => r !== main && r.registered && r.date < main.date);
  const goalPace = main.goal_time_s && main.distance_m ? main.goal_time_s / (main.distance_m / 1000) : null;
  return h(
    'div',
    { class: 'card race' },
    h('div', { class: 'eyebrow' }, main.primary ? '目標賽事 · Coach 計畫終點' : '下一場比賽'),
    h('div', { class: 'countdown num' }, daysBetween(today, main.date), h('small', {}, '天後')),
    h('div', { style: 'font-weight:600' }, main.title),
    h(
      'div',
      { class: 'kv' },
      h('span', {}, dayLabel(main.date), ' ', main.start_time_local ?? ''),
      main.distance_m && h('span', {}, h('b', {}, km(main.distance_m)), ' km'),
      main.goal_time_s && h('span', {}, '目標 ', h('b', {}, clock(main.goal_time_s))),
      goalPace && h('span', {}, h('b', {}, pace(goalPace)), ' /km')
    ),
    before.length > 0 &&
      h(
        'p',
        { class: 'note' },
        '之前還有：',
        before.map((r, i) => [i ? '、' : '', `${dayLabel(r.date)} ${r.title}`])
      ),
    sourceNote(ctx, main.src)
  );
}

// ── This week (Coach window) ───────────────────────────────────────────

function week(ctx, today) {
  const plan = ctx.site.plan;
  if (!plan) return null;
  const doneByDate = new Map();
  for (const a of ctx.site.activities) {
    if (a.kind !== 'run') continue;
    doneByDate.set(a.date, (doneByDate.get(a.date) ?? 0) + a.distance_m);
  }
  return h(
    'section',
    { class: 'section' },
    h(
      'div',
      { class: 'section-head' },
      h('h2', {}, 'Coach 課表'),
      h('span', { class: 'muted', style: 'font-size:13px' }, `${plan.name} · 擷取於 ${stamp(plan.captured_at)}`)
    ),
    h(
      'div',
      { class: 'week', role: 'list' },
      plan.days.map((day) => {
        const done = doneByDate.get(day.date);
        const body = [
          h('span', { class: 'd' }, `${day.date.slice(5).replace('-', '/')} 週${weekday(day.date)}`),
          h('span', { class: 'w' }, day.rest ? '休息' : day.name),
          !day.rest && h('span', { class: 'm' }, span(day.estimated_duration_s)),
          !day.rest && day.detail?.description && h('span', { class: 'm mono' }, day.detail.description),
          done && h('span', { class: 'pill ok' }, `完成 ${km(done)} km`),
        ];
        const cls = ['day', day.date === today && 'is-today', day.rest && 'is-rest'];
        return day.rest
          ? h('div', { class: cls, role: 'listitem' }, body)
          : h('a', { class: cls, role: 'listitem', href: `#/plan/${day.date}` }, body);
      })
    ),
    h('p', { class: 'note' }, 'Garmin Coach 每天早上重排，API 只回傳當週；過去的課要在當天存快照才留得住。')
  );
}

// ── Training log ───────────────────────────────────────────────────────

function log(ctx) {
  const list = h('div', { class: 'log' });
  const chips = h('div', { class: 'chips', role: 'group', 'aria-label': '篩選活動' });
  const draw = () => {
    clear(chips).append(
      ...FILTERS.map(([value, label]) =>
        h('button', { class: 'chip', type: 'button', 'aria-pressed': String(filter === value), onclick: () => { filter = value; draw(); } }, label)
      )
    );
    clear(list).append(...logDays(ctx));
  };
  draw();
  const head = h('div', { class: 'section-head' }, h('h2', {}, '訓練日誌'), chips);
  return h('section', { class: 'section' }, head, list,
    sourceNote(ctx, [...new Set(ctx.site.activities.map((a) => a.src))], '活動清單來源'));
}

function logDays(ctx) {
  const shown = ctx.site.activities.filter((a) => filter === 'all' || a.kind === filter);
  if (!shown.length) return [h('p', { class: 'muted' }, '這個篩選條件下沒有活動。')];
  const byDate = new Map();
  for (const a of shown) byDate.set(a.date, [...(byDate.get(a.date) ?? []), a]);
  return [...byDate].map(([date, items]) =>
    h('div', { class: 'log-day' }, h('h3', {}, dayLabel(date)), h('div', { class: 'log-items' }, items.map((a) => entry(ctx, a))))
  );
}

function entry(ctx, a) {
  const insight = a.insight && ctx.insights.get(a.insight);
  const meta =
    a.kind === 'run'
      ? [timeOfDay(a.start_local), `${km(a.distance_m, 2)} km`, clock(a.duration_s), `${pace(a.pace_s_per_km)} /km`, `心率 ${bpm(a.avg_hr)}`]
      : [timeOfDay(a.start_local), clock(a.duration_s), `心率 ${bpm(a.avg_hr)}`];
  return h(
    'a',
    { class: ['entry', insight && 'has-insight'], href: `#/activity/${a.id}` },
    h('span', { class: 'icon', 'aria-hidden': 'true' }, a.kind === 'run' ? '跑' : a.kind === 'strength' ? '重' : '其'),
    h(
      'div',
      {},
      h('div', { class: 'title' }, a.name),
      h('div', { class: 'meta num' }, meta.map((m) => h('span', {}, m)))
    ),
    h(
      'div',
      { class: 'side' },
      insight && h('span', { class: 'pill accent' }, 'AI 解說'),
      insight && h('span', { class: 'pill' }, `課表 ${insight.workout.name}`),
      a.race && h('span', { class: 'pill warn' }, '比賽')
    )
  );
}
