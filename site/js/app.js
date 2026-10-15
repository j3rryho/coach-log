import { h, clear } from './dom.js';
import { stamp, todayIso } from './format.js';
import { renderHome } from './views/home.js';
import { renderActivity } from './views/activity.js';
import { renderPlanDay } from './views/plan.js';
import { renderSources } from './views/sources.js';
import { renderGlossary } from './views/glossary.js';
import { renderBody } from './views/body.js';
import { renderTrends } from './views/trends.js';
import { renderSync } from './views/sync.js';
import { status as serverStatus } from './api.js';

const SCHEMA_VERSION = 3;
const THEMES = [['auto', '◐ 自動', '跟系統'], ['light', '☀ 淺色', '淺色'], ['dark', '☾ 深色', '深色']];

/** 自動 → 淺色 → 深色, remembered in this browser when it can be (the page works the same when it cannot). */
function setupTheme() {
  const button = document.getElementById('theme');
  let current = 'auto';
  try {
    const saved = localStorage.getItem('coachlog-theme');
    if (saved === 'light' || saved === 'dark') current = saved;
  } catch {
    // private window or blocked storage: follow the system
  }
  const apply = () => {
    if (current === 'auto') delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = current;
    const [, label, words] = THEMES.find(([key]) => key === current);
    button.textContent = label;
    button.title = `顏色主題：${words}（點一下切換）`;
    button.setAttribute('aria-label', `顏色主題：${words}，點一下切換`);
  };
  button.addEventListener('click', () => {
    current = THEMES[(THEMES.findIndex(([key]) => key === current) + 1) % THEMES.length][0];
    try {
      if (current === 'auto') localStorage.removeItem('coachlog-theme');
      else localStorage.setItem('coachlog-theme', current);
    } catch {
      // not remembered; it still applies now
    }
    apply();
  });
  apply();
  button.hidden = false;
}
setupTheme();

const DATASETS = ['real', 'demo'];
const app = document.getElementById('app');

const LOCAL_HOSTS = ['localhost', '127.0.0.1', '[::1]'];

/** ?data=demo selects the dataset; real and demo are separate files and never mixed.
 *  Otherwise: wherever server.py answers (this computer, or the signed-in Azure copy) opens on the real data;
 *  a static copy elsewhere (Vercel) carries only the demo data, so it opens on that. */
function datasetFor(server) {
  const value = new URLSearchParams(location.search).get('data');
  if (DATASETS.includes(value)) return value;
  return server || LOCAL_HOSTS.includes(location.hostname) ? 'real' : 'demo';
}

export function datasetHref(kind, hash = location.hash) {
  return `${kind === 'real' ? location.pathname : `?data=${kind}`}${hash || '#/'}`;
}

async function loadSite(kind) {
  const response = await fetch(`data/${kind}/site.json`, { cache: 'no-cache' });
  if (!response.ok) {
    const error = new Error(`data/${kind}/site.json：HTTP ${response.status}`);
    error.missing = response.status === 404;
    throw error;
  }
  const site = await response.json();
  if (site.schema_version !== SCHEMA_VERSION) {
    throw new Error(`data/${kind}/site.json 的 schema_version 是 ${site.schema_version}，這個版本的網站只認得 ${SCHEMA_VERSION}；請重新執行 python3 build.py${kind === 'demo' ? ' --dataset demo' : ''}`);
  }
  if (site.dataset.kind !== kind) throw new Error(`data/${kind}/site.json 標示的資料集是 ${site.dataset.kind}，與網址不符`);
  return site;
}

/** Lookup tables shared by every view. */
function indexSite(site) {
  const byDate = (list) => {
    const map = new Map();
    for (const item of list) map.set(item.date, [...(map.get(item.date) ?? []), item]);
    return map;
  };
  return {
    site,
    // the demo is a fixed scenario, so its "today" is its as_of; real data uses today's date in Taipei
    today: site.dataset.kind === 'demo' ? site.as_of.slice(0, 10) : todayIso(),
    activities: new Map(site.activities.map((a) => [String(a.id), a])),
    insights: new Map(site.insights.map((i) => [i.id, i])),
    sources: new Map(site.sources.map((s) => [s.ref, s])),
    snapshots: new Map(site.workout_snapshots.map((s) => [s.id, s])),
    snapshotsByDate: byDate(site.workout_snapshots),
    pairingsByDate: byDate(site.pairings),
    planDays: new Map((site.plan?.days ?? []).filter((d) => d.snapshot_id).map((d) => [d.date, d])),
  };
}

