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
const SHOTS = [
  ['shot-home', '#/', 'desktop', `return document.querySelector('.hero');`],
  ['shot-week', '#/', 'desktop', `return document.querySelector('.week').closest('section');`],
  ['shot-weekly', '#/', 'desktop', `return [...document.querySelectorAll('.section-head h2')].find(h => h.textContent === '每週摘要').closest('section');`],
  ['shot-compare', '#/activity/24613637064', 'desktop', `return [...document.querySelectorAll('.section-head h2')].find(h => h.textContent === '課表 vs 實際').closest('section');`],
  ['shot-coach', '#/activity/24613637064', 'desktop', `return [...document.querySelectorAll('.section-head h2')].find(h => h.textContent === '這堂的 Coach 課表').closest('section');`],
  ['shot-review', '#/activity/24613637064', 'desktop', `
    const sec = [...document.querySelectorAll('.section-head h2')].find(h => h.textContent === 'AI 解說').closest('section');
    const metric = [...sec.querySelectorAll('.metric')].find(m => m.textContent.includes('衝刺配速'));
    metric.querySelector('.ev-toggle').click();
    return sec.querySelector('.metrics');`],
  ['shot-evidence', '#/activity/24613637064', 'desktop', `
    const sec = [...document.querySelectorAll('.section-head h2')].find(h => h.textContent === 'AI 解說').closest('section');
    const point = sec.querySelectorAll('.claims > li')[2];
    point.querySelector('.ev-toggle').click();
    return point;`],
  ['shot-fields', '#/activity/24613637064', 'desktop', `
    const tab = [...document.querySelectorAll('.tab')].find(t => t.textContent === '欄位檢查');
    tab.click();
    return document.querySelector('.tabpanel');`],
  ['shot-chart', '#/activity/24601660939', 'desktop', `return document.querySelector('.chart').closest('section');`],
  ['shot-body', '#/body', 'desktop', `return document.querySelector('main');`],
  ['shot-body-trend', '#/body', 'desktop', `return [...document.querySelectorAll('.section-head h2')].find(h => h.textContent === '趨勢').closest('section');`],
  ['shot-plan', '#/plan/2026-10-08', 'desktop', `return document.querySelector('main');`],
  ['shot-sources', '#/sources', 'desktop', `return document.querySelector('main');`, 760],
  ['shot-mobile', '#/activity/24613637064', 'mobile', `return document.querySelector('main');`, 844],
  ['shot-mobile-home', '#/', 'mobile', `return document.querySelector('main');`, 844],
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
    for (const [name, route, viewport, script, maxHeight] of SHOTS) {
      if (only.length && !only.includes(name)) continue;
      const vp = VIEWPORTS[viewport];
      await send('Emulation.setDeviceMetricsOverride', vp);
      await send('Page.navigate', { url: `${BASE}/?shot=${name}${route}` });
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
      const pad = 16;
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
