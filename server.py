"""Local Coach Log server: the website plus the buttons that used to be terminal commands.

    .venv/bin/python server.py            # http://localhost:8130
    .venv/bin/python server.py --port 9000

Serves site/ like serve.mjs, and adds a small JSON API used by the 「同步」 page:
    GET  /api/status          what is logged in / configured, last sync
    POST /api/garmin/login    {email, password}  → "ok" | "needs_mfa"   (password never stored)
    POST /api/garmin/mfa      {code}
    POST /api/garmin/logout
    POST /api/sync            fetch new Garmin data → rebuild → LINE message for each new scored run
    GET  /api/ai/check        Claude API key: format checks + one free call (models list)
    POST /api/ai/key          {key} → checked, then saved to .env.local (never shown again)
    POST /api/ai/auto         {enabled} → after each sync, write the missing pre-run / post-run briefings
    POST /api/sync/auto       {enabled} → sync every 15 minutes while the server runs; LINE goes out on its own
    GET  /api/line/check      read-only LINE checks: token, bot, whether each recipient is a friend, quota
    POST /api/line/test       send the latest scored run to LINE
    POST /api/line/broadcast  send it to every friend of the bot (demo: the room adds the bot first)
    POST /api/ai/review       {activity_id} → Claude API review, checked and saved, then rebuild
    POST /api/ai/preview      {snapshot_id} → Claude API pre-run briefing for a Coach workout, same checks
    GET  /api/ai/prompt?activity_id=…  the same prompt as text, for your own AI subscription
    POST /api/sync/history    {} → 202; in the background: years of activity lists + 90 nights of HRV
    POST /api/share/create    {days} → a new read-only share link (the old one stops working)
    POST /api/share/revoke    the share link stops working
    POST /webhook/line        LINE events (signature-checked): remembers who added the bot
    GET  /s/<token>/…         read-only share link: the site and its site.json, no sign-in, until it expires

Listens on 127.0.0.1 by default. POSTs from the page must carry the X-Coach-Log header, so another
site open in the same browser cannot trigger them. Real data only (data/real); the demo stays static.

In a container (Azure Container Apps) it listens on 0.0.0.0, but only behind Azure's built-in sign-in:
COACH_LOG_AUTH=azure and COACH_LOG_ALLOWED_USERS (comma-separated sign-in names: GitHub usernames or
emails) must both be set or it refuses to start, and every request must carry the X-MS-CLIENT-PRINCIPAL-NAME
header Azure adds after sign-in, naming someone on that list (any GitHub account can sign in, so the list is
what keeps everyone else out). /api/health and the LINE webhook are the only open paths, plus /s/<token>/ while
a share link is active (Azure skips sign-in for /s/*; the token and its expiry are checked here, and only the
site's own files and site.json are served there: no raw snapshots, no API but a read-only status).
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hmac
import json
import os
import re
import secrets
import sys
import threading
import traceback
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import ai  # noqa: E402
import build  # noqa: E402
import envfile  # noqa: E402
import notify_line  # noqa: E402
import sync  # noqa: E402

DATA = ROOT / "data" / "real"
STATE = DATA / ".secrets" / "server_state.json"
LOCK = threading.Lock()  # one sync / rebuild at a time
ENV_FILE = Path(os.environ.get("COACH_LOG_ENV_FILE") or ROOT / ".env.local")
AUTO_MINUTES = 15
OPEN_PATHS = {"/api/health", "/webhook/line"}  # reachable without signing in (probes, LINE's servers)
PUBLIC = False  # set in main(): listening beyond this computer, so the sign-in header is required
SHARE = DATA / ".secrets" / "share.json"  # {"token", "until"}: the read-only link /s/<token>/
TZ = ZoneInfo("Asia/Taipei")
# what a share link may fetch: the page, its styles and modules, and the built site.json (real or demo)
SHARE_FILES = re.compile(r"/(index\.html|styles\.css|js/[a-z0-9-]+\.js|js/views/[a-z0-9-]+\.js|data/(real|demo)/site\.json)?")


def allowed_names(allowed: str) -> set:
    return {u.strip().lower() for u in allowed.split(",") if u.strip()}


def access_ok(path: str, headers, public: bool, allowed: str = "") -> bool:
    """Local: everything. Public: open paths, or a request Azure has signed in as one of `allowed` (empty = nobody).
    Public paths with '.' or '..' segments are refused: Azure skips sign-in for the open paths, and the static
    file handler would otherwise resolve /webhook/line/../../data/… to a data file."""
    if not public:
        return True
    if any(part in (".", "..") for part in unquote(path).split("/")):
        return False
    if path in OPEN_PATHS:
        return True
    user = signed_in(headers)[1]
    return bool(user) and user in allowed_names(allowed)


def load_share(path: Path = None) -> dict:
    """The active share link's {token, until}, or {} when there is none (or the file is unreadable)."""
    try:
        cfg = json.loads((path or SHARE).read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(cfg, dict) or len(str(cfg.get("token") or "")) < 16 or not cfg.get("until"):
        return {}
    return cfg


def share_route(path: str, cfg: dict, now: dt.datetime):
    """None when `path` is not under /s/; otherwise what to answer:
    ('file', '/js/app.js')  serve that file of site/        ('status', {...})  the read-only status
    ('redirect', '/s/<t>/')  add the trailing slash           ('gone', why)      wrong token, expired, revoked
    ('missing', '')          a path the share link does not offer (raw snapshots, the API, anything else)"""
    if path != "/s" and not path.startswith("/s/"):
        return None
    parts = path.split("/")  # "", "s", token, rest…
    token = parts[2] if len(parts) > 2 else ""
    if not cfg or not hmac.compare_digest(token.encode(), str(cfg["token"]).encode()):
        return ("gone", "這個分享連結無效或已經停用")
    try:
        until = dt.datetime.fromisoformat(cfg["until"])
    except (TypeError, ValueError):
        return ("gone", "這個分享連結無效或已經停用")
    if now >= until:
        return ("gone", f"這個分享連結在 {until.astimezone(TZ):%m/%d %H:%M} 到期了")
    if len(parts) == 3:
        return ("redirect", f"/s/{token}/")
    rest = "/" + "/".join(parts[3:])
    if rest == "/api/status":
        return ("status", {"mode": "share", "until": until.isoformat(timespec="minutes")})
    if any(part in (".", "..") for part in unquote(rest).split("/")) or not SHARE_FILES.fullmatch(rest):
        return ("missing", "")
    return ("file", rest)


def new_share(days: int, now: dt.datetime) -> dict:
    """A fresh token, valid through the end of the day `days` days from now (Taipei)."""
    end = (now.astimezone(TZ) + dt.timedelta(days=days)).replace(hour=23, minute=59, second=0, microsecond=0)
    return {"token": secrets.token_urlsafe(18), "until": end.isoformat(timespec="minutes")}


def share_info() -> dict:
    """For the owner's 同步 page: whether a link is active, until when, and its path."""
    cfg = load_share()
    route = share_route(f"/s/{cfg.get('token', '')}/api/status", cfg, dt.datetime.now(TZ)) if cfg else None
    if not route or route[0] != "status":
        return {"active": False, "expired_until": cfg.get("until") if cfg else None}
    return {"active": True, "until": route[1]["until"], "path": f"/s/{cfg['token']}/"}


def principal(headers) -> dict:
    """X-MS-CLIENT-PRINCIPAL: base64 JSON {auth_typ, claims: [{typ, val}]} that Azure adds after sign-in."""
    raw = (headers.get("X-MS-CLIENT-PRINCIPAL") or "").strip()
    try:
        data = json.loads(base64.b64decode(raw + "=" * (-len(raw) % 4)))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def signed_in(headers) -> tuple:
    """(provider, account) Azure signed in, both lowercased; account '' when there is none to trust.
    GitHub: the login (unique, cannot be taken) from the claims, never X-MS-CLIENT-PRINCIPAL-NAME, which can hold
    the display name anyone can set to anything. Others (Microsoft): X-MS-CLIENT-PRINCIPAL-NAME.
    Azure strips these headers from outside requests, so they come only from its sign-in."""
    info = principal(headers)
    provider = (headers.get("X-MS-CLIENT-PRINCIPAL-IDP") or info.get("auth_typ") or "").strip().lower()
    if provider == "github":
        for claim in info.get("claims") or []:
            if isinstance(claim, dict) and str(claim.get("typ", "")).lower().endswith("github:login"):
                return provider, str(claim.get("val", "")).strip().lower()
        return provider, ""
    return provider, (headers.get("X-MS-CLIENT-PRINCIPAL-NAME") or "").strip().lower()


def denied_message(who: str, provider: str = "") -> str:
    """Why a public request was refused, naming the account Azure signed in (so a wrong list is obvious)."""
    if not who:
        if provider:
            return f"已經用 {provider} 登入，但 Azure 沒有給出可以信任的帳號名稱"
        return "需要先登入（Azure 內建登入）"
    return f"你登入的{f' {provider} ' if provider else ''}帳號是「{who}」，不在允許名單內（COACH_LOG_ALLOWED_USERS）"


def denied_page(who: str, provider: str = "") -> str:
    """The same message as a small page for browsers, with a way to sign out and switch accounts."""
    from html import escape
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            "<title>Coach Log：沒有權限</title>"
            "<body style='font-family:system-ui,sans-serif;max-width:34rem;margin:3rem auto;padding:0 1rem;line-height:1.6'>"
            f"<h1 style='font-size:1.3rem'>沒有權限</h1><p>{escape(denied_message(who, provider))}</p>"
            "<p><a href='/.auth/logout?post_logout_redirect_uri=/'>登出，換一個帳號</a></p></body>")