const ROUTES = {
  '': ['home', (ctx) => renderHome(ctx)],
  activity: ['home', (ctx, id) => renderActivity(ctx, id)],
  plan: ['home', (ctx, date, snapshotId) => renderPlanDay(ctx, date, snapshotId)],
  trends: ['trends', (ctx) => renderTrends(ctx)],
  body: ['body', (ctx) => renderBody(ctx)],
  glossary: ['glossary', (ctx, key) => renderGlossary(ctx, key)],
  sources: ['sources', (ctx) => renderSources(ctx)],
  sync: ['sync', (ctx) => renderSync(ctx)],
};

function render(ctx) {
  const [page = '', ...args] = location.hash.replace(/^#\/?/, '').split('/');
  const [nav, view] = ROUTES[page] ?? ROUTES[''];
  const { title, node } = view(ctx, ...args.map((a) => decodeURIComponent(a)));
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
  badge.title = `${site.dataset.label}（點一下切換到${demo ? '真實' : '示範'}資料）`;
  badge.href = datasetHref(demo ? 'real' : 'demo');
  badge.hidden = false;
  window.addEventListener('hashchange', () => (badge.href = datasetHref(demo ? 'real' : 'demo')));
}

function renderFooter(site, share) {
  const footer = document.getElementById('footer');
  clear(footer).append(
    ...(share ? [h('p', {}, `唯讀分享連結，有效到 ${stamp(share.until)}：看得到資料，但不能同步、傳 LINE 或產生 AI 解說。`)] : []),
    h('p', {}, site.dataset.label, site.dataset.latest_capture ? `；最近擷取 ${stamp(site.dataset.latest_capture)}` : ''),
    h(
      'p',
      {},
      `網站資料建置於 ${stamp(site.built_at)}（Asia/Taipei）· `,
      h('a', { href: '#/sources' }, `${site.sources.length} 份 MCP 原始快照`),
      ' · AI 解說是預先產生的快照，不是即時聊天；build.py 核對每句引用的來源與綁定數值，但不代表文字推論已被證明正確。'
    )
  );
}

function renderError(kind, error) {
  const other = kind === 'real' ? 'demo' : 'real';
  clear(app).append(
    h(
      'div',
      { class: 'card' },
      h('h1', {}, error.missing ? `沒有${kind === 'real' ? '真實' : '示範'}資料` : '資料載入失敗'),
      h('p', { class: 'muted' }, error.message),
      h(
        'p',
        { class: 'muted' },
        error.missing
          ? kind === 'real'
            ? '真實資料只在本機建置：先執行 python3 build.py。沒有個人資料時可以改看示範資料。'
            : '先執行 python3 build.py --dataset demo。'
          : '先在專案根目錄重新建置，再用 http 伺服器開啟 site/（node serve.mjs）；不能直接開 file://。'
      ),
      h(
        'div',
        { class: 'chips' },
        h('button', { class: 'chip', type: 'button', onclick: () => location.reload() }, '重新載入'),
        h('a', { class: 'chip', href: datasetHref(other, '#/') }, `改看${other === 'demo' ? '示範' : '真實'}資料`)
      )
    )
  );
}

serverStatus().then((server) => {
  const kind = datasetFor(server);
  return loadSite(kind)
    .then((site) => {
      const ctx = indexSite(site);
      // server.py adds login, sync, LINE and AI controls (real data only); a static server or a share link shows the read-only site
      ctx.server = kind === 'real' && server?.mode === 'server' ? server : null;
      document.getElementById('nav-sync').hidden = !ctx.server;
      renderDataset(site);
      renderFooter(site, server?.mode === 'share' ? server : null);
      // a view that throws on navigation shows the error card instead of leaving the old page frozen
      window.addEventListener('hashchange', () => {
        try {
          render(ctx);
        } catch (error) {
          renderError(kind, error);
        }
      });
      render(ctx);
    })
    .catch((error) => renderError(kind, error));
});
