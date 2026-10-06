// Minimal static server for local preview: node serve.mjs [port] [dir]
// dir defaults to site/; e.g. `node serve.mjs 8124 presentation` serves the HTML deck.
// (python3 -m http.server --directory site works too.)
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(fileURLToPath(new URL('.', import.meta.url)), process.argv[3] ?? 'site');
const port = Number(process.argv[2] ?? 8123);
const types = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
};

createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname));
  const file = join(root, path.endsWith('/') ? `${path}index.html` : path);
  if (!file.startsWith(root)) {
    res.writeHead(403).end();
    return;
  }
  try {
    const body = await readFile(file);
    res.writeHead(200, { 'content-type': types[extname(file)] ?? 'application/octet-stream', 'cache-control': 'no-cache' });
    res.end(body);
  } catch {
    res.writeHead(404).end('not found');
  }
})
  .on('error', (error) => {
    if (error.code !== 'EADDRINUSE') throw error;
    // Usually another serve.mjs (e.g. the editor's preview) already serving the same site/,
    // which reads files on every request, so a fresh build.py output is already live there.
    console.error(`Port ${port} 已被佔用：可能已有伺服器在執行，直接開 http://localhost:${port} 即可。`);
    console.error(`要另開一個：node serve.mjs ${port + 1}`);
    process.exit(1);
  })
  .listen(port, '127.0.0.1', () => console.log(`Coach Log → http://localhost:${port}`));
