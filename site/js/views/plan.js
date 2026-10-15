import { h } from '../dom.js';
import { dayLabel, garminLabel, km, span, stamp, timeOfDay } from '../format.js';
import { insightKindPill, layerLegend, pairingDetail, planBar, planSentence, section, sourceNote, stepList, taggedSection } from './common.js';
import { snapshotInsightBlock } from './insight.js';
import { aiButtons } from './ai-actions.js';

/** One Coach day: the latest (or a chosen) workout snapshot, its briefing, pairing and history. */
export function renderPlanDay(ctx, date, snapshotId) {
  const back = h('a', { class: 'back', href: '#/' }, '← 訓練日誌');
  const history = ctx.snapshotsByDate.get(date) ?? [];
  if (!history.length) {
    return {
      title: '沒有這天的課表',
      node: h('div', {}, back, h('h1', {}, `${dayLabel(date)} 沒有課表快照`),
        h('p', { class: 'muted' }, '課表未知：沒有快照不代表休息日，也不代表輕鬆跑。'),
        h('p', { class: 'note' }, 'Garmin Coach 的 API 只回傳當週；過去的日子要在當天擷取才會留下。')),
    };
  }
  const shown = (snapshotId && ctx.snapshots.get(snapshotId)) || history[history.length - 1];
  const latest = history[history.length - 1];
  const detail = shown.detail;
  const pairings = ctx.pairingsByDate.get(date) ?? [];
  const ids = new Set(history.map((s) => s.id));
  const bound = ctx.site.insights.filter((i) => i.meta.subject.type === 'workout_snapshot' && ids.has(i.meta.subject.snapshot_id));
  const activityInsights = pairings
    .map((p) => p.activity_id && ctx.activities.get(String(p.activity_id)))
    .filter((a) => a?.insight)
    .map((a) => [a, ctx.insights.get(a.insight)]);
  return {
    title: `${shown.name ?? '休息'} · ${dayLabel(date)}`,
    node: h(
      'div',
      {},
      back,
      h(
        'div',
        { class: 'page-head' },
        h('div', { class: 'eyebrow' }, `Garmin Coach · ${shown.plan ?? ''}`),
        h('h1', {}, shown.rest ? '休息日' : shown.name),
        h(
          'div',
          { class: 'sub' },
          h('span', {}, dayLabel(date)),
          h('span', { class: 'mono' }, shown.workout_type ?? '—'),
          h('span', {}, `快照擷取於 ${stamp(shown.captured_at)}`),
          shown.garmin_uuid && h('span', { class: 'mono', title: shown.garmin_uuid }, `UUID ${shown.garmin_uuid.slice(0, 8)}…`),
          shown.id !== latest.id && h('span', { class: 'pill warn' }, '舊版本')
        )
      ),
      layerLegend(['raw', 'calc', 'ai']),
      !shown.rest && workoutBlock(ctx, shown, detail),
      shown.rest && h('div', { class: 'card' }, h('p', { style: 'margin:0' }, `Coach 在這次快照把 ${dayLabel(date)} 排為休息日（${shown.workout_type ?? '無代碼'}）。`)),
      !shown.rest && briefingBlock(ctx, shown, bound, activityInsights, date),
      pairingBlock(ctx, pairings),
      historyBlock(ctx, history, shown, date),
      sourceNote(ctx, Object.keys(shown.sources), '這份快照的原始檔')
    ),
  };
}

function workoutBlock(ctx, snap, detail) {
  if (!detail) {
    return taggedSection('課表步驟', ['raw'], h('div', { class: 'card' },
      h('p', { style: 'margin:0' }, '這份快照沒有步驟明細（沒有擷取 get_workout_by_id）。'),
      h('p', { class: 'note' }, '只有課表名稱與預估時間；缺少的欄位保持未知，不自行補值。')));
  }
  const total = detail.planned_total_s;
  return taggedSection(
    '課表步驟',
    ['raw', 'calc'],
    h(
      'div',
      { class: 'stats', style: 'grid-template-columns:repeat(auto-fit,minmax(140px,1fr))' },
      stat('Garmin 預估時間', span(snap.estimated_duration_s)),
      stat('步驟加總（程式計算）', total === null ? '無法計算' : span(total)),
      stat('預估訓練效果', `${detail.estimated_training_effect ?? '—'}`, garminLabel(detail.training_effect_label)),
      detail.description && stat('Coach 摘要', detail.description)
    ),
    total !== null && snap.estimated_duration_s && Math.abs(total - snap.estimated_duration_s) >= 1 &&
      h('p', { class: 'note' }, `步驟加總與 Garmin 預估差 ${span(Math.abs(total - snap.estimated_duration_s))}；原因未驗證，兩個數字照實顯示。`),
    h('div', { class: 'card' },
      h('p', { class: 'plan-sentence', style: 'margin-top:0' }, planSentence(detail.steps, detail.main_label)),
      planBar(detail.steps),
      stepList(detail.steps)),
    h('p', { class: 'note' }, '這是跑步前擷取的 Coach 課表快照，和活動 FIT 檔內嵌的「手錶實際執行版本」分開保存。配速目標依速度排序並由 m/s 換算成 /km；重複段保留巢狀結構。'),
    sourceNote(ctx, detail.src, '步驟來源')
  );
}

