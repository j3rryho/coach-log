import { h } from '../dom.js';
import { dayLabel, garminLabel, km, span, stamp } from '../format.js';
import { section, sourceNote, stepList } from './common.js';

export function renderPlanDay(ctx, date) {
  const day = ctx.planDays.get(date);
  const back = h('a', { class: 'back', href: '#/' }, '← 訓練日誌');
  if (!day) {
    return {
      title: '沒有這天的課表',
      node: h('div', {}, back, h('h1', {}, `${date} 不在課表快照裡`),
        h('p', { class: 'muted' }, 'Garmin Coach 的 API 只回傳當週課表；過去的日子要在當天擷取才會留下。')),
    };
  }
  const detail = day.detail;
  const done = ctx.site.activities.filter((a) => a.date === date && a.kind === 'run');
  return {
    title: `${day.name ?? '休息'} · ${dayLabel(date)}`,
    node: h(
      'div',
      {},
      back,
      h(
        'div',
        { class: 'page-head' },
        h('div', { class: 'eyebrow' }, `Garmin Coach · ${ctx.site.plan.name}`),
        h('h1', {}, day.rest ? '休息日' : day.name),
        h(
          'div',
          { class: 'sub' },
          h('span', {}, dayLabel(date)),
          day.completed ? h('span', { class: 'pill ok' }, 'Coach 標示已完成') : null,
          h('span', { class: 'mono' }, day.workout_type)
        )
      ),
      !day.rest &&
        h(
          'div',
          { class: 'stats', style: 'grid-template-columns:repeat(auto-fit,minmax(140px,1fr))' },
          stat('預估時間', span(day.estimated_duration_s)),
          detail && stat('預估訓練效果', `${detail.estimated_training_effect}`, garminLabel(detail.training_effect_label)),
          detail?.description && stat('Coach 摘要', detail.description)
        ),
      detail &&
        section(
          '課表步驟',
          stepList(detail.steps),
          h('p', { class: 'note' }, '配速目標已依速度排序（Garmin 原始資料的 low 常是快的那端）並由 m/s 換算成 /km。'),
          sourceNote(ctx, detail.src)
        ),
      section(
        'AI 課表解說',
        h(
          'div',
          { class: 'card' },
          h('p', { style: 'margin:0' }, '這堂課還沒有 AI 解說。'),
          h('p', { class: 'note' }, '正式流程會在上課當天早上，用 Claude Code ＋ Garmin MCP 依當天快照產生，經 build.py 比對後發布。')
        )
      ),
      done.length > 0 &&
        section(
          '當天的活動',
          h('div', { class: 'log-items' }, done.map((a) => h('a', { class: 'entry', href: `#/activity/${a.id}` },
            h('span', { class: 'icon' }, '跑'), h('div', {}, h('div', { class: 'title' }, a.name), h('div', { class: 'meta' }, `${km(a.distance_m, 2)} km`)), h('span')))
          )
        ),
      h('p', { class: 'note' }, `課表清單擷取於 ${stamp(ctx.site.plan.captured_at)}；Coach 每天早上會重排，之後的內容可能已不同。`),
      sourceNote(ctx, day.src, '課表清單來源')
    ),
  };
}

function stat(label, value, unit) {
  return h('div', { class: 'stat' }, h('div', { class: 'label' }, label), h('div', { class: 'value num' }, value, unit && h('small', {}, unit)));
}
