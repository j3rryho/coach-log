import { h } from '../dom.js';
import { span, pace, stamp } from '../format.js';

const CAPTURE = {
  mcp_result_file: 'MCP 回應原檔',
  transcribed: 'MCP 回應轉存',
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
export function sourceNote(ctx, refs, label = '來源') {
  const list = [refs].flat().filter(Boolean);
  if (!list.length) return null;
  return h(
    'p',
    { class: 'note' },
    `${label}：`,
    list.map((ref, i) => {
      const src = ctx.sources.get(ref);
      return [
        i ? '；' : '',
        src
          ? h(
              'a',
              { href: '#/sources', title: `data/raw/${ref}\nsha256 ${src.sha256}` },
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

export function section(title, ...children) {
  return h('section', { class: 'section' }, h('div', { class: 'section-head' }, h('h2', {}, title)), ...children);
}
