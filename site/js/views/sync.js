import { h, clear } from '../dom.js';
import { stamp } from '../format.js';
import { post } from '../api.js';
import { section } from './common.js';

// 「同步」 page (server.py only): Garmin login, sync button, LINE and AI status.

export function renderSync(ctx) {
  const server = ctx.server;
  if (!server) {
    return {
      title: '同步',
      node: h('div', {}, h('h1', {}, '同步'), h('p', { class: 'muted' }, '這個頁面要用 server.py 開啟才能使用：.venv/bin/python server.py')),
    };
  }
  return {
    title: '同步',
    node: h(
      'div',
      {},
      h('div', { class: 'page-head' }, h('div', { class: 'eyebrow' }, 'Account'), h('h1', {}, '帳號與同步')),
      garminBlock(server),
      syncBlock(server),
      lineBlock(server),
      aiBlock(server),
      section(
        '隱私',
        h(
          'ul',
          { class: 'card plain-list' },
          h('li', {}, '只讀取 Garmin 資料，不修改、不刪除、不排課。'),
          h('li', {}, 'Garmin 密碼只在登入那一次送給 Garmin，不會存檔；本機只留登入憑證，檔案權限限本人帳號讀取（data/real/.secrets，不進 git，沒有另外加密）。'),
          h('li', {}, '原始 FIT 檔裡的 GPS 位置在存檔前就刪掉。'),
          h('li', {}, '伺服器只接受這台電腦（127.0.0.1）的連線。')
        )
      )
    ),
  };
}

function message() {
  return h('p', { class: 'note', role: 'status', 'aria-live': 'polite' });
}

