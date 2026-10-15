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
  weekday,
} from '../format.js';
import { insightKindPill, layer, pairingPill, planBar, planSentence, sourceNote, taggedSection } from './common.js';
import { noScoreCard, scoreCard, scorePill } from './score.js';

const FILTERS = [
  ['all', '全部'],
  ['run', '跑步'],
  ['strength', '重訓'],
  ['other', '其他'],
];
let filter = 'all';
let shownDays = 30; // the full history is long; show recent days first

export function renderHome(ctx) {
  const today = ctx.today;
  return {
    title: '',
    // reminders are mostly about data freshness and coverage, so they follow the runner's own content
    node: h('div', {}, demoBanner(ctx), latestRun(ctx), hero(ctx, today), week(ctx, today), weekly(ctx), log(ctx), alerts(ctx)),
  };
}

function demoBanner(ctx) {
  if (ctx.site.dataset.kind !== 'demo') return null;
  return h('div', { class: 'banner', role: 'note' }, '目前顯示的是示範資料：合成、去識別化，不是真實訓練紀錄，也不是真實的跑前預測。',
    ctx.site.dataset.scenario ? ` 情境：${ctx.site.dataset.scenario}（基準時間 ${stamp(ctx.site.as_of)}）。` : '');
}

// ── Latest run (execution score, version A) ────────────────────────────

function latestRun(ctx) {
  const run = ctx.site.activities.find((a) => a.kind === 'run');
  if (!run) return null;
  const execution = ctx.site.details[String(run.id)]?.execution;
  return execution ? scoreCard(run, execution) : noScoreCard(run);
}

// ── Today + race ───────────────────────────────────────────────────────

function hero(ctx, today) {
  return h('div', { class: 'hero' }, todayCard(ctx, today), raceCard(ctx, today));
}

function todayCard(ctx, today) {
  const days = ctx.site.plan?.days ?? [];
  const day = ctx.planDays.get(today) ?? days.find((d) => d.date > today && d.snapshot_id);
  if (!day) {
    return h('div', { class: 'card' }, h('div', { class: 'eyebrow' }, 'Garmin Coach'),
      h('h1', {}, '沒有今天的課表快照'), h('p', { class: 'muted' }, '課表未知（不代表休息日）；需要先擷取當週的 Coach 課表。'));
  }
  const snap = ctx.snapshots.get(day.snapshot_id);
  const isToday = day.date === today;
  const eyebrow = `${isToday ? '今天' : '下一堂'} · ${dayLabel(day.date)}`;
  if (snap.rest) {
    return h('div', { class: 'card' }, h('div', { class: 'eyebrow' }, eyebrow), h('h1', {}, '休息日'),
      h('p', { class: 'muted' }, `Coach 排課代碼 ${snap.workout_type}`),
      h('p', { class: 'note' }, `課表擷取於 ${stamp(snap.captured_at)}`));
  }
  const detail = snap.detail;
  const pairs = (ctx.pairingsByDate.get(day.date) ?? []).filter((p) => p.activity_id);
  const confirmed = pairs.find((p) => p.status === 'confirmed');
  const done = confirmed && ctx.activities.get(String(confirmed.activity_id));
  const pre = ctx.site.insights.find((i) => i.meta.kind === 'pre_run' && i.meta.date === day.date);
  return h(
    'a',
    { class: 'card today', href: done ? `#/activity/${done.id}` : `#/plan/${day.date}` },
    h('div', { class: 'eyebrow' }, `${eyebrow} · Garmin Coach`),
    h('h1', {}, snap.name, h('span', { class: 'h1-sub' }, ` ${span(snap.estimated_duration_s)}`)),
    detail?.steps?.length
      ? [h('p', { class: 'plan-sentence', title: detail.description ? `Coach 原文：${detail.description}` : null }, planSentence(detail.steps, detail.main_label)),
          planBar(detail.steps)]
      : detail?.description && h('div', { class: 'desc' }, detail.description),
    h(
      'div',
      { class: 'kv' },
      detail && h('span', {}, '預估訓練效果 ', h('b', {}, `${garminLabel(detail.training_effect_label)} ${detail.estimated_training_effect}`)),
      h('span', { class: 'mono code', title: 'Garmin Coach 的排課代碼（原文）' }, snap.workout_type)
    ),
    done
      ? h('p', { class: 'note' }, pairingPill(confirmed), ` ${done.name} · ${km(done.distance_m, 2)} km · 看課表 vs 實際 →`)
      : pairs.length
        ? h('p', { class: 'note' }, pairingPill(pairs[0]), ' 同一天有跑步，但沒有確認是這堂課 →')
        : h('p', { class: 'note' }, pre ? [insightKindPill('pre_run'), ' 看課表步驟與課前解說 →'] : '看課表步驟（還沒有課前解說）→'),
    h('p', { class: 'note' }, `課表擷取於 ${stamp(snap.captured_at)}；Coach 每天會重排，之後可能已變動。`)
  );
}

