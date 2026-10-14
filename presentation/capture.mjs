// Capture website screenshots for the deck with headless Chrome (DevTools protocol, no extra packages).
//   1. python3 build.py            (real data) — or --dataset demo
//   2. node serve.mjs 8123         (from the project root)
//   3. node presentation/capture.mjs [baseUrl] [shot names…]
// Writes presentation/images/shot-*.png. Screenshots of real data contain personal
// training/health data, so presentation/images/ is git-ignored.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const BASE = process.argv[2] ?? 'http://localhost:8123';
const OUT = join(dirname(fileURLToPath(import.meta.url)), 'images');
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const PORT = 9333;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// [file, route, viewport, script that scrolls/clicks and returns the element to capture, max height in css px]
// Crops avoid the race calendar and activity names (Garmin names them after the district).
const SEC = (title) => `return [...document.querySelectorAll('.section-head h2')].find(h => h.textContent.startsWith('${title}')).closest('section');`;
const SHOTS = [
  ['shot-today', '#/', 'desktop', `return document.querySelector('.today');`],
  ['shot-alerts', '#/', 'desktop', SEC('情境提醒')],
  ['shot-week', '#/', 'desktop', `return document.querySelector('.week').closest('section');`],
  ['shot-plan-steps', '#/plan/2026-10-08', 'desktop', SEC('課表步驟')],
  ['shot-plan-pre', '#/plan/2026-10-08', 'desktop', SEC('課前 AI 解說'), 1180],
  ['shot-plan-history', '#/plan/2026-10-08', 'desktop', SEC('這天的課表快照')],
  ['shot-plan-old', '#/plan/2026-10-08/ws-2026-10-08-20261005T1210-15f49955', 'desktop', `return document.querySelector('.alert');`, undefined, 2],
  ['shot-plan-evidence', '#/plan/2026-10-08', 'desktop', `
    const sec = [...document.querySelectorAll('.section-head h2')].find(h => h.textContent.startsWith('課前 AI 解說')).closest('section');
    const li = [...sec.querySelectorAll('.claims > li')].find(l => l.textContent.includes('步驟加總 59 分'));
    li.querySelector('.ev-toggle').click();
    return li;`],
  ['shot-pairing', '#/activity/24613637064', 'desktop', SEC('這筆活動配對')],
  ['shot-compare', '#/activity/24613637064', 'desktop', SEC('課表 vs 實際')],
  ['shot-review', '#/activity/24613637064', 'desktop', `
    const sec = [...document.querySelectorAll('.section-head h2')].find(h => h.textContent.startsWith('AI 解說')).closest('section');
    const metric = [...sec.querySelectorAll('.metric')].find(m => m.textContent.includes('衝刺配速'));
    metric.querySelector('.ev-toggle').click();
    return sec.querySelector('.metrics');`],
  ['shot-status', '#/sources', 'desktop', SEC('資料狀態')],
  ['shot-rules', '#/sources', 'desktop', SEC('情境提醒規則'), 1100],
  ['shot-body-trend', '#/body', 'desktop', SEC('趨勢')],
  ['shot-demo-pairs', '?data=demo#/plan/2026-10-04', 'desktop', SEC('課表 ↔ 活動配對')],
  ['shot-demo-log', '?data=demo#/', 'desktop', `return document.querySelector('.log');`, 640],
  ['shot-trends-heatmap', '#/trends', 'desktop', SEC('訓練連續紀錄')],
  ['shot-trends-balance', '#/trends', 'desktop', SEC('運動類型平衡')],
  ['shot-trends-monthly', '#/trends', 'desktop', SEC('每月跑量')],
  ['shot-trends-weekly', '#/trends', 'desktop', SEC('每週跑量')],
  ['shot-trends-monthly-hover', '#/trends', 'desktop', `
    const sec = [...document.querySelectorAll('.section-head h2')].find(h => h.textContent.startsWith('每月')).closest('section');
    sec.querySelectorAll('.hit')[4].dispatchEvent(new PointerEvent('pointerenter'));
    return sec;`],
  ['shot-trends-weekly-hover', '#/trends', 'desktop', `
    const sec = [...document.querySelectorAll('.section-head h2')].find(h => h.textContent.startsWith('每週')).closest('section');
    const hits = sec.querySelectorAll('.hit');
    hits[hits.length - 2].dispatchEvent(new PointerEvent('pointerenter'));
    return sec;`],
  ['shot-trends-weekly-mobile', '#/trends', 'mobile', `
    const sec = [...document.querySelectorAll('.section-head h2')].find(h => h.textContent.startsWith('每週')).closest('section');
    sec.querySelectorAll('.hit')[8].dispatchEvent(new PointerEvent('pointerdown'));
    return sec;`],
  ['shot-trends-hrv', '#/trends', 'desktop', SEC('夜間 HRV')],
  ['shot-trends-weekday', '#/trends', 'desktop', SEC('星期幾的 HRV')],
  ['shot-trends-mobile', '#/trends', 'mobile', `return document.querySelector('main');`, 844],
  ['shot-body-ranges', '#/body', 'desktop', SEC('最近一次')],
  ['shot-body-composition', '#/body', 'desktop', SEC('體重')],
  ['shot-body-trends', '#/body', 'desktop', SEC('趨勢')],
  ['shot-body-change', '#/body', 'desktop', SEC('最近兩次')],
  ['shot-body-timing', '#/body', 'desktop', SEC('量測時段')],
  ['shot-body-mobile', '#/body', 'mobile', `return document.querySelector('main');`, 1400],
  ['shot-mobile-plan', '#/plan/2026-10-08', 'mobile', `return document.querySelector('main');`, 844],
  ['shot-mobile-home', '#/', 'mobile', `return document.querySelector('main');`, 844],  // Day 2 cover
];
const VIEWPORTS = {
  desktop: { width: 1280, height: 900, deviceScaleFactor: 2, mobile: false },
  mobile: { width: 390, height: 844, deviceScaleFactor: 3, mobile: true },
};