SESSION = sync.GarminSession(DATA)


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1))


def rebuild() -> dict:
    site = build.build(DATA, "real", log=lambda *_: None)
    out = build.default_out("real")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(site, ensure_ascii=False, indent=1) + "\n")
    return site


def latest_scored(site: dict):
    for a in site["activities"]:
        execution = site["details"].get(str(a["id"]), {}).get("execution")
        if a["kind"] == "run" and execution:
            return a, execution
    return None, None


def notify(site: dict, activity_ids) -> list:
    """LINE message for each listed run that has an execution score; errors are reported, not raised."""
    if not notify_line.configured():
        return []
    sent = []
    url = os.environ.get("COACH_LOG_PUBLIC_URL")
    by_id = {str(a["id"]): a for a in site["activities"]}
    for aid in activity_ids:
        execution = site["details"].get(str(aid), {}).get("execution")
        if execution and str(aid) in by_id:
            try:
                how = notify_line.send(DATA, [notify_line.run_message(by_id[str(aid)], execution, url)])
                sent.append({"activity_id": aid, "sent": how})
            except notify_line.LineError as e:
                sent.append({"activity_id": aid, "error": str(e)})
    return sent


FRESH_HOURS = 24  # LINE and automatic reviews only for runs that just finished


def recent_runs(site: dict, activity_ids, now, hours: int = FRESH_HOURS) -> list:
    """The new runs that started within `hours` of now. A first sync (a new account, a fresh online copy)
    finds two weeks of runs that are all "new": score and show them, but do not push one LINE message
    (or pay for one AI review) per old run. 10/15: the first online sync sent six at once."""
    import datetime as dt
    start = {str(a["id"]): a.get("start_local") for a in site["activities"]}
    keep = []
    for aid in activity_ids:
        try:
            began = dt.datetime.fromisoformat(start.get(str(aid)) or "").replace(tzinfo=now.tzinfo)
        except ValueError:
            continue
        if dt.timedelta(0) <= now - began <= dt.timedelta(hours=hours):
            keep.append(aid)
    return keep