// ── Context reminders (rules) ──────────────────────────────────────────

function alerts(ctx) {
  const report = ctx.site.context;
  // "system" rules explain how the site reads the data; they are listed on the sources page only
  const forRunner = report.rules.filter((r) => r.audience !== 'system');
  const fired = forRunner.filter((r) => r.status === 'triggered');
  const disabled = forRunner.filter((r) => r.status === 'disabled');
  const system = report.rules.filter((r) => r.audience === 'system' && r.status === 'triggered');
  const sources = report.sources.filter((s) => s.status !== 'ok');
  return taggedSection(
    '情境提醒',
    ['rule'],
    h(
      'div',
      { class: 'card' },
      fired.length
        ? fired.slice(0, 4).map((r) => r.alerts.slice(0, 1).map((a) => h('div', { class: ['alert', a.level === 'info' && 'info'] }, h('b', {}, `${r.id} `), a.text)))
        : h('p', { style: 'margin:0' }, '目前沒有觸發的提醒。'),
      h(
        'p',
        { class: 'note' },
        `${fired.length} 條觸發、${disabled.length} 條因資料不足停用；${sources.length} 個資料源不是最新或不完整。`,
        system.length > 0 && `另有 ${system.length} 條系統說明（${system.map((r) => r.title).join('、')}）只列在來源與限制頁。`,
        h('a', { href: '#/sources' }, '看資料狀態與全部規則 →')
      ),
      h('p', { class: 'note' }, report.note)
    )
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
    evenSplits(main),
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

/** build.py's even-pace table; old site.json files and races without a valid goal simply have none. */
function evenSplits(race) {
  const points = race.even_splits?.points;
  if (!points?.length) return null;
  return h(
    'details',
    { class: 'splits' },
    h('summary', {}, '等速通過時間 ', layer('calc')),
    h(
      'div',
      { class: 'table-wrap' },
      h(
        'table',
        {},
        h('caption', { class: 'note' }, '從起跑開始的經過時間，不是時鐘時刻'),
        h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, '檢查點'), h('th', { scope: 'col' }, '經過時間'))),
        h(
          'tbody',
          {},
          points.map((p) =>
            h(
              'tr',
              {},
              h('th', { scope: 'row' }, p.finish ? `終點 ${km(p.distance_m, 2)} km` : `${km(p.distance_m, 0)} km`),
              h('td', { class: 'num' }, clock(p.elapsed_s))
            )
          )
        )
      )
    ),
    h('p', { class: 'note' }, '依目標時間等速換算，僅供配速參考；不是 Garmin Coach 建議或完賽預測。')
  );
}

// ── This week (Coach window) ───────────────────────────────────────────