function garminBlock(server) {
  const out = message();
  const card = h('div', { class: 'card' });
  const loggedIn = () =>
    clear(card).append(
      h('p', { style: 'margin-top:0' }, h('span', { class: 'pill ok' }, '已登入'), ' 之後同步會用本機的登入憑證，不需要再輸入密碼。'),
      h('button', { class: 'chip', type: 'button', onclick: async () => { await post('api/garmin/logout'); loggedOut(); } }, '登出並刪除登入憑證'),
      out
    );
  const mfaForm = () => {
    const code = h('input', { type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', 'aria-label': 'Garmin 驗證碼', placeholder: '123456' });
    clear(card).append(
      h('p', { style: 'margin-top:0' }, 'Garmin 寄了驗證碼到你的 email／手機，輸入後完成登入。'),
      h(
        'form',
        { class: 'form-row', onsubmit: async (e) => {
          e.preventDefault();
          out.textContent = '驗證中…';
          try { await post('api/garmin/mfa', { code: code.value }); loggedIn(); } catch (err) { out.textContent = err.message; }
        } },
        code,
        h('button', { class: 'chip', type: 'submit' }, '送出驗證碼')
      ),
      out
    );
  };
  const loggedOut = () => {
    const email = h('input', { type: 'email', autocomplete: 'username', required: true, 'aria-label': 'Garmin 帳號 email', placeholder: 'name@example.com' });
    const password = h('input', { type: 'password', autocomplete: 'current-password', required: true, 'aria-label': 'Garmin 密碼' });
    clear(card).append(
      h('p', { style: 'margin-top:0' }, '用你自己的 Garmin Connect 帳號登入。密碼只會轉送給 Garmin 換取登入憑證，不會存檔。'),
      h(
        'form',
        { class: 'form-grid', onsubmit: async (e) => {
          e.preventDefault();
          out.textContent = '登入中…（Garmin 有時要十幾秒）';
          try {
            const { status } = await post('api/garmin/login', { email: email.value, password: password.value });
            password.value = '';
            status === 'needs_mfa' ? mfaForm() : loggedIn();
          } catch (err) { out.textContent = err.message; }
        } },
        h('label', {}, 'Email', email),
        h('label', {}, '密碼', password),
        h('button', { class: 'chip', type: 'submit' }, '登入 Garmin')
      ),
      out
    );
  };
  if (server.garmin.logged_in) loggedIn();
  else if (server.garmin.pending_mfa) mfaForm();
  else loggedOut();
  return section('Garmin 帳號', card);
}

function syncBlock(server) {
  const out = message();
  const last = server.last_sync;
  const button = h('button', { class: 'chip primary', type: 'button', onclick: async () => {
    button.disabled = true;
    out.textContent = '同步中…（讀取最近 14 天的活動、天氣與 FIT 檔）';
    try {
      const r = await post('api/sync');
      const sent = (r.notified ?? []).filter((n) => n.sent).length;
      const failed = (r.notified ?? []).find((n) => n.error);
      out.textContent = `完成：${r.activities} 筆活動、${r.runs} 筆跑步，新增 ${r.new_runs.length} 筆跑步的詳細資料` +
        (sent ? `；LINE 已送出 ${sent} 則` : '') + (failed ? `；LINE 失敗：${failed.error}` : '') + '。重新載入中…';
      setTimeout(() => location.reload(), 1200);
    } catch (err) {
      out.textContent = err.message;
      button.disabled = false;
    }
  } }, '同步 Garmin');
  return section(
    '同步',
    h(
      'div',
      { class: 'card' },
      h('p', { style: 'margin-top:0' }, '讀取最近 14 天的活動；新的跑步會下載 FIT 檔算執行分數，並傳 LINE 通知。'),
      button,
      last && h('p', { class: 'note' }, `上次同步 ${stamp(last.fetched_at)}：${last.activities} 筆活動，新增 ${last.new_runs.length} 筆跑步詳細資料。`),
      !server.garmin.logged_in && h('p', { class: 'note' }, '先登入 Garmin 才能同步。'),
      out
    )
  );
}

function lineBlock(server) {
  const out = message();
  const line = server.line;
  return section(
    'LINE 通知',
    h(
      'div',
      { class: 'card' },
      line.configured
        ? h('p', { style: 'margin-top:0' }, h('span', { class: 'pill ok' }, '已設定'),
          line.user_id_set || line.recipients ? ` 會傳給 ${line.user_id_set ? '你設定的 LINE_USER_ID' : ''}${line.recipients ? `${line.user_id_set ? '與' : ''} ${line.recipients} 位加好友的人` : ''}。` : ' 沒有指定收件人，會廣播給所有好友。')
        : h('p', { style: 'margin-top:0' }, h('span', { class: 'pill' }, '未設定'), ' 在 LINE Developers 建立 Messaging API channel，把 channel access token 設成環境變數 LINE_CHANNEL_ACCESS_TOKEN 後重新啟動 server.py。'),
      line.configured && h('button', { class: 'chip', type: 'button', onclick: async () => {
        out.textContent = '傳送中…';
        try {
          const { sent } = await post('api/line/test');
          out.textContent = sent.map((s) => s.error ?? `已送出（${s.sent}）`).join('；');
        } catch (err) { out.textContent = err.message; }
      } }, '用最近一次跑步傳測試通知'),
      h('p', { class: 'note' }, '手錶會顯示通知的前兩行（分數與一句話）；要在 Garmin Connect 的智慧通知開啟 LINE。',
        line.public_url ? '' : ' 沒有設定 COACH_LOG_PUBLIC_URL，所以訊息裡沒有「看詳細」按鈕。'),
      out
    )
  );
}

function aiBlock(server) {
  return section(
    'AI 回顧',
    h(
      'div',
      { class: 'card' },
      server.ai.configured
        ? h('p', { style: 'margin-top:0' }, h('span', { class: 'pill ok' }, '已設定'), ` 活動頁的「產生 AI 回顧」會呼叫 Claude API（${server.ai.model}）。`)
        : h('p', { style: 'margin-top:0' }, h('span', { class: 'pill' }, '未設定'), ' 沒有 Claude API 金鑰時，活動頁仍可「複製提示到你的 AI」，貼到你自己的 Claude、ChatGPT 或 Gemini。'),
      h('p', { class: 'note' }, '分數與總結是程式算的，不需要 AI。AI 只拿到程式算好的數字；它寫的每個數字都要和程式的值一致，引用也會再核對一次，不一致就不發布。')
    )
  );
}
