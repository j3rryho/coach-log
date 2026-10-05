import { h } from '../dom.js';
import { dayLabel, stamp } from '../format.js';
import { layer, sourceNote, taggedSection } from './common.js';
import { lineChart } from './chart.js';

const UNITS = {
  weight_kg: 'kg',
  percent_body_fat: '%',
  skeletal_muscle_mass_kg: 'kg',
  body_fat_mass_kg: 'kg',
  total_body_water_kg: 'kg',
  bmi: '',
};
const TRENDS = ['weight_kg', 'percent_body_fat', 'skeletal_muscle_mass_kg'];

export function renderBody(ctx) {
  const body = ctx.site.body;
  const headNode = h(
    'div',
    { class: 'page-head' },
    h('div', { class: 'eyebrow' }, 'InBody'),
    h('h1', {}, '身體組成'),
    h('div', { class: 'sub' }, layer('inbody'), layer('calc'))
  );
  if (!body || !body.latest) {
    return {
      title: '身體組成',
      node: h('div', {}, headNode, h('div', { class: 'card', style: 'margin-top:16px' }, h('p', { style: 'margin:0' }, '還沒有 InBody 快照。'),
        h('p', { class: 'note' }, '用 InBody MCP 的 list_scans 擷取後重新執行 build.py。'))),
    };
  }
  const latest = body.latest;
  const spread = body.max_same_day_spread;
  return {
    title: '身體組成',
    node: h(
      'div',
      {},
      headNode,
      h(
        'div',
        { class: 'card', style: 'margin-top:16px' },
        h('p', { style: 'margin:0' }, '身體組成是長期趨勢的補充，不拿來解釋某一次訓練或比賽的表現。'),
        h(
          'p',
          { class: 'note' },
          `同一天連續量測，體脂率最多相差 ${spread.percent_body_fat} 個百分點、骨骼肌量 ${spread.skeletal_muscle_mass_kg} kg（程式計算）；小於這個幅度的變化先當作量測誤差。`
        ),
        body.unavailable_fields.length > 0 &&
          h('p', { class: 'note' }, `機型 ${latest.equipment} 的完整量測裡，${body.unavailable_fields.join('、')} 等欄位都是 0（家用機不量），網站只用摘要欄位。`)
      ),
      taggedSection(
        `最近一次 · ${dayLabel(latest.date)}`,
        ['inbody'],
        h(
          'div',
          { class: 'stats', style: 'grid-template-columns:repeat(auto-fit,minmax(130px,1fr))' },
          Object.entries(body.fields).map(([key, label]) =>
            h('div', { class: 'stat' }, h('div', { class: 'label' }, label), h('div', { class: 'value num' }, latest[key] ?? '—', h('small', {}, UNITS[key])))
          )
        ),
        h('p', { class: 'note' }, `量測時間 ${stamp(latest.datetime)} · 機型 ${latest.equipment}`)
      ),
      taggedSection(
        '趨勢',
        ['calc'],
        h(
          'div',
          { class: 'multiples' },
          TRENDS.map((key) => {
            const points = body.daily.filter((d) => d[key] !== null).map((d) => ({ date: d.date, value: d[key], scans: d.scans }));
            const now = points[points.length - 1];
            return h(
              'div',
              { class: 'card mini' },
              h('h3', {}, body.fields[key]),
              h('div', { class: 'now num' }, now.value.toFixed(1), h('small', {}, UNITS[key])),
              lineChart(points, { unit: UNITS[key] })
            );
          })
        ),
        h('p', { class: 'note' }, '每個點是當天量測的平均（同一天常連量 2–3 次）。')
      ),
      taggedSection(
        '每日數值',
        ['calc'],
        h(
          'div',
          { class: 'table-wrap' },
          h(
            'table',
            {},
            h('thead', {}, h('tr', {}, ['日期', '次數', ...Object.values(body.fields)].map((t) => h('th', { scope: 'col' }, t)))),
            h(
              'tbody',
              {},
              [...body.daily].reverse().map((d) =>
                h('tr', {}, h('td', {}, d.date), h('td', {}, d.scans), Object.keys(body.fields).map((key) => h('td', {}, d[key] !== null ? d[key].toFixed(1) : '—')))
              )
            )
          )
        )
      ),
      sourceNote(ctx, [body.src, body.detail_src].filter(Boolean)),
      body.total_scans_in_account &&
        h('p', { class: 'note' }, `帳號共有 ${body.total_scans_in_account} 筆量測；這裡只擷取最近 ${body.scans.length} 筆（資料最小化）。`)
    ),
  };
}
