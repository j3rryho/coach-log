import { h } from '../dom.js';
import { span, pace, stamp } from '../format.js';

const CAPTURE = {
  mcp_result_file: 'MCP 回應原檔',
  transcribed: 'MCP 回應轉存',
  synthetic: '示範資料（合成）',
  sync_raw: '網頁同步：Garmin 原始回應',
  sync_converted: '網頁同步：由原始回應轉換',
};

export function captureLabel(capture) {
  return CAPTURE[capture] ?? capture;
}

export function formatArgs(args) {
  return Object.entries(args)
    .map(([k, v]) => `${k}=${Array.isArray(v) ? v.join('|') : v}`)
    .join(', ');
}

/** "來源：tool(args) · 10/5 12:10 · sha256 …" for deterministic data. */
const COMPASS = { n: '北', nne: '北北東', ne: '東北', ene: '東北東', e: '東', ese: '東南東', se: '東南', sse: '南南東',
  s: '南', ssw: '南南西', sw: '西南', wsw: '西南西', w: '西', wnw: '西北西', nw: '西北', nnw: '北北西' };

/** Temperature, humidity, dew point and wind together, as Garmin's station reported them. */
export function weatherText(w) {
  const parts = [];
  if (w.temp_c != null) parts.push(`${w.temp_c}°C`);
  if (w.humidity != null) parts.push(`濕度 ${w.humidity}%`);
  if (w.dew_point_c != null) parts.push(`露點 ${w.dew_point_c}°C`);
  if (w.wind_kmh != null) parts.push(`${COMPASS[(w.wind_from ?? '').toLowerCase()] ?? ''}風 ${w.wind_kmh} km/h`);
  return parts.join(' · ');
}

/** Where the numbers came from: collapsed by default so tool calls don't crowd the page. */
export function sourceNote(ctx, refs, label = '來源') {
  const list = [refs].flat().filter(Boolean);
  if (!list.length) return null;
  return h(
    'details',
    { class: 'note source-note' },
    h('summary', {}, `${label}（${list.length} 份原始資料）`),
    list.map((ref, i) => {
      const src = ctx.sources.get(ref);
      return [
        i ? '；' : '',
        src
          ? h(
              'a',
              { href: '#/sources', title: `data/${ctx.site.dataset.kind}/raw/${ref}\nsha256 ${src.sha256}` },
              `${src.tool}(${formatArgs(src.args)}) · ${stamp(src.fetched_at)}`
            )
          : ref,
      ];
    })
  );
}

const STEP_KIND = {
  warmup: '熱身',
  interval: '主課',
  rest: '休息',
  recovery: '恢復',
  cooldown: '緩和',
  repeat: '重複',
};

function endText(end) {
  if (!end?.type) return '';
  if (end.type === 'time') return span(end.value);
  if (end.type === 'distance') return `${Math.round(end.value)} m`;
  if (end.type === 'lap.button') return '按 Lap 鍵結束';
  return `${end.type} ${end.value ?? ''}`.trim();
}

export function targetText(target) {
  if (!target) return '不設目標';
  if (target.type === 'hr') return `心率 ${target.low}–${target.high} bpm`;
  if (target.type === 'pace') return `配速 ${pace(target.fast_s_per_km)}–${pace(target.slow_s_per_km)} /km`;
  return '';
}

function shortTarget(target) {
  if (!target) return '';
  if (target.type === 'hr') return `心率 ${target.low}–${target.high}`;
  if (target.type === 'pace') return `${pace(target.fast_s_per_km)}–${pace(target.slow_s_per_km)}/km`;
  return '';
}

function stepWords(step, mainLabel) {
  const name = step.kind === 'interval' || step.kind === 'active' ? mainLabel || STEP_KIND.interval : STEP_KIND[step.kind] ?? step.kind;
  const target = shortTarget(step.target);
  return `${name} ${endText(step.end)}${target ? ` @${target}` : ''}`;
}