def remember_line(sent: list, why: str) -> None:
    if not sent:
        return
    state = load_state()
    state["last_line"] = {"at": sync.stamp(sync.now_local()), "why": why,
                          "results": [{"activity_id": s["activity_id"], "sent": s.get("sent"), "error": s.get("error")} for s in sent]}
    save_state(state)


def _publish(make) -> dict:
    """Write one AI insight, rebuild, and drop it again if build.py rejects it."""
    try:
        path = make()
    except (ai.AIError, Exception) as e:  # one failed briefing must not stop the sync or LINE
        return {"error": str(e)}
    try:
        rebuild()
    except build.BuildError as e:
        path.unlink()
        rebuild()
        return {"error": str(e)}
    return {"saved": path.name}


def auto_ai(site: dict, new_runs) -> list:
    """With 「AI 自動解說」 on: pre-run briefings for today/tomorrow, post-run reviews for new runs."""
    if not (ai.configured() and (load_state().get("auto_ai") or {}).get("enabled")):
        return []
    runs, snapshots = ai.todo(site, new_runs, sync.now_local().date().isoformat())
    done = []
    for sid in snapshots:
        done.append({"snapshot_id": sid, **_publish(lambda: ai.generate_pre(site, sid, DATA))})
    for aid in runs:
        done.append({"activity_id": aid, **_publish(lambda: ai.generate(site, aid, DATA / "insights"))})
    return done


