import { h, clear } from '../dom.js';
import { stamp } from '../format.js';
import { post, get, status } from '../api.js';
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
      shareBlock(server),
      aiBlock(server),
      section(
        '隱私',
        h(
          'ul',
          { class: 'card plain-list' },
          h('li', {}, '只讀取 Garmin 資料，不修改、不刪除、不排課。'),
          h('li', {}, server.hosted
            ? 'Garmin 密碼只在登入那一次送給 Garmin，不會存檔；登入憑證存在 Azure Files，只有這個網站的容器讀得到（不進 git，沒有另外加密）。'
            : 'Garmin 密碼只在登入那一次送給 Garmin，不會存檔；本機只留登入憑證，檔案權限限本人帳號讀取（data/real/.secrets，不進 git，沒有另外加密）。'),
          h('li', {}, 'GPS 位置在存檔前就刪掉：FIT 檔的位置欄位，以及活動資料裡的起點、終點經緯度。'),
          h('li', {}, server.hosted
            ? '線上版放在 Azure：要先用 GitHub 登入，而且只有允許名單內的帳號進得來。'
            : '伺服器只接受這台電腦（127.0.0.1）的連線。')
        )
      )
    ),
  };
}

function message() {
  return h('p', { class: 'note', role: 'status', 'aria-live': 'polite' });
}

/** Where logins and keys are kept: this computer, or Azure for the online copy. */
const place = (server) => (server.hosted ? 'Azure' : '這台電腦');

function garminBlock(server) {
  const out = message();
  const card = h('div', { class: 'card' });
  let hasLogin = server.garmin.logged_in;
  let account = server.garmin.account;
  const loggedIn = () => {
    hasLogin = true;
    clear(card).append(
      h('p', { style: 'margin-top:0' }, h('span', { class: 'pill ok' }, '已登入'),
        account ? ` ${account.full_name || account.display_name}　` : ' ', `之後同步會用存在${place(server)}的登入憑證，不需要再輸入密碼。`),
      h('div', { class: 'form-row' },
        h('button', { class: 'chip', type: 'button', onclick: () => loggedOut() }, '重新登入'),
        h('button', { class: 'chip', type: 'button', onclick: async () => {
          if (!confirm(`會刪除${place(server)}上的 Garmin 登入憑證，之後要重新輸入帳號密碼。確定嗎？`)) return;
          await post('api/garmin/logout'); hasLogin = false; account = null; loggedOut();
        } }, '登出並刪除登入憑證')),
      out
    );
  };
  const mfaForm = () => {
    const code = h('input', { type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', 'aria-label': 'Garmin 驗證碼', placeholder: '123456' });
    clear(card).append(
      h('p', { style: 'margin-top:0' }, 'Garmin 寄了驗證碼到你的 email／手機，輸入後完成登入。'),
      h(
        'form',
        { class: 'form-row', onsubmit: async (e) => {
          e.preventDefault();
          out.textContent = '驗證中…';
          try { await post('api/garmin/mfa', { code: code.value }); account = (await refreshAccount()) ?? account; loggedIn(); } catch (err) { out.textContent = err.message; }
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
            if (status === 'needs_mfa') mfaForm();
            else { account = (await refreshAccount()) ?? account; out.textContent = ''; loggedIn(); }
          } catch (err) { out.textContent = err.message; }
        } },
        h('label', {}, 'Email', email),
        h('label', {}, '密碼', password),
        h('button', { class: 'chip', type: 'submit' }, '登入 Garmin')
      ),
      // native append would print `false` when there is no login yet
      hasLogin ? h('p', { class: 'note' }, '新的登入成功之前，目前的登入憑證會保留；登入失敗也不影響同步。 ',
        h('button', { class: 'chip', type: 'button', onclick: () => loggedIn() }, '取消，繼續用目前的登入')) : '',
      out
    );
  };
  if (server.garmin.logged_in) loggedIn();
  else if (server.garmin.pending_mfa) mfaForm();
  else loggedOut();
  return section('Garmin 帳號', card);
}

async function refreshAccount() {
  try {
    const r = await fetch('api/status', { cache: 'no-cache' });
    return (await r.json()).garmin.account;
  } catch {
    return null;
  }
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
      out.textContent = `完成：${r.activities} 筆活動、${r.runs} 筆跑步，新增 ${r.new_runs.length} 筆跑步的詳細資料；${coachText(r.coach)}${extrasText(r)}` +
        (sent ? `；LINE 已送出 ${sent} 則` : '') + (failed ? `；LINE 失敗：${failed.error}` : '') + aiText(r.ai) + '。重新載入中…';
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
      h('p', { style: 'margin-top:0' }, '讀取最近 14 天的活動，和今天起的 Garmin Coach 課表（Garmin 通常給 7 天）；新的跑步會下載 FIT 檔算執行分數，並傳 LINE 通知。行事曆上的比賽每天讀一次，夜間 HRV 每 6 小時讀一次。'),
      h('p', { class: 'note' }, 'Garmin 不保留已經過去的課表，查不回來；所以每天同步一次，課表有變才會另存一份。'),
      button,
      autoSync(server),
      last && h('p', { class: 'note' }, `上次${last.trigger ?? '同步'} ${stamp(last.fetched_at)}：${last.activities} 筆活動，新增 ${last.new_runs.length} 筆跑步詳細資料${last.older_runs_not_notified ? `（其中 ${last.older_runs_not_notified} 筆超過一天，不傳 LINE）` : ''}；${coachText(last.coach)}${aiText(last.ai) || (server.auto_ai?.enabled ? '；AI 解說：沒有需要新寫的' : '')}。`),
      !server.garmin.logged_in && h('p', { class: 'note' }, '先登入 Garmin 才能同步。'),
      out,
      server.garmin.logged_in && history(server)
    )
  );
}

