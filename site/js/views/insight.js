import { h, clear } from '../dom.js';
import { stamp } from '../format.js';
import { captureLabel, formatArgs, insightKindPill, layer } from './common.js';

const VERDICT = {
  ok: ['達成', 'ok'],
  warn: ['留意', 'warn'],
  off: ['偏離', 'off'],
  info: ['參考', ''],
};

const FIELD_STATUS = {
  ok: ['完整', 'ok'],
  partial: ['部分', 'warn'],
  inferred: ['推斷', 'warn'],
  unreliable: ['不可靠', 'off'],
  missing: ['缺少', 'off'],
};

const KIND = {
  garmin: 'Garmin 原始',
  inbody: 'InBody 原始',
  computed: '程式計算',
  derived: '程式重算',
  context: '背景資料',
};

function valueText(ev) {
  if (ev.display) return ev.display;
  if (ev.value === null || ev.value === undefined) return '（空值）';
  if (typeof ev.value === 'boolean') return ev.value ? '是' : '否';
  return String(ev.value);
}

function evidenceRow(ctx, insight, ev) {
  const src = ev.kind === 'garmin' || ev.kind === 'inbody' ? ctx.sources.get(ev.snapshot) : null;
  const byId = (id) => insight.evidence.find((e) => e.id === id);
  return h(
    'li',
    { class: 'ev' },
    h('div', { class: 'row' }, h('span', {}, ev.label), h('span', { class: 'value' }, valueText(ev))),
    h(
      'div',
      { class: 'how' },
      h('span', { class: ['pill', 'kind', ev.kind] }, KIND[ev.kind] ?? ev.kind),
      src && h('span', { class: 'mono' }, `${src.tool}(${formatArgs(src.args)}) → ${ev.path}`),
      ev.kind === 'derived' &&
        h('span', { class: 'mono' }, `${ev.calc} ← ${ev.from.map((id) => `${id}=${byId(id)?.value}`).join(', ')}`),
      ev.kind === 'computed' && h('span', { class: 'mono' }, `build.py 分析 activity ${ev.activity_id} → ${ev.path}`),
      ev.kind === 'context' && h('span', {}, ev.source)
    ),
    src &&
      h(
        'div',
        { class: 'src' },
        `data/${ctx.site.dataset.kind}/raw/${ev.snapshot} · ${stamp(src.fetched_at)} · ${captureLabel(src.capture)} · sha256 ${src.sha256.slice(0, 12)}`
      )
  );
}

/** "依據 ×n" toggle revealing exactly which data a statement rests on. */
export function sources(ctx, insight, ids) {
  const holder = h('div');
  let open = false;
  const button = h('button', { class: 'ev-toggle', type: 'button', 'aria-expanded': 'false' });
  const draw = () => {
    button.textContent = open ? '收起依據' : `依據 ×${ids.length}`;
    button.setAttribute('aria-expanded', String(open));
    clear(holder);
    if (!open) return;
    holder.append(
      h(
        'ul',
        { class: 'ev-list' },
        ids.map((id) => {
          const ev = insight.evidence.find((e) => e.id === id);
          return ev ? evidenceRow(ctx, insight, ev) : h('li', { class: 'ev' }, `找不到依據 ${id}`);
        })
      )
    );
  };
  button.addEventListener('click', () => {
    open = !open;
    draw();
  });
  draw();
  return h('div', {}, button, holder);
}

export function claims(ctx, insight, list) {
  return h(
    'ul',
    { class: 'claims' },
    list.map((claim) => h('li', {}, h('p', {}, claim.text), sources(ctx, insight, claim.evidence)))
  );
}

const ALL_TABS = [
  ['review', '訓後回顧', reviewPanel],
  ['briefing', '課表解說', briefingPanel],
  ['fields', '欄位檢查', fieldsPanel],
];

function briefingPanel(ctx, insight) {
  const retro = insight.meta?.briefing_kind === 'retrospective';
  return h(
    'div',
    {},
    retro &&
      h('p', { class: 'note', style: 'margin-top:0' }, insightKindPill('retrospective'),
        ' 這份課表解說寫於跑步之後，引用的是當時的課表資料，但不是跑前預測。'),
    claims(ctx, insight, insight.briefing.points)
  );
}

function reviewPanel(ctx, insight) {
  const { review } = insight;
  return h(
    'div',
    {},
    review.metrics?.length > 0 && h(
      'ul',
      { class: 'metrics' },
      review.metrics.map((m) => {
        const [label, tone] = VERDICT[m.verdict] ?? [m.verdict, ''];
        return h(
          'li',
          { class: 'metric' },
          h('div', { class: 'top' }, h('span', {}, m.label), h('span', { class: ['pill', tone] }, label)),
          h('dl', {}, h('dt', {}, '計畫'), h('dd', {}, m.planned), h('dt', {}, '實際'), h('dd', { class: 'actual' }, m.actual)),
          sources(ctx, insight, m.evidence)
        );
      })
    ),
    h('h3', { class: 'subhead' }, '觀察'),
    claims(ctx, insight, review.points),
    review.next?.length > 0 && h('h3', { class: 'subhead' }, '下次'),
    review.next?.length > 0 && claims(ctx, insight, review.next)
  );
}

