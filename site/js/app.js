import { h, clear } from './dom.js';
import { stamp } from './format.js';
import { renderHome } from './views/home.js';
import { renderActivity } from './views/activity.js';
import { renderPlanDay } from './views/plan.js';
import { renderSources } from './views/sources.js';
import { renderBody } from './views/body.js';

const SCHEMA_VERSION = 2;
const app = document.getElementById('app');

async function loadSite() {
  const response = await fetch('data/site.json', { cache: 'no-cache' });
  if (!response.ok) throw new Error(`data/site.json：HTTP ${response.status}`);
  const site = await response.json();
  if (site.schema_version !== SCHEMA_VERSION) {
    throw new Error(`data/site.json 的 schema_version 是 ${site.schema_version}，這個版本的網站只認得 ${SCHEMA_VERSION}`);
  }
  return site;
}

/** Lookup tables shared by every view. */
function indexSite(site) {
  return {
    site,
    activities: new Map(site.activities.map((a) => [String(a.id), a])),
    insights: new Map(site.insights.map((i) => [i.id, i])),
    sources: new Map(site.sources.map((s) => [s.ref, s])),
    planDays: new Map((site.plan?.days ?? []).map((d) => [d.date, d])),
  };
}

const ROUTES = {
  '': ['home', (ctx) => renderHome(ctx)],
  activity: ['home', (ctx, id) => renderActivity(ctx, id)],
  plan: ['home', (ctx, date) => renderPlanDay(ctx, date)],
  body: ['body', (ctx) => renderBody(ctx)],
  sources: ['sources', (ctx) => renderSources(ctx)],
};

function render(ctx) {
  const [page = '', arg] = location.hash.replace(/^#\/?/, '').split('/');
  const [nav, view] = ROUTES[page] ?? ROUTES[''];
  const { title, node } = view(ctx, arg && decodeURIComponent(arg));
  document.title = title ? `${title} · Coach Log` : 'Coach Log';
  for (const link of document.querySelectorAll('[data-nav]')) {
    if (link.dataset.nav === nav) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  clear(app).append(node);
  window.scrollTo(0, 0);
  app.focus({ preventScroll: true });
}

function renderDataset(site) {
  const demo = site.dataset.kind === 'demo';
  const badge = document.getElementById('dataset');
  badge.textContent = demo ? '示範資料' : '真實資料';
  badge.className = `pill ${demo ? 'warn' : 'accent'}`;
  badge.title = site.dataset.label;
  badge.hidden = false;
}

function renderFooter(site) {
  const footer = document.getElementById('footer');
  clear(footer).append(
    h('p', {}, site.dataset.label, site.dataset.latest_capture ? `；最近擷取 ${stamp(site.dataset.latest_capture)}` : ''),
    h(
      'p',
      {},
      `網站資料建置於 ${stamp(site.built_at)} · `,
      h('a', { href: '#/sources' }, `${site.sources.length} 份 MCP 原始快照`),
      ` · 每一句 AI 解說都經過 build.py 比對`
    )
  );
}

loadSite()
  .then((site) => {
    const ctx = indexSite(site);
    renderDataset(site);
    renderFooter(site);
    window.addEventListener('hashchange', () => render(ctx));
    render(ctx);
  })
  .catch((error) => {
    clear(app).append(
      h('div', { class: 'card' }, h('h1', {}, '資料載入失敗'), h('p', { class: 'muted' }, error.message),
        h('p', { class: 'muted' }, '先在專案根目錄執行 python3 build.py（沒有本機真實資料時用 python3 build.py --dataset demo），再用 http 伺服器開啟 site/；不能直接開 file://。'),
        h('button', { class: 'chip', type: 'button', onclick: () => location.reload() }, '重新載入'))
    );
  });
