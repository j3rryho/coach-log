import { h, clear } from '../dom.js';
import { stamp } from '../format.js';
import { captureLabel, formatArgs } from './common.js';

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
  context: '個人背景',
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

function claims(ctx, insight, list) {
  return h(
    'ul',
    { class: 'claims' },
    list.map((claim) => h('li', {}, h('p', {}, claim.text), sources(ctx, insight, claim.evidence)))
  );
}

const TABS = [
  ['review', '訓後回顧', reviewPanel],
  ['briefing', '課表解說', (ctx, insight) => claims(ctx, insight, insight.briefing.points)],
  ['fields', '欄位檢查', fieldsPanel],
];

function reviewPanel(ctx, insight) {
  const { review } = insight;
  return h(
    'div',
    {},
    h(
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
    h('h3', { class: 'subhead' }, '下次'),
    claims(ctx, insight, review.next)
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
  let active = 'review';
  const tablist = h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'AI 解說' });
  const panel = h('div', { class: 'tabpanel', role: 'tabpanel' });
  const draw = () => {
    clear(tablist).append(
      ...TABS.map(([value, label]) =>
        h(
          'button',
          {
            class: 'tab',
            type: 'button',
            role: 'tab',
            'aria-selected': String(active === value),
            onclick: () => {
              active = value;
              draw();
            },
          },
          label
        )
      )
    );
    const [, , renderPanel] = TABS.find(([value]) => value === active);
    clear(panel).append(renderPanel(ctx, insight));
  };
  draw();
  return h('div', {}, tablist, panel);
}