/** 「；賽事 2 場；HRV 1 晚」 for the parts of a sync that ran this time (they run daily / every 6 hours). */
function extrasText(r) {
  return (r.races?.status === 'saved' ? `；賽事 ${r.races.races} 場` : '') + (r.hrv?.status === 'saved' ? `；HRV ${r.hrv.nights} 晚` : '');
}

/** Once per account: years of activity lists and 90 nights of HRV, so the trends page can compare with last year. */
function history(server) {
  const out = h('p', { class: 'note', role: 'status', 'aria-live': 'polite' });
  const show = (b) => {
    if (!b) return '';
    if (b.running) return `回補中…（${stamp(b.started_at)} 開始，通常要 1–3 分鐘；可以先離開這頁）`;
    if (b.error) return `上次回補沒有完成：${b.error}`;
    const fetched = (b.years ?? []).filter((y) => y.activities != null).map((y) => y.year);
    return `上次回補 ${stamp(b.finished_at)}：${b.activities} 筆活動（${fetched.length ? `${fetched.join('、')} 年` : '各年份之前都存過了'}）、HRV ${b.hrv_nights} 晚。`;
  };
  const button = h('button', { class: 'chip', type: 'button', onclick: async () => {
    button.disabled = true;
    out.textContent = '開始回補…';
    try {
      await post('api/sync/history');
      setTimeout(poll, 3000);
    } catch (err) {
      out.textContent = err.message;
      button.disabled = false;
    }
  } }, '抓完整歷史（過去 5 年的活動＋90 晚 HRV）');
  const poll = async () => {
    const b = (await status())?.backfill;
    out.textContent = show(b);
    if (b?.running) return setTimeout(poll, 5000);
    if (b && !b.error) {
      out.textContent += ' 重新載入中…';
      setTimeout(() => location.reload(), 1500);
    } else button.disabled = false;
  };
  out.textContent = show(server.backfill);
  if (server.backfill?.running) {
    button.disabled = true;
    setTimeout(poll, 5000);
  }
  return h('div', { style: 'margin-top:16px' },
    h('p', { class: 'note' }, '長期趨勢要和去年同期比，需要以前的活動清單。按一次就好；已經完整存過的年份會跳過，Garmin 偶爾會限流，失敗就隔一段時間再按。'),
    button, out);
}