def run_sync(why: str) -> dict:
    """Fetch from Garmin, rebuild, push LINE for new scored runs from the last day, then the automatic AI
    briefings (after LINE, so the notification is not held up). The caller holds LOCK."""
    result = sync.sync(SESSION, DATA, log=lambda line: sys.stderr.write(line + "\n"))
    site = rebuild()
    fresh = recent_runs(site, result["new_runs"], sync.now_local())
    result["older_runs_not_notified"] = len(result["new_runs"]) - len(fresh)
    result["notified"] = notify(site, fresh)
    result["trigger"] = why
    remember_line(result["notified"], f"{why}後通知")
    result["ai"] = auto_ai(site, fresh)
    state = load_state()
    state["last_sync"] = result
    save_state(state)
    return result


def run_backfill() -> None:
    """In the background: years of activity lists and 90 nights of HRV, then rebuild. The caller holds LOCK;
    it is released here. Progress is in server_state (`backfill`), which the sync page polls."""
    started = sync.stamp(sync.now_local())
    try:
        state = load_state()
        state["backfill"] = {"running": True, "started_at": started}
        save_state(state)
        try:
            outcome = sync.backfill(SESSION, DATA, log=lambda line: sys.stderr.write(line + "\n"))
            rebuild()
        except Exception as e:  # shown on the page; Garmin rate limiting is the usual one
            traceback.print_exc()
            outcome = {"error": f"{type(e).__name__}: {e}"[:300]}
        state = load_state()
        state["backfill"] = {**outcome, "running": False, "started_at": started, "finished_at": sync.stamp(sync.now_local())}
        save_state(state)
    finally:
        LOCK.release()


def auto_sync_loop(stop: threading.Event) -> None:
    """While the server runs: every minute, sync if automatic sync is on and due."""
    while not stop.wait(60):
        state = load_state()
        if not sync.auto_sync_due(state, sync.now_local(), AUTO_MINUTES):
            continue
        try:
            logged_in = SESSION.client is not None or SESSION.has_tokens()
        except OSError:
            logged_in = False
        if not logged_in or not LOCK.acquire(blocking=False):
            continue
        try:
            state.setdefault("auto_sync", {})["last_attempt"] = sync.stamp(sync.now_local())
            save_state(state)
            run_sync("自動同步")
            state = load_state()
            state["auto_sync"].pop("last_error", None)
            save_state(state)
        except Exception as e:  # keep the loop alive; show the reason on the page
            state = load_state()
            state.setdefault("auto_sync", {})["last_error"] = f"{sync.stamp(sync.now_local())} {type(e).__name__}: {e}"[:300]
            save_state(state)
        finally:
            LOCK.release()