function briefingBlock(ctx, snap, bound, activityInsights, date) {
  const children = [];
  // one briefing on show: the newest for this exact snapshot (else the newest for an older version of
  // the day); briefings for other versions stay one click away, since Coach rewrites the day's workout
  const ordered = [...bound].sort((a, b) =>
    (b.meta.subject.snapshot_id === snap.id) - (a.meta.subject.snapshot_id === snap.id) || b.meta.written_at.localeCompare(a.meta.written_at));
  const card = (insight) => h('div', { class: 'card', style: 'margin-bottom:12px' }, snapshotInsightBlock(ctx, insight, snap));
  if (ordered.length) children.push(card(ordered[0]));
  if (ordered.length > 1) {
    children.push(h('details', { class: 'how', style: 'margin-bottom:12px' },
      h('summary', {}, `較早版本的課前解說（${ordered.length - 1} 份）：Coach 後來改過這天的課表`),
      ordered.slice(1).map(card)));
  }
  for (const [a, insight] of activityInsights) {
    if (!insight.briefing) continue;
    children.push(
      h('div', { class: 'card', style: 'margin-bottom:12px' },
        h('p', { style: 'margin:0;display:flex;gap:8px;flex-wrap:wrap;align-items:center' }, insightKindPill(insight.meta.briefing_kind),
          `${a.name} 的課表解說寫於 ${stamp(insight.meta.written_at)}（跑步 ${timeOfDay(a.start_local)} 開始之後）。`),
        h('p', { class: 'note' }, h('a', { href: `#/activity/${a.id}` }, '到活動頁看課表解說與訓後回顧 →')))
    );
  }
  if (!children.length) {
    const past = date < ctx.today;
    const canWrite = ctx.server && snap.detail && !snap.rest;
    const reason = !snap.detail
      ? '這份快照沒有步驟明細，無法產生。'
      : canWrite
        ? (past
            ? '這堂課已經過去：現在產生的會標成「回溯」，不是課前預測。'
            : '按下面的按鈕，Claude 會根據這份 Coach 課表快照寫課前解說；每個數字都要和快照一致才會發布。')
        : past
          ? '這堂課跑步前沒有產生解說；事後補寫只能算回溯解說，不會標成課前。'
          : '在本機版或線上版（有 server.py 的網站）可以按按鈕請 Claude 寫一份；示範網站沒有這個功能。';
    children.push(h('div', { class: 'card' }, h('p', { style: 'margin:0' }, '這堂課還沒有課前 AI 解說。'), h('p', { class: 'note' }, reason),
      canWrite && aiButtons(ctx, { endpoint: 'api/ai/preview', body: { snapshot_id: snap.id }, promptQuery: `snapshot_id=${encodeURIComponent(snap.id)}`,
        label: past ? '產生回溯解說（Claude API）' : '產生課前 AI 解說（Claude API）' })));
  }
  return section('課前 AI 解說', ...children);
}

const PAIR_STATUS_NOTE = {
  confirmed: '已確認：FIT 內嵌課表與這天的 Coach 快照名稱、步驟結構一致。',
  candidate: '候選：只有同一天等部分依據，不當作已完成這堂課。',
  unmatched: '未配對。',
  upcoming: '還沒到，或還沒有跑步紀錄。',
};

function pairingBlock(ctx, pairings) {
  if (!pairings.length) return null;
  return taggedSection(
    '課表 ↔ 活動配對',
    ['calc'],
    h(
      'ul',
      { class: 'status-list' },
      pairings.map((p) => {
        const a = p.activity_id && ctx.activities.get(String(p.activity_id));
        return h(
          'li',
          {},
          h('div', { class: 'top' },
            a ? h('a', { href: `#/activity/${a.id}` }, `${timeOfDay(a.start_local)} ${a.name}`) : h('span', {}, '沒有對應的跑步'),
            a && h('span', { class: 'muted', style: 'font-weight:400' }, `${km(a.distance_m, 2)} km`)),
          pairingDetail(p),
          h('p', {}, PAIR_STATUS_NOTE[p.status] ?? '')
        );
      })
    ),
    h('p', { class: 'note' }, '日期相同只能形成候選；Garmin 的 completed 欄位在跑完後仍可能是 false，所以不拿來判斷。')
  );
}

function historyBlock(ctx, history, shown, date) {
  if (history.length < 2) return null;
  return taggedSection(
    `這天的課表快照（${history.length} 份）`,
    ['raw'],
    h(
      'div',
      { class: 'table-wrap history' },
      h(
        'table',
        {},
        h('thead', {}, h('tr', {}, ['擷取', '課表', 'UUID', '步驟明細', ''].map((t) => h('th', { scope: 'col' }, t)))),
        h(
          'tbody',
          {},
          history.map((s) =>
            h(
              'tr',
              {},
              h('td', { class: s.id === shown.id ? 'current' : null }, stamp(s.captured_at)),
              h('td', {}, s.rest ? '休息' : s.name ?? '—'),
              h('td', { class: 'mono', title: s.garmin_uuid ?? '' }, s.garmin_uuid ? `${s.garmin_uuid.slice(0, 8)}…` : '—'),
              h('td', {}, { ok: '有', rest: '—', missing: '沒有擷取', no_steps: '沒有步驟' }[s.detail_status] ?? s.detail_status),
              h('td', {}, s.id === shown.id ? '目前顯示' : h('a', { href: `#/plan/${date}/${encodeURIComponent(s.id)}` }, '看這一版'))
            )
          )
        )
      )
    ),
    h('p', { class: 'note' }, 'Coach 每天凌晨、以及跑完之後會重排並換 UUID；每次擷取都保留，不用新版本覆蓋舊版本。')
  );
}

function stat(label, value, unit) {
  return h('div', { class: 'stat' }, h('div', { class: 'label' }, label), h('div', { class: 'value num' }, value, unit && h('small', {}, unit)));
}