/** 「；AI 解說產生 2 份」, plus the first failure if any. */
function aiText(list) {
  if (!list?.length) return '';
  const ok = list.filter((x) => x.saved).length;
  const bad = list.find((x) => x.error);
  return `；AI 解說產生 ${ok} 份` + (bad ? `（有 ${list.length - ok} 份沒有發布：${bad.error}）` : '');
}

/** Opt-in: the server syncs every 15 minutes while it runs, and LINE goes out without anyone pressing a button. */
function autoSync(server) {
  const auto = server.auto_sync ?? {};
  const out = h('span', { class: 'note', role: 'status', 'aria-live': 'polite' });
  const box = h('input', { type: 'checkbox', checked: Boolean(auto.enabled), onchange: async () => {
    try {
      const r = await post('api/sync/auto', { enabled: box.checked });
      out.textContent = r.auto_sync.enabled ? `已開啟：伺服器開著時，每 ${auto.minutes} 分鐘自動同步一次。` : '已關閉。';
    } catch (err) {
      out.textContent = err.message;
      box.checked = !box.checked;
    }
  } });
  return h('div', { class: 'auto-sync' },
    h('label', {}, box, ` 自動同步（每 ${auto.minutes ?? 15} 分鐘）：跑完不用開網頁，有新的跑步就自動算分數、傳 LINE`),
    ' ', out,
    auto.last_error && h('p', { class: 'note' }, `上次自動同步失敗：${auto.last_error}`));
}

/** 「Coach 課表 10/14–10/20 已更新，新增 6 堂課的內容」 */
function coachText(coach) {
  if (!coach) return 'Coach 課表：這次沒有讀取';
  if (coach.error) return coach.error;
  if (coach.window === 'none') return 'Coach 課表：Garmin 沒有回傳課表（沒有進行中的 Coach 計畫？）';
  const md = (d) => `${Number(d.slice(5, 7))}/${Number(d.slice(8, 10))}`;
  const word = { saved: '已更新', unchanged: '沒有變動' }[coach.window];
  return `Coach 課表 ${md(coach.first)}–${md(coach.last)} ${word}` + (coach.new_workouts ? `，新增 ${coach.new_workouts} 堂課的內容` : '');
}