function week(ctx, today) {
  const plan = ctx.site.plan;
  if (!plan) return null;
  return h(
    'section',
    { class: 'section' },
    h(
      'div',
      { class: 'section-head' },
      h('div', { style: 'display:flex;gap:8px;align-items:center' }, h('h2', {}, 'Coach 課表'), layer('raw')),
      h('span', { class: 'muted', style: 'font-size:13px' }, `${plan.name} · 擷取於 ${stamp(plan.captured_at)}`)
    ),
    h(
      'div',
      { class: 'week', role: 'list' },
      plan.days.map((day) => {
        const date = h('span', { class: 'd' }, `${day.date.slice(5).replace('-', '/')} 週${weekday(day.date)}`);
        if (day.missing) {
          return h('div', { class: ['day', 'is-rest', day.date === today && 'is-today'], role: 'listitem', title: '這天沒有擷取到 Coach 課表' },
            date, h('span', { class: 'w' }, '沒有擷取'), h('span', { class: 'm' }, '不代表休息'));
        }
        if (day.executed) {  // a past day: the workout the watch ran, read from the FIT file
          const execution = ctx.site.details[String(day.executed.activity_id)]?.execution;
          return h('a', { class: ['day', day.date === today && 'is-today'], role: 'listitem', href: `#/activity/${day.executed.activity_id}`,
            title: '手錶實際執行的課表（FIT 檔）' },
            date, h('span', { class: 'w' }, day.executed.name),
            day.executed.estimated_duration_s && h('span', { class: 'm' }, span(day.executed.estimated_duration_s)),
            day.executed.description && h('span', { class: 'm mono' }, day.executed.description),
            execution ? scorePill(execution) : h('span', { class: 'pill' }, '已跑'),
            h('span', { class: 'm' }, '手錶實際執行'));
        }
        const snap = ctx.snapshots.get(day.snapshot_id);
        const pairs = (ctx.pairingsByDate.get(day.date) ?? []).filter((p) => p.activity_id);
        const confirmed = pairs.find((p) => p.status === 'confirmed');
        const pre = ctx.site.insights.some((i) => i.meta.kind === 'pre_run' && i.meta.date === day.date);
        const body = [
          date,
          h('span', { class: 'w' }, snap.rest ? '休息' : snap.name),
          !snap.rest && h('span', { class: 'm' }, span(snap.estimated_duration_s)),
          !snap.rest && snap.detail?.description && h('span', { class: 'm mono' }, snap.detail.description),
          confirmed ? pairingPill(confirmed) : pairs.length ? pairingPill(pairs[0]) : null,
          pre && insightKindPill('pre_run'),
          day.uuids_seen.length > 1 && h('span', { class: 'm', title: '這天的課表在不同擷取之間換過 UUID' }, `改過 ${day.uuids_seen.length - 1} 次`),
        ];
        const cls = ['day', day.date === today && 'is-today', snap.rest && 'is-rest'];
        return h('a', { class: cls, role: 'listitem', href: `#/plan/${day.date}` }, body);
      })
    ),
    h('p', { class: 'note' }, '本週一到週日。Garmin Coach 每天凌晨重排，API 只回傳今天起的課表；已經過去的日子，有從課表啟動的跑步就顯示手錶實際執行的課表，沒有就標「沒有擷取」。每份快照都保留，點進去可以看歷次版本。')
  );
}

// ── Weekly summary (computed) ──────────────────────────────────────────

function weekly(ctx) {
  const weeks = ctx.site.weeks ?? [];
  if (!weeks.length) return null;
  const end = (monday) => {
    const d = new Date(`${monday}T00:00:00`);
    d.setDate(d.getDate() + 6);
    return `${d.getMonth() + 1}/${d.getDate()}`;
  };
  return taggedSection(
    '每週摘要',
    ['calc'],
    h(
      'div',
      { class: 'table-wrap' },
      h(
        'table',
        {},
        h('thead', {}, h('tr', {}, ['週', '跑步', '距離', '時間', '最長', '重訓'].map((t) => h('th', { scope: 'col' }, t)))),
        h(
          'tbody',
          {},
          weeks.map((w) =>
            h(
              'tr',
              {},
              h('td', {}, `${Number(w.week_start.slice(5, 7))}/${Number(w.week_start.slice(8))}–${end(w.week_start)}`),
              h('td', {}, `${w.run_count} 次`),
              h('td', {}, `${km(w.run_distance_m)} km`),
              h('td', {}, clock(w.run_time_s)),
              h('td', {}, w.longest_run_m ? `${km(w.longest_run_m)} km` : '—'),
              h('td', {}, w.strength_count ? `${w.strength_count} 次 · ${clock(w.strength_time_s)}` : '—')
            )
          )
        )
      )
    ),
    weeks.some((w) => w.missing_values) &&
      h('p', { class: 'note' }, '有活動缺少距離或時間：缺的值不當作 0，加總只含有數值的活動（各週缺漏筆數見活動日誌的「距離未知」）。'),
    weeks.some((w) => w.other_count) && h('p', { class: 'note' }, '類型未知的活動不計入跑步或重訓。'),
    h('p', { class: 'note' }, '由活動清單加總（週一到週日，Asia/Taipei）；本週可能還沒結束。跑步含田徑場與跑步機；通勤單車不列入。')
  );
}

