import { h } from '../dom.js';
import { bpm, clock, dayLabel, garminLabel, km, pace, span, stamp, timeOfDay } from '../format.js';
import { insightKindPill, layer, layerLegend, pairingDetail, sourceNote, taggedSection, targetText } from './common.js';
import { insightTabs, sources } from './insight.js';
import { lapChart } from './chart.js';
import { scoreTimeline } from './score.js';
import { aiButtons } from './ai-actions.js';
import { weatherText } from './common.js';
import { DYNAMICS, gauge } from './glossary.js';

const STEP_NAME = {
  warmup: '熱身',
  interval: '主課',
  active: '主課',
  rest: '休息',
  recovery: '恢復',
  cooldown: '緩和',
};

export function renderActivity(ctx, id) {
  const a = ctx.activities.get(id);
  if (!a) {
    return {
      title: '找不到活動',
      node: h('div', {}, back(), h('h1', {}, '找不到這筆活動'), h('p', { class: 'muted' }, `活動 ${id} 不在目前的資料裡。`)),
    };
  }
  const insight = a.insight ? ctx.insights.get(a.insight) : null;
  const detail = ctx.site.details[String(a.id)] ?? {};
  const analysis = detail.analysis;
  return {
    title: a.name,
    node: h(
      'div',
      {},
      back(),
      header(a, detail),
      stats(a),
      // the answer first (score, then what it means), the evidence after, the bookkeeping last
      detail.execution ? scoreTimeline(detail.execution) : null,
      insight ? insightBlock(ctx, insight) : noInsight(ctx, a, detail),
      insight || analysis?.workout ? layerLegend(['raw', 'calc', 'ai', 'personal']) : null,
      planVsActual(ctx, a, detail),
      analysis?.laps?.length ? lapsBlock(ctx, detail, insight) : null,
      detail.dynamics ? dynamicsBlock(detail.dynamics) : null,
      insight ? coachBlock(ctx, insight) : null,
      pairingBlock(ctx, a),
      sourceNote(ctx, [a.src, detail.summary?.src, detail.weather?.src].filter(Boolean)),
      a.id < 900000000 &&
        h(
          'p',
          { class: 'note' },
          h('a', { href: `https://connect.garmin.com/modern/activity/${a.id}`, target: '_blank', rel: 'noreferrer' }, '在 Garmin Connect 開啟這筆活動 ↗')
        )
    ),
  };
}