function lineBlock(server) {
  const out = message();
  const checkOut = h('div', { role: 'status', 'aria-live': 'polite' });
  const line = server.line;
  return section(
    'LINE 通知',
    h(
      'div',
      { class: 'card' },
      line.configured
        ? h('p', { style: 'margin-top:0' }, h('span', { class: 'pill ok' }, '已設定'),
          line.user_id_set || line.recipients ? ` 會傳給 ${line.user_id_set ? '你設定的 LINE_USER_ID' : ''}${line.recipients ? `${line.user_id_set ? '與' : ''} ${line.recipients} 位加好友的人` : ''}。` : ' 沒有指定收件人，會廣播給所有好友。')
        : h('p', { style: 'margin-top:0' }, h('span', { class: 'pill' }, '未設定'), server.hosted
          ? ' 把 LINE 設定寫進電腦上的 .env.local 後，在終端機執行 scripts/azure_secrets.sh 帶上 Azure（金鑰不經過網頁）。'
          : ' 在 LINE Developers 建立 Messaging API channel，把 channel access token 設成環境變數 LINE_CHANNEL_ACCESS_TOKEN 後重新啟動 server.py。'),
      line.configured && h('button', { class: 'chip', type: 'button', onclick: async () => {
        out.textContent = '傳送中…';
        try {
          const { sent } = await post('api/line/test');
          out.textContent = sent.map((s) => s.error ?? `LINE 已收下（${s.sent}）。收下不代表已送到手機：沒收到的話按「檢查 LINE 設定」。`).join('；');
        } catch (err) { out.textContent = err.message; }
      } }, '用最近一次跑步傳測試通知'),
      line.configured && h('button', { class: 'chip', type: 'button', onclick: async () => {
        if (!confirm('會把最近一次跑步的通知傳給這個 LINE 官方帳號的「所有好友」，並用掉每人一則的月額度。確定嗎？')) return;
        out.textContent = '廣播中…';
        try {
          const { sent } = await post('api/line/broadcast');
          out.textContent = `LINE 已收下（${sent}），所有好友會收到。`;
        } catch (err) { out.textContent = err.message; }
      } }, '廣播給所有好友（展示用）'),
      line.configured && h('button', { class: 'chip', type: 'button', onclick: async () => {
        clear(checkOut).append(h('p', { class: 'note' }, '檢查中…（不會傳訊息）'));
        try { clear(checkOut).append(checkResult(await get('api/line/check'))); } catch (err) { clear(checkOut).append(h('p', { class: 'note' }, err.message)); }
      } }, '檢查 LINE 設定（不傳訊息）'),
      out,
      server.last_line && h('p', { class: 'note' }, `上次${server.last_line.why} ${stamp(server.last_line.at)}：`,
        server.last_line.results.map((r) => r.error ?? `LINE 已收下（${r.sent}）`).join('；')),
      checkOut,
      h('p', { class: 'note' }, '手錶會顯示通知的前兩行（分數與一句話）。',
        line.public_url ? '' : ' 沒有設定 COACH_LOG_PUBLIC_URL，所以訊息裡沒有「看詳細」按鈕。'),
      watchChecklist()
    )
  );
}

/** Read-only share link (/s/<token>/): anyone with it sees the real data without signing in, until it expires. */
function shareBlock(server) {
  const out = message();
  const body = h('div');
  const draw = (share) => {
    const url = share.active ? new URL(share.path, location.origin).href : null;
    // wrapped in h() so the false of a missing button is skipped (native append would print it)
    clear(body).append(h('div', {},
      share.active
        ? h('p', { style: 'margin-top:0' }, h('span', { class: 'pill ok' }, '分享中'), ` 有效到 ${stamp(share.until)}：`,
            h('a', { href: url, class: 'mono', style: 'word-break:break-all' }, url))
        : h('p', { style: 'margin-top:0' }, h('span', { class: 'pill' }, '沒有分享連結'),
            share.expired_until ? ` 上一個連結在 ${stamp(share.expired_until)} 到期了。` : ''),
      share.active && h('button', { class: 'chip', type: 'button', onclick: async () => {
        try { await navigator.clipboard.writeText(url); out.textContent = '已複製。'; } catch { out.textContent = '複製不了，請直接選取上面的網址。'; }
      } }, '複製連結'),
      h('button', { class: 'chip', type: 'button', onclick: async () => {
        if (share.active && !confirm('換新連結後，舊連結（和簡報上的 QR）立刻失效。確定嗎？')) return;
        try { draw(await post('api/share/create', { days: 7 })); out.textContent = '新的連結有效 7 天。'; } catch (err) { out.textContent = err.message; }
      } }, share.active ? '換一個新連結（7 天）' : '建立分享連結（7 天）'),
      share.active && h('button', { class: 'chip', type: 'button', onclick: async () => {
        if (!confirm('停用後，拿到連結的人就看不到了。確定嗎？')) return;
        try { draw(await post('api/share/revoke')); out.textContent = '已停用。'; } catch (err) { out.textContent = err.message; }
      } }, '停用分享連結')
    ));
  };
  draw(server.share ?? { active: false });
  return section(
    '分享連結（唯讀）',
    h('div', { class: 'card' },
      body,
      out,
      h('p', { class: 'note' }, '拿到連結的人不用登入，就能看日誌、趨勢、身體組成、名詞和來源頁的真實資料；看不到同步頁，不能同步、傳 LINE 或產生 AI 解說，也拿不到 Garmin 原始檔和任何登入憑證。'))
  );
}