/** The whole workout in one line: 「熱身 10 分 → 3 ×（節奏跑 10 分 @4:23–4:44/km ＋ 恢復 3 分）→ 緩和 10 分」. */
export function planSentence(steps, mainLabel) {
  return steps
    .map((step) => step.kind === 'repeat'
      ? `${step.repeat} ×（${(step.steps ?? []).map((s) => stepWords(s, mainLabel)).join(' ＋ ')}）`
      : stepWords(step, mainLabel))
    .join(' → ');
}

function stepSeconds(step) {
  if (step.end?.type === 'time') return step.end.value;
  if (step.end?.type === 'distance') {
    const t = step.target;
    const speed = t?.type === 'pace' ? 2000 / (t.fast_s_per_km + t.slow_s_per_km) : 3;  // m/s at the middle of the target
    return step.end.value / speed;
  }
  return 60;  // lap button: no length known, keep it visible
}

/** The planned workout as a bar (width = planned time), in the same colors as the execution timeline. */
export function planBar(steps) {
  const blocks = [];
  const walk = (list) => list.forEach((step) => {
    if (step.kind === 'repeat') for (let i = 0; i < (step.repeat ?? 1); i++) walk(step.steps ?? []);
    else blocks.push({ kind: step.kind, seconds: stepSeconds(step) });
  });
  walk(steps);
  const total = blocks.reduce((n, b) => n + b.seconds, 0) || 1;
  const cls = (kind) => (kind === 'warmup' || kind === 'cooldown' ? 'plan-support' : kind === 'rest' || kind === 'recovery' ? 'rest' : 'plan-main');
  return h(
    'div',
    { class: 'timeline plan-bar', role: 'img', 'aria-label': '課表結構：寬度是計畫時間' },
    blocks.map((b) => h('div', { class: ['seg', cls(b.kind)], style: `flex:${Math.max(b.seconds, total * 0.012)}` }))
  );
}

/** Coach workout steps (normalized by build.py) as a nested list. */
export function stepList(steps) {
  return h(
    'ol',
    { class: 'steps' },
    steps.map((step) =>
      step.kind === 'repeat'
        ? h(
            'li',
            { class: 'repeat' },
            h('div', { class: 'label' }, `重複 ${step.repeat} 次`),
            stepList(step.steps ?? [])
          )
        : h(
            'li',
            { class: 'step' },
            h('span', { class: 'k' }, STEP_KIND[step.kind] ?? step.kind),
            h('span', { class: 't' }, [endText(step.end), targetText(step.target)].filter(Boolean).join(' · '))
          )
    )
  );
}

/** 「重點」 card: a few sentences build.py wrote from the numbers on the page (no AI). */
export function highlightsCard(items, title = '重點') {
  if (!items?.length) return null;
  return h(
    'section',
    { class: 'section' },
    h('div', { class: 'section-head' }, h('div', { style: 'display:flex;gap:8px;align-items:center' }, h('h2', {}, title), layer('calc'))),
    h('ul', { class: 'card highlights' }, items.map((item) => h('li', { class: item.tone ? `tone-${item.tone}` : null }, item.text)))
  );
}

export function section(title, ...children) {
  return h('section', { class: 'section' }, h('div', { class: 'section-head' }, h('h2', {}, title)), ...children);
}

const LAYERS = {
  raw: ['Garmin 原始資料', '直接來自 MCP 快照，只做單位換算與排序'],
  calc: ['程式計算', 'build.py 由原始資料計算（加總、配速、是否在目標內、配對）'],
  rule: ['規則判斷', 'context_report.py 依規則與資料狀態產生的附加提醒；不修改課表或快照'],
  ai: ['AI 推論', 'Claude Code 預先撰寫；build.py 核對引用的來源與綁定數值，推論本身未經證明'],
  personal: ['個人觀察', '使用者自己記錄（例如 RPE、感受），沒有儀器量測'],
  inbody: ['InBody 原始資料', '直接來自 InBody MCP 快照'],
};

