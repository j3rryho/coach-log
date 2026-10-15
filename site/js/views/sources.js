import { h } from '../dom.js';
import { stamp } from '../format.js';
import { captureLabel, formatArgs, section, taggedSection } from './common.js';

const SOURCE_STATUS = {
  ok: ['可用', 'ok'],
  stale: ['過期', 'warn'],
  partial: ['不完整', 'warn'],
  missing: ['沒有資料', 'off'],
};
const RULE_STATUS = {
  triggered: ['觸發', 'warn'],
  clear: ['未觸發', 'ok'],
  disabled: ['停用', 'off'],
};
const SOURCE_KIND = { observation: '個人實測觀察', principle: '原理', ported: '移植自 training-advisor' };
const AUDIENCE = {
  runner: ['跑者提醒', '也顯示在首頁'],
  system: ['系統說明', '說明網站怎麼讀資料，只列在這頁'],
};

const LIMITS = [
  'AI 解說是預先產生並存檔的快照（網站按鈕呼叫 Claude API，或用 Claude Code ＋ MCP 寫），網站沒有站內聊天；看頁面不會呼叫模型。',
  'build.py 核對的是：引用的原始值、程式計算值、白名單算式與綁定欄位。它不證明自然語言推論正確，也不代表規則有科學或醫療上的效力。',
  'Garmin Coach API 只回傳當週課表；沒在當天擷取的日子，課表永久缺失（網站顯示「課表未知」，不推定為休息或輕鬆跑）。',
  'Coach 每天凌晨與跑完後會重排並換 UUID；completed 欄位跑完仍可能是 false，不用來判斷是否完成。',
  'Garmin 不公開排課理由；AI 只能說明「可能的訓練目的」，並標明是推論。',
  '只有從手錶課表啟動的活動，FIT 才有內嵌課表與每圈的步驟標記，才能逐步對照。',
  '天氣是 Garmin 記錄的活動當下測站資料（溫度、濕度、露點、風速風向），沒有預報；不分級，也不推估天氣對配速的影響。',
  'InBody 沒有量測條件資料（空腹、時段、運動後），且部分欄位全為 0；只作長期背景，不用來解釋單次訓練表現。',
];

export function renderSources(ctx) {
  const rows = [...ctx.site.sources].sort((a, b) => a.ref.localeCompare(b.ref));
  return {
    title: '來源與限制',
    node: h(
      'div',
      {},
      h('div', { class: 'page-head' }, h('div', { class: 'eyebrow' }, 'Provenance'), h('h1', {}, '來源與限制')),
      statusBlock(ctx),
      rulesBlock(ctx),
      section('已知限制', h('ul', { class: 'card', style: 'margin:0;padding:14px 14px 14px 34px;font-size:14px;color:var(--ink-2)' }, LIMITS.map((t) => h('li', {}, t)))),
      section('原始快照'),
      h(
        'div',
        { class: 'card', style: 'margin-top:0' },
        h('p', { style: 'margin-top:0' }, `網站上的每個原始數字都來自下面這些 MCP 原始回應（Garmin、InBody）。它們存在 data/${ctx.site.dataset.kind}/raw/；網站只拿到 build.py 驗證過、整理好的 site.json。`),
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

function statusBlock(ctx) {
  const report = ctx.site.context;
  return taggedSection(
    '資料狀態',
    ['rule'],
    h('p', { class: 'note', style: 'margin-top:-6px' }, `基準時間 ${stamp(report.as_of)}（Asia/Taipei）。狀態看的是必要欄位、涵蓋日期與用途，不只看檔案在不在。`),
    h(
      'ul',
      { class: 'status-list' },
      report.sources.map((src) => {
        const [label, tone] = SOURCE_STATUS[src.status] ?? [src.status, ''];
        return h(
          'li',
          {},
          h('div', { class: 'top' }, h('span', {}, src.label), h('span', { class: ['pill', tone] }, label), src.as_of && h('span', { class: 'meta' }, `資料時間 ${src.as_of.length > 10 ? stamp(src.as_of) : src.as_of}`)),
          h('p', {}, src.reason),
          src.checks.length > 0 && h('p', { class: 'meta' }, src.checks.join(' · '))
        );
      })
    )
  );
}

function rulesBlock(ctx) {
  const report = ctx.site.context;
  return taggedSection(
    '情境提醒規則',
    ['rule'],
    h('p', { class: 'note', style: 'margin-top:-6px' }, report.note,
      ' 「跑者提醒」也顯示在首頁；「系統說明」解釋網站怎麼讀資料（例如課表編號變更、缺課表快照），只列在這頁。'),
    h(
      'ul',
      { class: 'status-list' },
      report.rules.map((r) => {
        const [label, tone] = RULE_STATUS[r.status] ?? [r.status, ''];
        const [audience, audienceTitle] = AUDIENCE[r.audience] ?? AUDIENCE.runner;
        return h(
          'li',
          {},
          h('div', { class: 'top' }, h('span', { class: 'mono' }, `${r.id} v${r.version}`), h('span', {}, r.title), h('span', { class: ['pill', tone] }, label), h('span', { class: 'pill', title: audienceTitle }, audience)),
          r.reason && h('p', {}, `停用原因：${r.reason}`),
          r.alerts.map((a) => h('div', { class: ['alert', a.level === 'info' && 'info'] }, a.text)),
          h('p', { class: 'meta' }, `來源（${SOURCE_KIND[r.source.kind] ?? r.source.kind}）：${r.source.text}${r.source.ported_from ? `（${r.source.ported_from}）` : ''}`),
          h('p', { class: 'meta' }, `限制：${r.limits} · 需要：${Object.entries(r.requires).map(([k, v]) => `${k}=${v.join('/')}`).join('、')} · 審閱 ${r.reviewed}`)
        );
      })
    )
  );
}
