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

API = "https://api.line.me/v2/bot/message"


class LineError(Exception):
    pass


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
        os.chmod(f, 0o600)


def verify_signature(body: bytes, signature: str) -> bool:
    secret = os.environ.get("LINE_CHANNEL_SECRET")
    if not secret or not signature:
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature)


def run_message(activity: dict, execution: dict, url: str | None = None) -> dict:
    """Flex bubble: score, one-line verdict, the first point to note, weather; altText for the watch."""
    tone = "#1d7a45" if execution["score"] >= 75 else "#9a5b00" if execution["score"] >= 60 else "#b3332c"
    date = f"{int(activity['date'][5:7])}/{int(activity['date'][8:10])}"
    point = (execution["attention"] or execution["good"] or [""])[0]
    body = [
        {"type": "box", "layout": "baseline", "contents": [
            {"type": "text", "text": f"{date} {execution.get('workout') or activity['name']}", "weight": "bold", "size": "md", "flex": 3},
            {"type": "text", "text": f"{execution['score']}%｜{execution['grade']}", "weight": "bold", "size": "lg", "color": tone, "align": "end", "flex": 3},
        ]},
        {"type": "text", "text": execution["headline"], "weight": "bold", "wrap": True, "margin": "md"},
        {"type": "text", "text": point, "wrap": True, "size": "sm", "color": "#52514e", "margin": "sm"},
    ]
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


def _post(path: str, payload: dict) -> None:
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
    if not token:
        raise LineError("沒有設定 LINE_CHANNEL_ACCESS_TOKEN")
    req = urllib.request.Request(f"{API}/{path}", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=15):
            pass
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise LineError(f"LINE 回應 {e.code}：{detail}") from None
    except urllib.error.URLError as e:
        raise LineError(f"連不到 LINE：{e.reason}") from None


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