class Handler(SimpleHTTPRequestHandler):
    # HTTP/1.1 keep-alive: Azure's sign-in proxy reuses connections, and with HTTP/1.0 (closed after every
    # response) about a third of a page's parallel module loads came back 500 (10/15). POSTs still close the
    # connection after replying, so a request body a route never read cannot be taken for the next request.
    protocol_version = "HTTP/1.1"
    timeout = 600  # seconds an idle keep-alive connection may wait; longer than the proxy keeps one

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "site"), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Referrer-Policy", "same-origin")  # a share link's token never leaves in a Referer
        if self.command == "POST":
            self.send_header("Connection", "close")
        super().end_headers()

    def log_message(self, fmt, *args):  # keep the terminal quiet except for API calls
        if self.path.startswith(("/api", "/webhook")):
            sys.stderr.write(f"{self.command} {self.path.split('?')[0]} → {args[1] if len(args) > 1 else ''}\n")

    # ── helpers ──
    def reply(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def json_body(self) -> dict:
        raw = self.body()
        return json.loads(raw) if raw else {}

    # ── routes ──
    def denied(self) -> bool:
        path = urlparse(self.path).path
        if PUBLIC and path in OPEN_PATHS and any(k.lower().startswith("x-ms-client-principal") for k in self.headers.keys()):
            sys.stderr.write(f"  ! 警告：免登入路徑 {path} 收到登入標頭，Azure 沒有清掉外部送來的 X-MS-CLIENT-PRINCIPAL*\n")
        if access_ok(path, self.headers, PUBLIC, os.environ.get("COACH_LOG_ALLOWED_USERS", "")):
            return False
        provider, who = signed_in(self.headers)
        label = " ".join(x for x in (provider, "帳號", who) if x) if who else (f"{provider} 登入但沒有帳號名稱" if provider else "未登入")
        types = [c.get("typ") for c in principal(self.headers).get("claims") or [] if isinstance(c, dict)]
        sys.stderr.write(f"  ✗ 拒絕 {path}：{label}" + (f"（登入資訊欄位：{', '.join(map(str, types))}）" if types else "") + "\n")
        if "text/html" in (self.headers.get("Accept") or ""):
            body = denied_page(who, provider).encode()
            self.send_response(HTTPStatus.UNAUTHORIZED)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.reply(HTTPStatus.UNAUTHORIZED, {"error": denied_message(who, provider), "signed_in_as": who})
        return True

    def shared(self) -> bool:
        """Answer a /s/<token>/ request (True), or leave it to the signed-in routes (False)."""
        route = share_route(urlparse(self.path).path, load_share(), dt.datetime.now(TZ))
        if route is None:
            return False
        kind, value = route
        if kind == "file":
            self.path = value  # the query string is dropped; site/ files do not use it
            super().do_GET()
        elif kind == "status":
            self.reply(200, value)
        elif kind == "redirect":
            self.send_response(HTTPStatus.MOVED_PERMANENTLY)
            self.send_header("Location", value)
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            from html import escape
            why = value or "分享連結沒有提供這個檔案"
            body = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Coach Log</title>"
                    "<body style='font-family:system-ui,sans-serif;max-width:34rem;margin:3rem auto;padding:0 1rem;line-height:1.6'>"
                    f"<h1 style='font-size:1.3rem'>Coach Log</h1><p>{escape(why)}。</p></body>").encode()
            self.send_response(HTTPStatus.GONE if kind == "gone" else HTTPStatus.NOT_FOUND)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        return True

    def do_HEAD(self):
        # same rule as GET, but a refusal has no body: HEAD answers carry headers only, and a stray body on a
        # kept-alive connection would be read as the next response
        if access_ok(urlparse(self.path).path, self.headers, PUBLIC, os.environ.get("COACH_LOG_ALLOWED_USERS", "")):
            return super().do_HEAD()
        self.send_response(HTTPStatus.UNAUTHORIZED)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.shared() or self.denied():
            return
        url = urlparse(self.path)
        if url.path == "/api/health":
            return self.reply(200, {"ok": True})
        if url.path == "/api/status":
            return self.reply(200, self.status())
        if url.path == "/api/ai/check":
            return self.reply(200, ai.check_key())
        if url.path == "/api/line/check":
            if not notify_line.configured():
                return self.reply(400, {"error": "沒有設定 LINE_CHANNEL_ACCESS_TOKEN"})
            return self.reply(200, notify_line.check(DATA))
        if url.path == "/api/ai/prompt":
            query = parse_qs(url.query)
            aid = (query.get("activity_id") or [""])[0]
            sid = (query.get("snapshot_id") or [""])[0]
            try:
                site = json.loads(build.default_out("real").read_text())
                if sid:
                    return self.reply(200, {"prompt": ai.prompt_text_pre(site, sid, DATA)})
                return self.reply(200, {"prompt": ai.prompt_text(site, aid)})
            except (ai.AIError, StopIteration, KeyError) as e:
                return self.reply(400, {"error": str(e) or "找不到這筆活動"})
        return super().do_GET()

    def do_POST(self):
        if self.denied():
            return
        path = urlparse(self.path).path
        if path == "/webhook/line":
            return self.line_webhook()
        if self.headers.get("X-Coach-Log") != "1":
            return self.reply(HTTPStatus.FORBIDDEN, {"error": "missing X-Coach-Log header"})
        try:
            if path == "/api/garmin/login":
                data = self.json_body()
                return self.reply(200, {"status": SESSION.start(data.get("email", ""), data.get("password", ""))})
            if path == "/api/garmin/mfa":
                return self.reply(200, {"status": SESSION.mfa(self.json_body().get("code", ""))})
            if path == "/api/garmin/logout":
                SESSION.logout()
                return self.reply(200, {"status": "ok"})
            if path == "/api/sync":
                return self.sync()
            if path == "/api/sync/history":
                if not LOCK.acquire(blocking=False):
                    return self.reply(HTTPStatus.CONFLICT, {"error": "同步正在進行中，等一下再按"})
                try:
                    threading.Thread(target=run_backfill, daemon=True).start()
                except Exception:
                    LOCK.release()
                    raise
                return self.reply(HTTPStatus.ACCEPTED, {"started": True})
            if path == "/api/ai/auto":
                state = load_state()
                state.setdefault("auto_ai", {})["enabled"] = bool(self.json_body().get("enabled"))
                save_state(state)
                return self.reply(200, {"auto_ai": state["auto_ai"]})
            if path == "/api/sync/auto":
                state = load_state()
                state.setdefault("auto_sync", {}).update(enabled=bool(self.json_body().get("enabled")), minutes=AUTO_MINUTES)
                save_state(state)
                return self.reply(200, {"auto_sync": state["auto_sync"]})
            if path == "/api/ai/key":
                key = (self.json_body().get("key") or "").strip()
                result = ai.check_key(key)
                if result["problems"] or result["api"] != "ok":
                    return self.reply(400, {"error": "；".join(result["problems"]) or result["api"], "check": result})
                envfile.save(ENV_FILE, "ANTHROPIC_API_KEY", key)
                return self.reply(200, {"saved": True, "tail": result["tail"]})
            if path == "/api/line/test":
                site = json.loads(build.default_out("real").read_text())
                activity, _ = latest_scored(site)
                if not activity:
                    return self.reply(400, {"error": "還沒有有執行分數的跑步"})
                sent = notify(site, [activity["id"]])
                remember_line(sent, "測試通知")
                return self.reply(200, {"sent": sent})
            if path == "/api/line/broadcast":
                if not notify_line.configured():
                    return self.reply(400, {"error": "沒有設定 LINE_CHANNEL_ACCESS_TOKEN"})
                site = json.loads(build.default_out("real").read_text())
                activity, execution = latest_scored(site)
                if not activity:
                    return self.reply(400, {"error": "還沒有有執行分數的跑步"})
                url = os.environ.get("COACH_LOG_PUBLIC_URL")
                how = notify_line.broadcast([notify_line.run_message(activity, execution, url)])
                remember_line([{"activity_id": activity["id"], "sent": how}], "廣播")
                return self.reply(200, {"sent": how})
            if path == "/api/share/create":
                days = self.json_body().get("days", 7)
                if not isinstance(days, int) or not 0 <= days <= 30:
                    return self.reply(400, {"error": "天數要是 0 到 30 的整數"})
                SHARE.parent.mkdir(parents=True, exist_ok=True)
                SHARE.write_text(json.dumps(new_share(days, dt.datetime.now(TZ))))
                try:
                    SHARE.chmod(0o600)  # like the other .secrets files; Azure Files sets its own mode
                except OSError:
                    pass
                return self.reply(200, share_info())
            if path == "/api/share/revoke":
                SHARE.unlink(missing_ok=True)
                return self.reply(200, share_info())
            if path == "/api/ai/review":
                return self.ai_review(self.json_body().get("activity_id"))
            if path == "/api/ai/preview":
                return self.ai_preview(self.json_body().get("snapshot_id"))
        except (sync.SyncError, notify_line.LineError, ai.AIError, build.BuildError) as e:
            return self.reply(400, {"error": str(e)})
        except Exception as e:  # unexpected: log the traceback here, show a short message on the page
            traceback.print_exc()
            return self.reply(500, {"error": f"{type(e).__name__}: {e}"})
        return self.reply(404, {"error": "not found"})

    def status(self) -> dict:
        try:
            logged_in = SESSION.client is not None or SESSION.has_tokens()
        except OSError:
            logged_in = False
        return {
            "mode": "server",
            "hosted": PUBLIC,  # online copy (Azure): the page says "Azure" where it would say "this computer"
            "garmin": {"logged_in": logged_in, "pending_mfa": SESSION._pending is not None, "account": SESSION.account()},
            "line": {"configured": notify_line.configured(), "recipients": len(notify_line.known_users(DATA)),
                     "user_id_set": bool(os.environ.get("LINE_USER_ID")), "public_url": os.environ.get("COACH_LOG_PUBLIC_URL")},
            "ai": {"configured": ai.configured(), "model": ai.MODEL},
            "last_sync": load_state().get("last_sync"),
            "last_line": load_state().get("last_line"),
            "auto_sync": {**(load_state().get("auto_sync") or {}), "minutes": AUTO_MINUTES},
            "auto_ai": load_state().get("auto_ai") or {},
            "backfill": load_state().get("backfill"),
            "share": share_info(),
        }

    def sync(self):
        if not LOCK.acquire(blocking=False):
            return self.reply(409, {"error": "同步正在進行中"})
        try:
            return self.reply(200, run_sync("手動同步"))
        finally:
            LOCK.release()

    def ai_review(self, activity_id):
        if not ai.configured():
            return self.reply(400, {"error": "沒有設定 Claude API 金鑰（ANTHROPIC_API_KEY）；可以改用「複製提示到你的 AI」"})
        with LOCK:
            site = json.loads(build.default_out("real").read_text())
            path = ai.generate(site, activity_id, DATA / "insights")
            try:
                rebuild()
            except build.BuildError:
                path.unlink()  # the review did not pass build.py's checks: do not keep it
                rebuild()
                raise
        return self.reply(200, {"saved": path.name})

    def ai_preview(self, snapshot_id):
        """Pre-run briefing for a Coach workout snapshot; dropped again if build.py rejects it."""
        if not ai.configured():
            return self.reply(400, {"error": "沒有設定 Claude API 金鑰（ANTHROPIC_API_KEY）；可以改用「複製提示到你的 AI」"})
        with LOCK:
            site = json.loads(build.default_out("real").read_text())
            path = ai.generate_pre(site, snapshot_id, DATA)
            try:
                rebuild()
            except build.BuildError:
                path.unlink()
                rebuild()
                raise
        return self.reply(200, {"saved": path.name})

    def line_webhook(self):
        raw = self.body()
        if not notify_line.verify_signature(raw, self.headers.get("X-Line-Signature", "")):
            return self.reply(HTTPStatus.FORBIDDEN, {"error": "bad signature"})
        for event in json.loads(raw).get("events", []):
            user = (event.get("source") or {}).get("userId")
            if user and event.get("type") in ("follow", "message"):
                notify_line.remember_user(DATA, user)
        return self.reply(200, {})