export const PAIRING = {
  confirmed: ['已確認配對', 'ok', 'FIT 內嵌課表的名稱與步驟結構和這天的 Coach 快照一致'],
  candidate: ['候選配對', 'warn', '只有同一天等部分依據；不當作已完成這堂課'],
  unmatched: ['未配對', 'off', ''],
  upcoming: ['尚未進行', '', ''],
};

export const BASIS = {
  same_date: '同一天',
  snapshot_before_start: '快照擷取於跑步前',
  snapshot_after_start: '快照擷取於跑步後',
  fit_workout_name: 'FIT 內嵌課表名稱相同',
  fit_step_structure: 'FIT 步驟結構相同（時長／重複次數）',
  fit_embedded_workout_only: '只有 FIT 內嵌課表',
};

export const ISSUE = {
  no_snapshot_for_date: '這天沒有 Coach 課表快照：課表未知（不代表休息日或輕鬆跑）',
  no_activity_found: '這天沒有找到跑步紀錄',
  no_fit_workout: 'FIT 沒有內嵌課表（不是從課表啟動，或沒有 FIT 快照）',
  fit_name_differs: 'FIT 內嵌課表名稱和 Coach 快照不同',
  fit_steps_differ: 'FIT 步驟和 Coach 快照不一致',
  snapshot_without_steps: 'Coach 快照沒有步驟明細',
  only_post_run_snapshot: '只有跑步後的快照，可能已被 Coach 重排',
  snapshot_already_confirmed: '這份快照已確認配給同一天的另一筆跑步',
};

export function pairingPill(pairing) {
  if (!pairing) return null;
  const [label, tone, title] = PAIRING[pairing.status] ?? [pairing.status, ''];
  return h('span', { class: ['pill', tone], title: title || [...pairing.issues.map((i) => ISSUE[i] ?? i)].join('；') }, label);
}

/** Status, basis and issues of one pairing, in words. */
export function pairingDetail(pairing) {
  return h(
    'div',
    { class: 'pairing' },
    pairingPill(pairing),
    pairing.basis.length > 0 && h('span', {}, `依據：${pairing.basis.map((b) => BASIS[b] ?? b).join('、')}`),
    pairing.issues.length > 0 && h('span', { class: 'muted' }, pairing.issues.map((i) => ISSUE[i] ?? i).join('；')),
    pairing.multiple_runs_that_day && h('span', { class: 'muted' }, '這天有多筆跑步'),
    pairing.uuid_changed && h('span', { class: 'muted' }, '這天的課表 UUID 在不同擷取間改變過')
  );
}

export const INSIGHT_KIND = {
  pre_run: ['課前解說', 'accent', '跑步前依當時的課表快照撰寫'],
  post_run: ['訓後回顧', '', '跑步後依活動資料撰寫'],
  retrospective: ['回溯解說', 'warn', '跑步後才寫的課表解說，不是跑前預測'],
};

export function insightKindPill(kind) {
  const [label, tone, title] = INSIGHT_KIND[kind] ?? [kind, '', ''];
  return h('span', { class: ['pill', tone], title }, label);
}

/** Small tag saying which layer a block comes from: raw data, program output, or AI interpretation. */
export function layer(kind) {
  const [label, title] = LAYERS[kind];
  return h('span', { class: ['pill', 'layer', kind === 'inbody' ? 'raw' : kind], title }, label);
}

export function taggedSection(title, kinds, ...children) {
  return h(
    'section',
    { class: 'section' },
    h('div', { class: 'section-head' }, h('h2', {}, title), h('div', { class: 'tags' }, kinds.map(layer))),
    ...children
  );
}

/** Legend for the data layers, shown where they meet. */
export function layerLegend(kinds = ['raw', 'calc', 'ai']) {
  return h(
    'p',
    { class: 'note', style: 'display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center' },
    kinds.map((k) => h('span', { style: 'display:inline-flex;gap:6px;align-items:center' }, layer(k), LAYERS[k][1]))
  );
}