function fieldsPanel(ctx, insight) {
  return h(
    'div',
    {},
    h('p', { class: 'note', style: 'margin-top:0' }, 'Garmin Coach 課表的可讀性與欄位完整性，用這堂課實際檢查的結果。'),
    h(
      'ul',
      { class: 'claims' },
      insight.field_check.map((f) => {
        const [label, tone] = FIELD_STATUS[f.status] ?? [f.status, ''];
        return h(
          'li',
          { class: 'field' },
          h('div', { class: 'top' }, h('span', {}, f.field), h('span', { class: ['pill', tone] }, label)),
          h('p', {}, f.note),
          sources(ctx, insight, f.evidence)
        );
      })
    )
  );
}

/** Briefing / review / field-check tabs for one insight. */
export function insightTabs(ctx, insight) {
  // an in-app AI review has only the review section; show the tabs that have content
  const present = { review: insight.review, briefing: insight.briefing, fields: insight.field_check };
  const TABS = ALL_TABS.filter(([value]) => present[value]);
  let active = TABS[0][0];
  const tablist = h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'AI 解說' });
  const panel = h('div', { class: 'tabpanel', role: 'tabpanel', tabindex: '0' });
  const select = (value, focus) => {
    active = value;
    draw();
    if (focus) tablist.querySelector('[aria-selected="true"]')?.focus();
  };
  const draw = () => {
    clear(tablist).append(
      ...TABS.map(([value, label]) =>
        h(
          'button',
          {
            class: 'tab',
            id: `tab-${insight.id}-${value}`,
            type: 'button',
            role: 'tab',
            'aria-selected': String(active === value),
            tabindex: active === value ? '0' : '-1',
            onclick: () => select(value, false),
          },
          label
        )
      )
    );
    panel.setAttribute('aria-labelledby', `tab-${insight.id}-${active}`);
    const [, , renderPanel] = TABS.find(([value]) => value === active);
    clear(panel).append(renderPanel(ctx, insight));
  };
  // arrow keys move between tabs (WAI-ARIA tabs pattern)
  tablist.addEventListener('keydown', (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const i = TABS.findIndex(([value]) => value === active);
    select(TABS[(i + step + TABS.length) % TABS.length][0], true);
  });
  draw();
  return h('div', {}, tablist, panel);
}

/** A pre-run (or retrospective) briefing bound to one Coach workout snapshot. */
export function snapshotInsightBlock(ctx, insight, current) {
  const g = insight.meta;
  const bound = ctx.snapshots.get(g.subject.snapshot_id);
  const w = insight.workout;
  return h(
    'div',
    {},
    h(
      'p',
      { class: 'note', style: 'margin-top:-6px;display:flex;flex-wrap:wrap;gap:6px;align-items:center' },
      insightKindPill(g.kind),
      layer('ai'),
      `${insight.generated.by} · 寫於 ${stamp(g.written_at)} · 資料截至 ${stamp(g.data_as_of)} · ${insight.evidence.length} 筆依據已核對來源與綁定數值`
    ),
    current && bound && current.id !== bound.id &&
      h('div', { class: 'alert', role: 'note' },
        `這份解說綁定 ${stamp(bound.captured_at)} 擷取的版本（UUID ${bound.garmin_uuid?.slice(0, 8)}…），`,
        current.garmin_uuid !== bound.garmin_uuid
          ? `目前顯示的 ${stamp(current.captured_at)} 版本 UUID 不同，內容可能已被 Coach 重排；解說只適用於舊版本。`
          : `與目前顯示的 ${stamp(current.captured_at)} 版本 UUID 相同。`),
    insight.generated.note && h('p', { class: 'note' }, insight.generated.note),
    h('div', { class: 'callout' }, insight.summary.text, sources(ctx, insight, insight.summary.evidence)),
    w?.steps?.length > 0 &&
      h('div', { style: 'margin-top:14px' },
        h('h3', { class: 'subhead' }, '課表（AI 整理的文字，數值已核對）'),
        h('ol', { class: 'steps' }, w.steps.map((step, i) => h('li', { class: 'step' }, h('span', { class: 'k' }, step.repeat ? `重複 ×${step.repeat}` : `步驟 ${i + 1}`), h('div', { class: 't' }, step.label, sources(ctx, insight, step.evidence)))))),
    h('h3', { class: 'subhead' }, '目的與解讀'),
    claims(ctx, insight, insight.briefing.points),
    insight.segments?.length > 0 &&
      h('div', {},
        h('h3', { class: 'subhead' }, '段落解讀'),
        h('ul', { class: 'segments' }, insight.segments.map((seg) =>
          h('li', {}, h('span', { class: 'seg-label' }, seg.label), h('div', {}, h('p', { style: 'margin:0' }, seg.text), sources(ctx, insight, seg.evidence)))))),
    insight.limits?.length > 0 && h('div', {}, h('h3', { class: 'subhead' }, '限制'), claims(ctx, insight, insight.limits)),
    h('p', { class: 'note' }, insight.generated.method)
  );
}