async function main() {
  const profile = mkdtempSync(join(tmpdir(), 'coachlog-chrome-'));
  const chrome = spawn(CHROME, ['--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--hide-scrollbars', 'about:blank'], { stdio: 'ignore' });
  try {
    let targets;
    for (let i = 0; i < 50 && !targets; i++) {
      await sleep(200);
      targets = await fetch(`http://127.0.0.1:${PORT}/json/list`).then((r) => r.json()).catch(() => null);
    }
    const page = targets.find((t) => t.type === 'page');
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((r) => ws.addEventListener('open', r, { once: true }));
    let seq = 0;
    const pending = new Map();
    ws.addEventListener('message', (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id && pending.has(msg.id)) {
        const { resolve, reject } = pending.get(msg.id);
        pending.delete(msg.id);
        msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
      }
    });
    const send = (method, params = {}) =>
      new Promise((resolve, reject) => {
        const id = ++seq;
        pending.set(id, { resolve, reject });
        ws.send(JSON.stringify({ id, method, params }));
      });
    const evaluate = async (expression) => {
      const { result, exceptionDetails } = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
      if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
      return result.value;
    };
    await send('Page.enable');
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }] });

    const only = process.argv.slice(3);
    for (const [name, route, viewport, script, maxHeight, padding = 16] of SHOTS) {
      if (only.length && !only.includes(name)) continue;
      const vp = VIEWPORTS[viewport];
      await send('Emulation.setDeviceMetricsOverride', vp);
      // route is "#/…" or "?data=demo#/…"; ?shot= only busts the cache
      const url = route.startsWith('?') ? `${BASE}/${route.replace('?', `?shot=${name}&`)}` : `${BASE}/?shot=${name}${route}`;
      await send('Page.navigate', { url });
      for (let i = 0; i < 50; i++) {
        await sleep(150);
        if (await evaluate(`!!document.querySelector('main h1, main .hero')`).catch(() => false)) break;
      }
      await sleep(700); // charts draw after layout
      const rect = await evaluate(`(async () => {
        const el = (() => { ${script} })();
        await new Promise(r => setTimeout(r, 400));
        const b = el.getBoundingClientRect();
        return { x: b.left + scrollX, y: b.top + scrollY, width: b.width, height: b.height };
      })()`);
      const pad = padding;
      const clip = { x: Math.max(rect.x - pad, 0), y: Math.max(rect.y - pad, 0), width: Math.min(rect.width + pad * 2, vp.width), height: Math.min(rect.height + pad * 2, maxHeight ?? Infinity), scale: 1 };
      const { data } = await send('Page.captureScreenshot', { format: 'png', clip, captureBeyondViewport: true });
      writeFileSync(join(OUT, `${name}.png`), Buffer.from(data, 'base64'));
      console.log(`✓ ${name}.png  ${Math.round(clip.width)}×${Math.round(clip.height)} css px`);
    }
    ws.close();
  } finally {
    chrome.kill();
    await sleep(300);
    rmSync(profile, { recursive: true, force: true });
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