/** Running dynamics of this run, each with Garmin's colour gauge and a link to what it means. */
function dynamicsBlock(dyn) {
  const shown = DYNAMICS.filter((m) => m.field && dyn[m.field] != null);
  return taggedSection('跑步動態（Running Dynamics）', ['raw'],
    h('div', { class: 'dyn-grid' }, shown.map((m) => h('div', { class: 'card dyn' },
      h('div', { class: 'dyn-head' }, h('b', {}, m.zh), h('small', {}, m.en),
        h('a', { class: 'dyn-help', href: `#/glossary/${m.key}`, 'aria-label': `${m.zh}是什麼` }, '這是什麼？')),
      h('div', { class: 'dyn-value' }, Number(dyn[m.field]).toFixed(m.digits), h('small', {}, ` ${m.unit}`)),
      m.gauge ? gauge(m.gauge, dyn[m.field], '這次') : null))),
    h('p', { class: 'note' }, '色條是 Garmin 手冊裡和其他跑者比的分級，不是目標；輕鬆跑的步頻、觸地時間本來就和快跑不同。'));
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
      !a.type_known && h('span', { class: 'pill warn' }, `類型未知（Garmin：${a.type}）；不推定為跑步或輕鬆跑`),
      s?.training_effect_label && h('a', { class: 'pill', href: '#/glossary/benefit', title: '主要效益（Primary Benefit）與有氧訓練效果：看名詞解釋' }, `${garminLabel(s.training_effect_label)} ${s.training_effect.toFixed(1)}`),
      s?.training_load && h('span', {}, `訓練負荷（Training Load）${Math.round(s.training_load)}`),
      s?.rpe && h('span', { style: 'display:inline-flex;gap:6px;align-items:center' }, layer('personal'), `自覺強度（RPE）${s.rpe}/10`),
      w && h('span', {}, weatherText(w))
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
          stat('距離', km(a.distance_m, 2), a.distance_m === null ? '未知' : 'km'),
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

function pairingBlock(ctx, a) {
  const p = a.pairing;
  if (!p) return null;
  const snap = p.snapshot_id && ctx.snapshots.get(p.snapshot_id);
  return taggedSection(
    '這筆活動配對的 Coach 課表',
    ['calc'],
    h(
      'div',
      { class: 'card' },
      pairingDetail(p),
      snap
        ? h('p', { class: 'note' }, h('a', { href: `#/plan/${p.date}/${encodeURIComponent(snap.id)}` },
            `Coach 快照：${snap.name ?? '休息'} · 擷取於 ${stamp(snap.captured_at)} →`))
        : h('p', { class: 'note' }, '沒有可配對的 Coach 快照；這天的課表未知。')
    )
  );
}

function coachBlock(ctx, insight) {
  const w = insight.workout;
  // a review written by the in-app button has no Coach workout section; its summary is shown in insightBlock
  if (!w) return null;
  return taggedSection(
    '這堂的 Coach 課表',
    ['raw', 'ai'],
    h(
      'div',
      { class: 'card' },
      h('div', { class: 'eyebrow' }, `Garmin Coach · ${w.plan ?? ''}`),
      h(
        'div',
        { style: 'display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin:4px 0 10px' },
        h('h3', { style: 'font-size:20px' }, w.name),
        w.description && h('span', { class: 'mono muted' }, w.description)
      ),
      h(
        'ol',
        { class: 'steps' },
        w.steps.map((step, i) => h('li', { class: 'step' }, h('span', { class: 'k' }, step.repeat ? `重複 ×${step.repeat}` : `步驟 ${i + 1}`), h('span', { class: 't' }, step.label)))
      ),
      h('p', { class: 'note' }, `課表來源：${w.source_label}${w.source === 'fit_embedded' ? '（手錶實際執行的版本，不是課前 Coach 快照）' : ''}`),
      sources(ctx, insight, w.evidence)
    ),
    h(
      'div',
      { class: 'callout', style: 'margin-top:16px' },
      h('div', { style: 'margin-bottom:6px' }, layer('ai')),
      insight.summary.text,
      sources(ctx, insight, insight.summary.evidence)
    )
  );
}

function stepTarget(target) {
  if (!target) return '不設目標';
  if (target.type === 'pace') return targetText({ type: 'pace', fast_s_per_km: target.fast_s_per_km, slow_s_per_km: target.slow_s_per_km });
  return targetText(target);
}

function actualText(step) {
  const act = step.actual;
  if (!act) return '沒有對應的圈（FIT 沒有這個步驟的紀錄）';
  const parts = [];
  parts.push(act.laps > 1 ? `${act.laps} 段 · 共 ${clock(act.time_s)}` : clock(act.time_s));
  if (act.distance_m) parts.push(`${km(act.distance_m, 2)} km`);
  if (act.pace_s_per_km && act.pace_s_per_km < 1200 && step.kind !== 'rest') {
    parts.push(
      act.laps > 1 && act.lap_pace_fastest !== act.lap_pace_slowest
        ? `平均 ${pace(act.pace_s_per_km)} /km（${pace(act.lap_pace_fastest)}–${pace(act.lap_pace_slowest)}）`
        : `${pace(act.pace_s_per_km)} /km`
    );
  }
  if (act.avg_hr) {
    parts.push(act.laps > 1 ? `心率 ${act.lap_avg_hr_min}–${act.lap_avg_hr_max}（各段平均）` : `心率 ${bpm(act.avg_hr)}`);
  }
  return parts.join(' · ');
}

function checkCell(step) {
  const c = step.check;
  if (!c) return h('span', { class: 'muted' }, '—');
  const total = c.in_range + c.above + c.below;
  const pace = step.planned.target?.type === 'pace';
  const outside = [
    c.above && `${c.above} 段${pace ? '比目標快' : '高於上限'}`,
    c.below && `${c.below} 段${pace ? '比目標慢' : '低於下限'}`,
  ].filter(Boolean);
  return h(
    'span',
    { style: 'display:inline-flex;gap:6px;flex-wrap:wrap;align-items:center' },
    h('span', { class: ['pill', outside.length ? 'warn' : 'ok'] }, outside.length ? '偏離' : '符合'),
    h('span', {}, `${c.in_range}/${total} 段在目標內${outside.length ? `；${outside.join('、')}` : ''}`)
  );
}

function planVsActual(ctx, a, detail) {
  const analysis = detail.analysis;
  if (a.kind !== 'run') return null;
  if (!analysis?.workout) {
    return taggedSection(
      '課表 vs 實際',
      ['calc'],
      h(
        'div',
        { class: 'card' },
        h(
          'p',
          { style: 'margin:0' },
          analysis ? '這筆活動不是從 Coach 課表啟動（FIT 裡沒有 workout 訊息），無法逐步對照。' : '這筆活動還沒有擷取 FIT 檔，無法逐步對照。'
        ),
        h('p', { class: 'note' }, '只有從手錶課表啟動的活動，FIT 才會內嵌課表步驟並在每一圈標記所屬步驟。')
      )
    );
  }
  const rows = analysis.steps
    .filter((s) => s.kind !== 'repeat')
    .map((step) =>
      h(
        'li',
        {},
        h('span', { class: 'step-name' }, STEP_NAME[step.kind] ?? step.kind, step.planned.repeat ? ` ×${step.planned.repeat}` : ''),
        h(
          'span',
          {},
          h('span', { class: 'lbl' }, '計畫'),
          [step.planned.duration_s ? span(step.planned.duration_s) : '', stepTarget(step.planned.target)].filter(Boolean).join(' · ')
        ),
        h('span', {}, h('span', { class: 'lbl' }, '實際'), actualText(step)),
        checkCell(step)
      )
    );
  if (analysis.off_plan) {
    rows.push(
      h(
        'li',
        { class: 'off-plan' },
        h('span', { class: 'step-name' }, '課表外'),
        h('span', {}, h('span', { class: 'lbl' }, '計畫'), '—'),
        h('span', {}, h('span', { class: 'lbl' }, '實際'), actualText({ actual: analysis.off_plan })),
        h('span', { class: 'muted' }, '課表結束後')
      )
    );
  }
  return taggedSection(
    '課表 vs 實際',
    ['calc'],
    h(
      'ul',
      { class: 'cmp' },
      h('li', { class: 'head' }, h('span', {}, '步驟'), h('span', {}, '計畫'), h('span', {}, '實際'), h('span', {}, '檢查')),
      rows
    ),
    h(
      'p',
      { class: 'note' },
      `計畫取自 FIT 內嵌的課表「${analysis.workout.name}」；實際值由每圈資料加總。判定以每段平均值是否落在目標範圍內；10 秒衝刺的心率來不及反應，只看配速。`
    ),
    sourceNote(ctx, detail.analysis_src, '計算來源（FIT 檔）')
  );
}

function lapsBlock(ctx, detail, insight) {
  const laps = detail.analysis.laps;
  const hrSteps = (detail.analysis.steps ?? []).filter((s) => s.planned?.target?.type === 'hr');
  const band = hrSteps.length === 1 ? hrSteps[0].planned.target : null;
  const refs = insight?.chart?.reference_lines ?? [];
  return taggedSection(
    '每圈心率',
    ['raw'],
    h('div', { class: 'card' }, lapChart(laps, { band, refs })),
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
          laps.map((lap) => {
            const off = lap.workout_step === null || lap.workout_step === undefined;
            return h(
              'tr',
              { class: off ? 'off-plan' : null },
              h('td', {}, lap.n),
              h('td', {}, clock(lap.time_s)),
              h('td', {}, `${km(lap.distance_m, 2)} km`),
              h('td', {}, lap.pace_s_per_km && lap.pace_s_per_km < 1200 ? pace(lap.pace_s_per_km) : '—'),
              h('td', {}, bpm(lap.avg_hr)),
              h('td', {}, bpm(lap.max_hr)),
              h('td', {}, off ? '課表外' : `步驟 ${lap.workout_step + 1}`)
            );
          })
        )
      )
    ),
    sourceNote(ctx, detail.analysis_src, '圈數來源（FIT 檔）'),
    refs.length > 0 && h('p', { class: 'note' }, '圖上的「個人上限」是個人訓練規則，不是 Garmin 設定；依據見下方 AI 解說。')
  );
}