const RECIPIENT = {
  friend: (r) => [h('span', { class: 'pill ok' }, '是好友'), ` ${r.name ?? ''}`],
  not_friend: () => [h('span', { class: 'pill off' }, '不是好友'), ' 你還沒把這個官方帳號加為好友（或封鎖了它），LINE 會收下訊息但不會送到你手機。'],
  bad_format: () => [h('span', { class: 'pill off' }, 'ID 格式不對'), ' user ID 應該是 U 開頭、33 個字元，在 LINE Developers 的 Basic settings 最下面「Your user ID」。'],
};

function checkResult(c) {
  if (c.token !== 'ok') return h('p', { class: 'note' }, h('span', { class: 'pill off' }, '金鑰無效'), ` ${c.token}`);
  const lonely = !c.recipients.some((r) => r.status === 'friend');
  return h(
    'ul',
    { class: 'plain-list check-list' },
    h('li', {}, h('span', { class: 'pill ok' }, '金鑰有效'), ` 官方帳號：${c.bot.name}（${c.bot.basic_id}）`,
      lonely && c.bot.add_friend_url ? [' ', h('a', { href: c.bot.add_friend_url, target: '_blank', rel: 'noopener' }, '用手機打開這個連結加好友')] : null),
    c.recipients.length
      ? c.recipients.map((r) => h('li', {}, `${r.source}（末四碼 ${r.id_tail}）：`, ...(RECIPIENT[r.status]?.(r) ?? [h('span', { class: 'pill off' }, '查不到'), ` ${r.status}`])))
      : h('li', {}, h('span', { class: 'pill warn' }, '沒有收件人'), ' 沒有設定 LINE_USER_ID，訊息會廣播給所有好友。'),
    c.quota && h('li', {}, c.quota.error ? `本月用量：查不到（${c.quota.error}）`
      : `本月已送 ${c.quota.used} 則` + (c.quota.type === 'limited' ? `，上限 ${c.quota.limit} 則` : '') +
        (c.quota.type === 'limited' && c.quota.used >= c.quota.limit ? '：已用完，這個月傳不出去了' : '。'))
  );
}

/** Phone → watch: the part of the path the server cannot see. */
function watchChecklist() {
  return h(
    'details',
    { class: 'how' },
    h('summary', {}, '手機有收到、手錶沒有？依序檢查'),
    h(
      'ol',
      { class: 'note' },
      h('li', {}, '先看手機的 LINE：和這個官方帳號的聊天室裡有沒有「Coach Log · 跑後回報」。沒有的話，問題在 LINE 這一段，先按上面的「檢查 LINE 設定」。'),
      h('li', {}, '有訊息但手機沒跳通知：iPhone「設定 → 通知 → LINE」要允許通知；LINE 裡這個聊天室沒有關閉提醒；專注模式／勿擾沒有開著。'),
      h('li', {}, '手機有跳通知、手錶沒有：Garmin Connect App 的智慧型通知要開，手錶和手機的藍牙要連著。'),
      h('li', {}, '手錶本身沒有開勿擾或睡眠模式。'),
      h('li', {}, '改完設定後，回這頁按「用最近一次跑步傳測試通知」再試一次。')
    )
  );
}

