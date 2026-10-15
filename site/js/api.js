// Calls to server.py. When the site is served statically (serve.mjs), status() is null and
// none of the server-only controls are shown; a share link (/s/<token>/) answers {mode: 'share'}: real data, read-only.

export async function status() {
  try {
    const response = await fetch('api/status', { cache: 'no-cache' });
    if (!response.ok) return null;
    const data = await response.json();
    return data.mode === 'server' || data.mode === 'share' ? data : null;
  } catch {
    return null;
  }
}

export async function post(path, body = {}) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Coach-Log': '1' },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
  return data;
}

export async function get(path) {
  const response = await fetch(path, { cache: 'no-cache' });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error ?? `HTTP ${response.status}`);
  return data;
}
