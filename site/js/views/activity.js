import { h } from '../dom.js';
import { bpm, clock, dayLabel, garminLabel, km, pace, timeOfDay } from '../format.js';
import { section, sourceNote } from './common.js';
import { insightTabs, sources } from './insight.js';
import { lapChart } from './chart.js';

export function renderActivity(ctx, id) {
  const a = ctx.activities.get(id);
  if (!a) {
    return { title: '找不到活動', node: h('div', {}, back(), h('h1', {}, '找不到這筆活動'), h('p', { class: 'muted' }, `活動 ${id} 不在目前的資料裡。`)) };
  }
  const insight = a.insight ? ctx.insights.get(a.insight) : null;
  const detail = ctx.site.details[String(a.id)] ?? {};
  return {
    title: a.name,
    node: h(
      'div',
      {},
      back(),
      header(a, detail),
      stats(a),
      insight ? coachBlock(ctx, insight) : null,
      detail.laps ? lapsBlock(ctx, detail, insight) : null,
      insight ? insightBlock(ctx, insight) : noInsight(a),
      sourceNote(ctx, [a.src, detail.summary?.src, detail.weather?.src].filter(Boolean)),
      h(
        'p',
        { class: 'note' },
        h('a', { href: `https://connect.garmin.com/modern/activity/${a.id}`, target: '_blank', rel: 'noreferrer' }, '在 Garmin Connect 開啟這筆活動 ↗')
      )
    ),
  };
}

function back() {
  return h('a', { class: 'back', href: '#/' }, '← 訓練日誌');
}

function header(a, detail) {
  const s = detail.summary;
  const w = detail.weather;
  return h(
    'div',
    { class: 'page-head' },
    h('div', { class: 'eyebrow' }, garminLabel(a.type)),
    h('h1', {}, a.name),
    h(
      'div',
      { class: 'sub' },
      h('span', {}, `${dayLabel(a.date)} ${timeOfDay(a.start_local)}`),
      a.race && h('span', { class: 'pill warn' }, '比賽'),
      s?.training_effect_label && h('span', { class: 'pill' }, `${garminLabel(s.training_effect_label)} ${s.training_effect.toFixed(1)}`),
      s?.training_load && h('span', {}, `訓練負荷（Training Load）${Math.round(s.training_load)}`),
      w && h('span', {}, `${w.temp_c}°C · 露點 ${w.dew_point_c}°C · 體感 ${w.feels_like_c}°C`)
    )
  );
}

function stat(label, value, unit) {
  return h('div', { class: 'stat' }, h('div', { class: 'label' }, label), h('div', { class: 'value num' }, value, unit && h('small', {}, unit)));
}

function stats(a) {
  const tiles =
    a.kind === 'run'
      ? [
          stat('距離', km(a.distance_m, 2), 'km'),
          stat('時間', clock(a.duration_s)),
          stat('配速（Pace）', pace(a.pace_s_per_km), '/km'),
          stat('平均心率（Avg HR）', bpm(a.avg_hr), 'bpm'),
          stat('最高心率（Max HR）', bpm(a.max_hr), 'bpm'),
        ]
      : [
          stat('時間', clock(a.duration_s)),
          stat('平均心率（Avg HR）', bpm(a.avg_hr), 'bpm'),
          stat('最高心率（Max HR）', bpm(a.max_hr), 'bpm'),
          stat('熱量', a.calories ? Math.round(a.calories) : '—', 'kcal'),
        ];
  return h('div', { class: 'stats' }, tiles);
}

function coachBlock(ctx, insight) {
  const w = insight.workout;
  return section(
    '這堂的 Coach 課表',
    h(
      'div',
      { class: 'card' },
      h('div', { class: 'eyebrow' }, `Garmin Coach · ${w.plan ?? ''}`),
      h('div', { style: 'display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin:4px 0 10px' },
        h('h3', { style: 'font-size:20px' }, w.name),
        w.description && h('span', { class: 'mono muted' }, w.description)),
      h('ol', { class: 'steps' }, w.steps.map((step, i) => h('li', { class: 'step' }, h('span', { class: 'k' }, `步驟 ${i + 1}`), h('span', { class: 't' }, step.label)))),
      h('p', { class: 'note' }, `課表來源：${w.source_label}`),
      sources(ctx, insight, w.evidence)
    ),
    h('div', { class: 'callout', style: 'margin-top:16px' }, insight.summary.text, sources(ctx, insight, insight.summary.evidence))
  );
}

function lapsBlock(ctx, detail, insight) {
  const target = insight?.workout.steps.find((st) => st.target?.type === 'heart_rate')?.target;
  const refs = insight?.chart?.reference_lines ?? [];
  return section(
    '每圈心率',
    h('div', { class: 'card' }, lapChart(detail.laps, { band: target ? { low: target.low, high: target.high } : null, refs })),
    h(
      'div',
      { class: 'table-wrap', style: 'margin-top:12px' },
      h(
        'table',
        {},
        h('thead', {}, h('tr', {}, ['圈', '時間', '距離', '配速', '平均心率', '最高心率', '課表'].map((t) => h('th', { scope: 'col' }, t)))),
        h(
          'tbody',
          {},
          detail.laps.map((lap) => {
            const off = lap.workout_step === null || lap.workout_step === undefined;
            return h(
              'tr',
              { class: off ? 'off-plan' : null },
              h('td', {}, lap.n),
              h('td', {}, clock(lap.time_s)),
              h('td', {}, `${km(lap.distance_m, 2)} km`),
              h('td', {}, pace(lap.pace_s_per_km)),
              h('td', {}, bpm(lap.avg_hr)),
              h('td', {}, bpm(lap.max_hr)),
              h('td', {}, off ? '課表外' : `步驟 ${lap.workout_step + 1}`)
            );
          })
        )
      )
    ),
    sourceNote(ctx, detail.laps_src, '圈數來源（FIT 檔）'),
    refs.length > 0 && h('p', { class: 'note' }, '「個人上限」是個人訓練規則，不是 Garmin 設定；依據見下方 AI 解說。')
  );
}

function insightBlock(ctx, insight) {
  const g = insight.generated;
  return section(
    'AI 解說',
    h('p', { class: 'note', style: 'margin-top:-6px' }, `${g.by} · ${g.at.replace('T', ' ')} · ${insight.evidence.length} 筆依據都已比對原始快照`),
    g.note && h('p', { class: 'note' }, g.note),
    insightTabs(ctx, insight),
    h('p', { class: 'note' }, g.method)
  );
}

function noInsight(a) {
  if (a.kind !== 'run') return null;
  return section(
    'AI 解說',
    h(
      'div',
      { class: 'card' },
      h('p', { style: 'margin:0' }, '這筆活動還沒有 AI 解說。'),
      h('p', { class: 'note' }, '解說是在本機用 Claude Code ＋ Garmin MCP 產生、經 build.py 比對後才會出現在這裡；流程見專案的 README。')
    )
  );
}