/** Opt-in (it spends API credit): after each sync, write the missing pre-run and post-run briefings. */
function autoAi(server) {
  const out = h('span', { class: 'note', role: 'status', 'aria-live': 'polite' });
  const box = h('input', { type: 'checkbox', checked: Boolean(server.auto_ai?.enabled), onchange: async () => {
    try {
      const r = await post('api/ai/auto', { enabled: box.checked });
      out.textContent = r.auto_ai.enabled ? '已開啟。' : '已關閉。';
    } catch (err) {
      out.textContent = err.message;
      box.checked = !box.checked;
    }
  } });
  return h('div', { class: 'auto-sync' },
    h('label', {}, box, ' AI 自動解說：每次同步後，今天、明天的課自動寫課前解說；跑完的課自動寫練後解說（每份約台幣 1 元）'),
    ' ', out,
    h('p', { class: 'note' }, '已經有解說的不會重複產生；Coach 改了課表才會替新版本再寫一份。'));
}

function aiBlock(server) {
  const out = h('div', { role: 'status', 'aria-live': 'polite' });
  const status = h('p', { style: 'margin-top:0' });
  const showStatus = (configured, tail) => clear(status).append(...(
    configured
      ? [h('span', { class: 'pill ok' }, '已設定'), ` 活動頁與課表頁的「產生 AI 解說」會呼叫 Claude API（${server.ai.model}）${tail ? `；金鑰末四碼 ${tail}` : ''}。`]
      : [h('span', { class: 'pill' }, '未設定'), ' 沒有 Claude API 金鑰時，仍可「複製提示到你的 AI」，貼到你自己的 Claude、ChatGPT 或 Gemini。']));
  showStatus(server.ai.configured);
  const check = h('button', { class: 'chip', type: 'button', onclick: async () => {
    clear(out).append(h('p', { class: 'note' }, '檢查中…（只列出模型清單，不花額度）'));
    try {
      const r = await get('api/ai/check');
      const ok = r.api === 'ok';
      clear(out).append(h('p', { class: 'note' },
        h('span', { class: ['pill', ok ? 'ok' : 'off'] }, ok ? '金鑰有效' : '有問題'), ' ',
        r.tail ? `末四碼 ${r.tail}、長度 ${r.length}。` : '',
        [...r.problems, r.api && r.api !== 'ok' ? r.api : null].filter(Boolean).join('；') || '格式正確，Claude API 驗證成功。'));
    } catch (err) { clear(out).append(h('p', { class: 'note' }, err.message)); }
  } }, '檢查 Claude API 金鑰（不花額度）');
  const key = h('input', { type: 'password', autocomplete: 'off', spellcheck: false, 'aria-label': 'Claude API key', placeholder: 'sk-ant-…' });
  const form = h('form', { class: 'form-row', onsubmit: async (e) => {
    e.preventDefault();
    clear(out).append(h('p', { class: 'note' }, '驗證中…'));
    try {
      const r = await post('api/ai/key', { key: key.value });
      key.value = '';
      showStatus(true, r.tail);
      clear(out).append(h('p', { class: 'note' }, h('span', { class: 'pill ok' }, '已儲存'), ` 驗證成功，已存進${server.hosted ? ' Azure Files 上的 env.local' : '這台電腦的 .env.local'}，現在就能用。`));
    } catch (err) { clear(out).append(h('p', { class: 'note' }, err.message)); }
  } }, key, h('button', { class: 'chip', type: 'submit' }, '驗證並儲存'));
  return section(
    'AI 解說',
    h(
      'div',
      { class: 'card' },
      status,
      server.ai.configured && autoAi(server),
      h('div', { class: 'chips' }, check),
      h('p', { class: 'note' }, `更換金鑰：到 Claude Console 的 API Keys 建立一把，貼在下面。會先驗證，通過才存進${server.hosted ? ' Azure Files 上的 env.local' : '這台電腦的 .env.local'}（不進 git），網頁之後只顯示末四碼。`),
      form,
      out,
      h('p', { class: 'note' }, '分數與總結是程式算的，不需要 AI。AI 只拿到程式算好的數字；它寫的每個數字都要和程式的值一致，引用也會再核對一次，不一致就不發布。')
    )
  );
}