class Server(ThreadingHTTPServer):
    request_queue_size = 64  # the default 5 is too few when a page asks for every module at once


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--port", type=int, default=8130)
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 in a container, behind Azure sign-in only")
    a = p.parse_args(argv)
    global PUBLIC
    PUBLIC = a.host not in ("127.0.0.1", "localhost", "::1")
    if PUBLIC and os.environ.get("COACH_LOG_AUTH") != "azure":
        print("✗ 對外開放（--host 不是本機）時必須設定 COACH_LOG_AUTH=azure，並在 Azure 開啟內建登入；否則誰都看得到你的資料", file=sys.stderr)
        return 1
    if PUBLIC and not allowed_names(os.environ.get("COACH_LOG_ALLOWED_USERS", "")):
        print("✗ 對外開放時必須設定 COACH_LOG_ALLOWED_USERS（允許登入的 GitHub 帳號或 email，逗號分隔）；"
              "任何 GitHub 帳號都能通過 Azure 登入，沒有名單就等於誰都能進來", file=sys.stderr)
        return 1
    envfile.load(ENV_FILE)  # run_server.sh already sourced it locally; a container reads it here
    state = load_state() if STATE.exists() else {}
    if (state.get("backfill") or {}).get("running"):  # the server stopped halfway through one
        state["backfill"].update(running=False, error="伺服器重新啟動，回補中斷了；可以再按一次")
        save_state(state)
    if not DATA.exists():
        print(f"✗ {DATA} 不存在：這個伺服器只服務本機的真實資料", file=sys.stderr)
        return 1
    if not build.default_out("real").exists():
        try:  # first start in a fresh container: build the site from whatever data is mounted
            rebuild()
        except build.BuildError as e:
            print(f"! 第一次建置失敗：{e}", file=sys.stderr)
    server = Server((a.host, a.port), Handler)
    print(f"Coach Log → http://localhost:{a.port}  （Ctrl+C 結束）")
    print(f"  LINE：{'已設定' if notify_line.configured() else '未設定（LINE_CHANNEL_ACCESS_TOKEN）'}　"
          f"AI：{'已設定' if ai.configured() else '未設定（ANTHROPIC_API_KEY）'}")
    try:
        stop = threading.Event()
        threading.Thread(target=auto_sync_loop, args=(stop,), daemon=True).start()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
