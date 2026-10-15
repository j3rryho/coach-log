"""LINE notifications for a finished run (Messaging API, standard library only).

Configuration comes from environment variables, never from files in the repo:
  LINE_CHANNEL_ACCESS_TOKEN  required to send
  LINE_CHANNEL_SECRET        required to accept webhook events (signature check)
  LINE_USER_ID               optional: send to this user (your own ID is on the channel's Basic settings page)
  COACH_LOG_PUBLIC_URL       optional: base URL the phone can open; adds a "看詳細" button

Recipients who add the bot as a friend are remembered (from the webhook) in
data/real/.secrets/line_users.json. With no recipient at all, the message is broadcast
to every friend of the bot. The watch shows the notification text (LINE's altText).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from envfile import private

API = "https://api.line.me/v2/bot/message"


class LineError(Exception):
    def __init__(self, message: str, status=None):
        super().__init__(message)
        self.status = status


def configured() -> bool:
    return bool(os.environ.get("LINE_CHANNEL_ACCESS_TOKEN"))


def users_file(data_dir: Path) -> Path:
    return data_dir / ".secrets" / "line_users.json"


def known_users(data_dir: Path) -> list:
    f = users_file(data_dir)
    return json.loads(f.read_text()) if f.exists() else []


def remember_user(data_dir: Path, user_id: str) -> None:
    users = known_users(data_dir)
    if user_id not in users:
        f = users_file(data_dir)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(users + [user_id]))
        private(f)


def verify_signature(body: bytes, signature: str) -> bool:
    secret = os.environ.get("LINE_CHANNEL_SECRET")
    if not secret or not signature:
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature)


def run_message(activity: dict, execution: dict, url: str | None = None) -> dict:
    """Flex bubble: score (and Garmin's), one-line verdict, the numbers behind it, weather; altText for the watch."""
    tone = "#1d7a45" if execution["score"] >= 75 else "#9a5b00" if execution["score"] >= 60 else "#b3332c"
    date = f"{int(activity['date'][5:7])}/{int(activity['date'][8:10])}"
    point = execution.get("focus") or ""
    body = [
        {"type": "box", "layout": "baseline", "contents": [
            {"type": "text", "text": f"{date} {execution.get('workout') or activity['name']}", "weight": "bold", "size": "md", "flex": 3},
            {"type": "text", "text": f"{execution['score']}%｜{execution['grade']}", "weight": "bold", "size": "lg", "color": tone, "align": "end", "flex": 3},
        ]},
    ]
    if execution.get("garmin_score") is not None:
        body.append({"type": "text", "text": f"Garmin 執行分數 {execution['garmin_score']}%", "size": "xs", "color": "#7a786f", "align": "end"})
    body.append({"type": "text", "text": execution["headline"], "weight": "bold", "wrap": True, "margin": "md"})
    if point:  # LINE rejects an empty text component
        body.append({"type": "text", "text": point, "wrap": True, "size": "sm", "color": "#52514e", "margin": "sm"})
    if execution.get("weather"):
        body.append({"type": "text", "text": execution["weather"], "wrap": True, "size": "xs", "color": "#7a786f", "margin": "md"})
    bubble = {
        "type": "bubble",
        "header": {"type": "box", "layout": "vertical", "contents": [
            {"type": "text", "text": "Coach Log · 跑後回報", "size": "xs", "color": "#7a786f"}]},
        "body": {"type": "box", "layout": "vertical", "contents": body},
    }
    if url:
        bubble["footer"] = {"type": "box", "layout": "vertical", "contents": [
            {"type": "button", "style": "link", "height": "sm",
             "action": {"type": "uri", "label": "看詳細", "uri": f"{url.rstrip('/')}/#/activity/{activity['id']}"}}]}
    return {"type": "flex", "altText": execution["line_text"][:400], "contents": bubble}


def _request(url: str, payload=None) -> dict:
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
    if not token:
        raise LineError("沒有設定 LINE_CHANNEL_ACCESS_TOKEN")
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    if payload is not None:
        data, headers["Content-Type"] = json.dumps(payload).encode(), "application/json"
    req = urllib.request.Request(url, data=data, method="POST" if payload is not None else "GET", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise LineError(f"LINE 回應 {e.code}：{detail}", e.code) from None
    except urllib.error.URLError as e:
        raise LineError(f"連不到 LINE：{e.reason}") from None
    return json.loads(body) if body else {}


def _post(path: str, payload: dict) -> None:
    _request(f"{API}/{path}", payload)


def check(data_dir: Path) -> dict:
    """Read-only checks along the path to the phone; sends nothing.

    token → bot info (name, add-friend link); each recipient → profile (404 = not a friend, or
    blocked, or an ID from another provider); this month's message quota and usage."""
    out = {"token": "ok", "bot": None, "recipients": [], "quota": None}
    try:
        info = _request("https://api.line.me/v2/bot/info")
    except LineError as e:
        out["token"] = str(e)
        return out
    basic = info.get("basicId")
    out["bot"] = {"name": info.get("displayName"), "basic_id": basic, "chat_mode": info.get("chatMode"),
                  "add_friend_url": f"https://line.me/R/ti/p/{basic}" if basic else None}
    targets = [("LINE_USER_ID", os.environ.get("LINE_USER_ID"))] + [("加好友的人", u) for u in known_users(data_dir)]
    for source, user in targets:
        if not user:
            continue
        item = {"source": source, "id_tail": user[-4:]}
        if not (user.startswith("U") and len(user) == 33):
            item["status"] = "bad_format"
        else:
            try:
                profile = _request(f"https://api.line.me/v2/bot/profile/{user}")
                item.update(status="friend", name=profile.get("displayName"))
            except LineError as e:
                item["status"] = "not_friend" if e.status == 404 else str(e)
        out["recipients"].append(item)
    try:
        quota = _request(f"{API}/quota")
        used = _request(f"{API}/quota/consumption")
        out["quota"] = {"type": quota.get("type"), "limit": quota.get("value"), "used": used.get("totalUsage")}
    except LineError as e:
        out["quota"] = {"error": str(e)}
    return out


def broadcast(messages: list) -> str:
    """Every friend of the bot (for a room full of people who just added it)."""
    _post("broadcast", {"messages": messages})
    return "broadcast"


def send(data_dir: Path, messages: list) -> str:
    """Push to LINE_USER_ID and remembered friends; broadcast when there is nobody to address."""
    targets = [u for u in [os.environ.get("LINE_USER_ID")] + known_users(data_dir) if u]
    targets = list(dict.fromkeys(targets))
    if not targets:
        _post("broadcast", {"messages": messages})
        return "broadcast"
    for user in targets:
        _post("push", {"to": user, "messages": messages})
    return f"push×{len(targets)}"
