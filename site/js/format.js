const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'];

const pad = (n) => String(n).padStart(2, '0');

/** 392.2 → "6:32" */
export function pace(secondsPerKm) {
  if (!secondsPerKm) return '—';
  const total = Math.round(secondsPerKm);
  return `${Math.floor(total / 60)}:${pad(total % 60)}`;
}

/** 2292 → "38:12", 5238 → "1:27:18" */
export function clock(seconds) {
  if (seconds === null || seconds === undefined) return '—';
  const total = Math.round(seconds);
  const hh = Math.floor(total / 3600);
  const mm = Math.floor((total % 3600) / 60);
  const ss = total % 60;
  return hh ? `${hh}:${pad(mm)}:${pad(ss)}` : `${mm}:${pad(ss)}`;
}

/** 2640 → "44 分", 10 → "10 秒" */
export function span(seconds) {
  if (seconds === null || seconds === undefined) return '—';
  if (seconds < 60) return `${Math.round(seconds)} 秒`;
  const minutes = seconds / 60;
  return Number.isInteger(minutes) ? `${minutes} 分` : clock(seconds);
}

export function km(meters, digits = 1) {
  if (meters === null || meters === undefined) return '—';
  return (meters / 1000).toFixed(digits);
}

export function bpm(value) {
  return value ? String(Math.round(value)) : '—';
}

/** "2026-10-04" → Date at local midnight */
export function dateOf(isoDate) {
  const [y, m, d] = isoDate.split('-').map(Number);
  return new Date(y, m - 1, d);
}

/** Today in Asia/Taipei (the project's time zone), whatever the viewer's clock zone is. */
export function todayIso() {
  return new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 10);
}

/** "2026-10-04" → "10/4（日）" */
export function dayLabel(isoDate) {
  const d = dateOf(isoDate);
  return `${d.getMonth() + 1}/${d.getDate()}（${WEEKDAYS[d.getDay()]}）`;
}

export function weekday(isoDate) {
  return WEEKDAYS[dateOf(isoDate).getDay()];
}

/** "2026-10-04T18:50:35" → "18:50" */
export function timeOfDay(localIso) {
  return localIso.slice(11, 16);
}

export function daysBetween(fromIso, toIso) {
  return Math.round((dateOf(toIso) - dateOf(fromIso)) / 86400000);
}

/** "AEROBIC_BASE" → "Aerobic Base" (Garmin's own wording, as shown on the watch) */
export function garminLabel(code) {
  if (!code) return '';
  return code
    .toLowerCase()
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

/** "2026-10-05T11:31:50+08:00" → "10/5 11:31" */
export function stamp(iso) {
  const m = /^\d{4}-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${Number(m[1])}/${Number(m[2])} ${m[3]}:${m[4]}` : iso;
}
