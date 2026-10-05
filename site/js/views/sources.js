import { h } from '../dom.js';
import { stamp } from '../format.js';
import { captureLabel, formatArgs } from './common.js';

export function renderSources(ctx) {
  const rows = [...ctx.site.sources].sort((a, b) => a.ref.localeCompare(b.ref));
  return {
    title: '資料來源',
    node: h(
      'div',
      {},
      h('div', { class: 'page-head' }, h('div', { class: 'eyebrow' }, 'Provenance'), h('h1', {}, '資料來源')),
      h(
        'div',
        { class: 'card', style: 'margin-top:16px' },
        h('p', { style: 'margin-top:0' }, `網站上的每個數字都來自下面這些 MCP 原始回應（Garmin、InBody）。它們存在 data/${ctx.site.dataset.kind}/raw/；網站只拿到 build.py 驗證過、整理好的 site.json。`),
        h(
          'ul',
          { style: 'margin:0;padding-left:20px;color:var(--ink-2);font-size:14px' },
          h('li', {}, 'MCP 回應原檔：回應太大，Claude Code 直接存檔，逐位元組保留。'),
          h('li', {}, 'MCP 回應轉存：回應直接回到 Claude Code，由它原樣寫成檔案。'),
          h('li', {}, '示範資料（synthetic）：scripts/make_demo.py 產生的合成資料，不是真實紀錄。'),
          h('li', {}, 'sha256 記在 manifest.json；build.py 每次建置都重算，對不上就停止。')
        )
      ),
      h(
        'div',
        { class: 'table-wrap sources', style: 'margin-top:16px' },
        h(
          'table',
          {},
          h('thead', {}, h('tr', {}, ['檔案', '工具與參數', '擷取', '方式', 'sha256'].map((t) => h('th', { scope: 'col' }, t)))),
          h(
            'tbody',
            {},
            rows.map((src) =>
              h(
                'tr',
                {},
                h('td', { class: 'mono' }, src.ref),
                h('td', { class: 'mono' }, `${src.tool}(${formatArgs(src.args)})`, h('div', { class: 'muted' }, src.mcp_server ?? '')),
                h('td', { style: 'white-space:nowrap' }, stamp(src.fetched_at)),
                h('td', { style: 'white-space:nowrap' }, captureLabel(src.capture)),
                h('td', { class: 'hash' }, src.sha256)
              )
            )
          )
        )
      ),
      h('p', { class: 'note' }, `MCP server：${[...new Set(rows.map((r) => r.mcp_server))].join('、') || '—'}`)
    ),
  };
}