// ── Training log ───────────────────────────────────────────────────────

function log(ctx) {
  const list = h('div', { class: 'log' });
  const chips = h('div', { class: 'chips', role: 'group', 'aria-label': '篩選活動' });
  const draw = () => {
    clear(chips).append(
      ...FILTERS.map(([value, label]) =>
        h('button', { class: 'chip', type: 'button', 'aria-pressed': String(filter === value), onclick: () => { filter = value; shownDays = 30; draw(); } }, label)
      )
    );
    clear(list).append(...logDays(ctx));
  };
  draw();
  const head = h('div', { class: 'section-head' }, h('div', { style: 'display:flex;gap:8px;align-items:center' }, h('h2', {}, '訓練日誌'), layer('raw')), chips);
  return h('section', { class: 'section' }, head, list,
    sourceNote(ctx, [...new Set(ctx.site.activities.map((a) => a.src))], '活動清單來源'));
}

function logDays(ctx) {
  if (!ctx.site.activities.length) {
    return [h('div', { class: 'card' }, h('p', { style: 'margin:0' }, '還沒有任何活動資料。'),
      h('p', { class: 'note' }, ctx.server
        ? '到「同步」頁登入 Garmin，按「同步 Garmin」就會抓最近 14 天的活動。'
        : '用 Garmin MCP 擷取 get_activities_by_date 後重新執行 python3 build.py；或用 --dataset demo 看示範資料。'))];
  }
  const shown = ctx.site.activities.filter((a) => filter === 'all' || a.kind === filter);
  if (!shown.length) return [h('p', { class: 'muted' }, '這個篩選條件下沒有活動。')];
  const byDate = new Map();
  for (const a of shown) byDate.set(a.date, [...(byDate.get(a.date) ?? []), a]);
  const all = [...byDate];
  const days = all.slice(0, shownDays).map(([date, items]) =>
    h('div', { class: 'log-day' }, h('h3', {}, dayLabel(date)), h('div', { class: 'log-items' }, items.map((a) => entry(ctx, a))))
  );
  if (all.length > shownDays) {
    const rest = all.slice(shownDays).reduce((n, [, items]) => n + items.length, 0);
    days.push(h('button', { class: 'chip', type: 'button', style: 'margin-top:8px',
      onclick: (event) => { shownDays += 60; const list = event.target.closest('.log'); list.replaceChildren(...logDays(ctx)); } },
      `再顯示 60 天（還有 ${rest} 筆，最早 ${all[all.length - 1][0]}）`));
  }
  return days;
}

function entry(ctx, a) {
  const insight = a.insight && ctx.insights.get(a.insight);
  const meta =
    a.kind === 'run'
      ? [timeOfDay(a.start_local), a.distance_m === null ? '距離未知' : `${km(a.distance_m, 2)} km`, clock(a.duration_s), `${pace(a.pace_s_per_km)} /km`, `心率 ${bpm(a.avg_hr)}`]
      : [timeOfDay(a.start_local), clock(a.duration_s), `心率 ${bpm(a.avg_hr)}`];
  return h(
    'a',
    { class: ['entry', insight && 'has-insight'], href: `#/activity/${a.id}` },
    h('span', { class: 'icon', 'aria-hidden': 'true' }, a.kind === 'run' ? '跑' : a.kind === 'strength' ? '重' : { walking: '走', hiking: '山', cycling: '車', indoor_cycling: '車' }[a.type] ?? '其'),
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
      a.pairing && a.pairing.status !== 'unmatched' && pairingPill(a.pairing),
      a.pairing?.issues.includes('no_snapshot_for_date') &&
        (a.pairing.basis.includes('fit_embedded_workout_only')
          ? h('span', { class: 'pill', title: '沒有 Coach 課前快照，只有 FIT 內嵌（手錶執行）的課表' }, '只有 FIT 課表')
          : h('span', { class: 'pill', title: '這天沒有 Coach 課表快照；不推定為休息日或輕鬆跑' }, '課表未知')),
      ctx.site.details[String(a.id)]?.execution && scorePill(ctx.site.details[String(a.id)].execution),
      !a.type_known && h('span', { class: 'pill warn', title: `Garmin 類型 ${a.type}` }, '類型未知'),
      a.race && h('span', { class: 'pill warn' }, '比賽')
    )
  );
}