function insightBlock(ctx, insight) {
  const g = insight.generated;
  return taggedSection(
    'AI 解說',
    ['ai'],
    h('p', { class: 'note', style: 'margin-top:-6px;display:flex;flex-wrap:wrap;gap:6px;align-items:center' },
      insightKindPill(insight.meta.kind), insight.meta.briefing_kind && insightKindPill(insight.meta.briefing_kind),
      `${g.by} · 寫於 ${stamp(insight.meta.written_at)} · ${insight.evidence.length} 筆依據已由 build.py 核對來源與綁定數值`),
    g.update_note && h('p', { class: 'note' }, `更新：${g.update_note}`),
    g.note && h('p', { class: 'note' }, g.note),
    !insight.workout &&
      h('div', { class: 'callout', style: 'margin-bottom:12px' }, insight.summary.text, sources(ctx, insight, insight.summary.evidence)),
    h(
      'p',
      { class: 'note' },
      'AI 可以說明「可能的訓練目的」，但 Garmin 不公開排課理由；凡是推論都會寫明。核對通過只代表引用的數值正確，不代表推論一定對。'
    ),
    insightTabs(ctx, insight),
    h('p', { class: 'note' }, g.method)
  );
}

function noInsight(ctx, a, detail) {
  if (a.kind !== 'run') return null;
  const canWrite = ctx.server && detail.execution;
  return taggedSection(
    'AI 解說',
    ['ai'],
    h(
      'div',
      { class: 'card' },
      h('p', { style: 'margin:0' }, '這筆跑步還沒有 AI 解說。'),
      canWrite
        ? [h('p', { class: 'note' }, '按下面的按鈕，Claude 會根據上面程式算好的數字寫一份練後解說；每個數字和引用都會再核對一次，不一致就不發布。'),
            aiButtons(ctx, { endpoint: 'api/ai/review', body: { activity_id: a.id }, promptQuery: `activity_id=${a.id}` })]
        : h('p', { class: 'note' }, detail.execution
            ? '在本機版或線上版（有 server.py 的網站）可以按按鈕請 Claude 寫一份；示範網站沒有這個功能。'
            : '這次不是從手錶課表啟動，沒有執行分數可以解說。')
    )
  );
}
