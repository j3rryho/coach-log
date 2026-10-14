import { h } from '../dom.js';
import { post, get } from '../api.js';

/**
 * server.py only: 「產生 AI 解說（Claude API）」 and 「複製提示到你的 AI」.
 * `body` is what the POST sends ({activity_id} or {snapshot_id}); `promptQuery` the GET query.
 */
export function aiButtons(ctx, { endpoint, body, promptQuery, label = '產生 AI 解說（Claude API）' }) {
  const out = h('p', { class: 'note', role: 'status', 'aria-live': 'polite' });
  const generate = h('button', { class: 'chip primary', type: 'button', onclick: async () => {
    generate.disabled = true;
    out.textContent = 'Claude 撰寫中…（程式會核對每個數字與引用）';
    try {
      await post(endpoint, body);
      out.textContent = '已發布，重新載入中…';
      setTimeout(() => location.reload(), 800);
    } catch (err) {
      out.textContent = err.message;
      generate.disabled = false;
    }
  } }, label);
  const copy = h('button', { class: 'chip', type: 'button', onclick: async () => {
    try {
      const { prompt } = await get(`api/ai/prompt?${promptQuery}`);
      await navigator.clipboard.writeText(prompt);
      out.textContent = '已複製。貼到你自己的 Claude、ChatGPT 或 Gemini 即可；那邊的回答不會經過程式核對，也不會出現在這裡。';
    } catch (err) {
      out.textContent = `無法複製：${err.message}`;
    }
  } }, '複製提示到你的 AI');
  return [h('div', { class: 'chips' }, ctx.server.ai.configured && generate, copy), out];
}
