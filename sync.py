"""Pull new Garmin data into data/real/raw/<YYYY-MM-DD>-sync/ for build.py.

Read-only on Garmin's side: only get_* and download calls, never set/create/delete/schedule.
Needs the project venv (python-garminconnect, fitparse); build.py itself stays standard-library.

Every Garmin reply is saved twice:
  <name>.raw.json   the reply exactly as python-garminconnect returned it (capture "sync_raw")
  <name>.json       the same data converted to the shape build.py already reads from garmin_mcp
                    (capture "sync_converted", the manifest note names its raw file)
so the build does not care whether a day was captured through Claude Code + MCP or the web page.

Login tokens live in data/real/.secrets/garmin/ (gitignored with the rest of data/real/).
The password is passed to Garmin once and never written anywhere.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER = "coach-log sync (python-garminconnect)"
TZ = dt.timezone(dt.timedelta(hours=8))
FIT_TYPES = ("session", "lap", "zones_target", "workout", "workout_step")
# precise location never leaves the FIT file: drop every position field before saving
# (lap/session also repeat start/end positions in undocumented fields 27–30)
POSITION_UNKNOWN = {"unknown_27", "unknown_28", "unknown_29", "unknown_30"}


def is_private(message_name: str, field_name: str) -> bool:
    return "position" in field_name or (message_name in ("lap", "session") and field_name in POSITION_UNKNOWN)


class SyncError(Exception):
    pass


def now_local() -> dt.datetime:
    return dt.datetime.now(TZ)


def stamp(t: dt.datetime) -> str:
    return t.isoformat(timespec="minutes")


# ── Login (tokens only; the password is never stored) ──────────────────

def token_dir(data_dir: Path) -> Path:
    path = data_dir / ".secrets" / "garmin"
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    os.chmod(path, 0o700)
    return path


class GarminSession:
    """One Garmin login for this local server. MFA is a two-step login: start → code."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.client = None
        self._pending = None  # (Garmin, client_state) while waiting for an MFA code

    def _store(self) -> str:
        return str(token_dir(self.data_dir))

    def has_tokens(self) -> bool:
        return any(token_dir(self.data_dir).iterdir())

    def resume(self):
        """Log in from saved tokens; None when there are none or Garmin rejects them."""
        if self.client:
            return self.client
        if not self.has_tokens():
            return None
        from garminconnect import Garmin

        client = Garmin()
        try:
            client.login(self._store())
        except Exception as e:  # rejected or expired tokens: ask the user to log in again
            raise SyncError(f"已儲存的 Garmin 登入已失效，請重新登入（{type(e).__name__}）") from None
        self.client = client
        return client

    def start(self, email: str, password: str) -> str:
        """Returns "ok" or "needs_mfa"."""
        from garminconnect import Garmin

        client = Garmin(email=email, password=password, return_on_mfa=True)
        try:
            status, state = client.login()
        except Exception as e:
            raise SyncError(f"Garmin 登入失敗（{type(e).__name__}）：請確認帳號密碼；太頻繁登入也可能被暫時擋下") from None
        if status == "needs_mfa":
            self._pending = (client, state)
            return "needs_mfa"
        self._finish(client)
        return "ok"

    def mfa(self, code: str) -> str:
        if not self._pending:
            raise SyncError("沒有等待驗證碼的登入，請重新登入")
        client, state = self._pending
        try:
            client.resume_login(state, code.strip())
        except Exception as e:
            raise SyncError(f"驗證碼錯誤或已過期（{type(e).__name__}）") from None
        self._pending = None
        self._finish(client)
        return "ok"

    def _finish(self, client):
        client.client.dump(self._store())
        for f in token_dir(self.data_dir).iterdir():
            os.chmod(f, 0o600)
        self.client = client

    def logout(self):
        self.client = None
        self._pending = None
        for f in token_dir(self.data_dir).iterdir():
            f.unlink()


# ── Converters: python-garminconnect reply → the shape build.py reads ──

def _f_to_c(value):
    return None if value is None else round((value - 32) * 5 / 9, 1)


def _type_key(value):
    return value.get("typeKey") if isinstance(value, dict) else value


def convert_activities(raw: list, start: str, end: str) -> dict:
    """get_activities_by_date: Garmin's activity list → garmin_mcp's summary shape."""
    out = []
    for a in raw:
        out.append({
            "id": a.get("activityId"),
            "name": a.get("activityName"),
            "type": _type_key(a.get("activityType")),
            "event_type": _type_key(a.get("eventType")),
            "start_time": a.get("startTimeLocal"),
            "distance_meters": a.get("distance"),
            "duration_seconds": a.get("duration"),
            "calories": a.get("calories"),
            "avg_hr_bpm": a.get("averageHR"),
            "max_hr_bpm": a.get("maxHR"),
            "steps": a.get("steps"),
            "elevation_gain_meters": a.get("elevationGain"),
            "elevation_loss_meters": a.get("elevationLoss"),
        })
    return {"count": len(out), "page": 0, "page_size": len(out), "has_more": False,
            "date_range": {"start": start, "end": end}, "activities": out}


def convert_activity(raw: dict) -> dict:
    """get_activity: only the fields build.py reads (training effect, load, RPE, feel)."""
    s = raw.get("summaryDTO") or {}
    return {
        "id": raw.get("activityId"),
        "name": raw.get("activityName"),
        "training_effect": s.get("trainingEffect"),
        "anaerobic_training_effect": s.get("anaerobicTrainingEffect"),
        "training_effect_label": s.get("trainingEffectLabel"),
        "training_load": s.get("activityTrainingLoad"),
        "workout_rpe": s.get("directWorkoutRpe"),
        "workout_feel": s.get("directWorkoutFeel"),
    }


def convert_weather(raw: dict, activity_id) -> dict:
    """get_activity_weather: Garmin reports °F and mph; build.py reads °C and km/h."""
    wind = raw.get("windSpeed")
    station = raw.get("weatherStationDTO") or {}
    return {
        "activity_id": activity_id,
        "temperature": _f_to_c(raw.get("temp")),
        "temperature_unit": "C",
        "apparent_temperature": _f_to_c(raw.get("apparentTemp")),
        "dew_point": _f_to_c(raw.get("dewPoint")),
        "humidity_percent": raw.get("relativeHumidity"),
        "wind_speed": None if wind is None else round(wind * 1.609344),
        "wind_speed_unit": "km/h",
        "wind_direction_degrees": raw.get("windDirection"),
        "wind_direction_compass": (raw.get("windDirectionCompassPoint") or "").lower() or None,
        "station_name": station.get("name"),
        "issue_time": raw.get("issueDate"),
    }


def _json_value(value):
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_json_value(v) for v in value]
    if isinstance(value, bytes):
        return value.hex()
    return value


def fit_messages(fit_bytes: bytes, activity_id) -> dict:
    """Decode an original FIT file into the same message/field JSON garmin_mcp returns.

    Only session, lap, zones_target, workout and workout_step are kept; position fields are dropped."""
    import fitparse

    fit = fitparse.FitFile(io.BytesIO(fit_bytes))
    counts, kept, messages = {}, {}, []
    for message in fit.get_messages():
        name = message.name
        counts[name] = counts.get(name, 0) + 1
        if name not in FIT_TYPES:
            continue
        fields = [
            {"name": f.name, "value": _json_value(f.value), "definition_number": f.def_num,
             "raw_value": _json_value(f.raw_value), "units": f.units}
            for f in message.fields
            if not is_private(name, f.name)
        ]
        messages.append({"message_index": len(messages), "type_index": kept.get(name, 0), "type": name, "fields": fields})
        kept[name] = kept.get(name, 0) + 1
    return {"activity_id": activity_id, "source": "garmin_original_fit", "fit_size_bytes": len(fit_bytes),
            "message_counts": counts, "returned_message_counts": kept, "messages": messages}


def fit_from_zip(blob: bytes) -> bytes:
    """download_activity(ORIGINAL) returns a zip holding one .fit file."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".fit")]
        if not names:
            raise SyncError("Garmin 回傳的壓縮檔裡沒有 FIT 檔")
        return z.read(names[0])


# ── Saving snapshots ───────────────────────────────────────────────────

def _register(folder: Path, name: str, doc, tool: str, args: dict, fetched: str, capture: str, note=None) -> bool:
    """Write + register one snapshot. False when an identical file is already registered."""
    sys_path = str(ROOT / "scripts")
    import sys

    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    import add_snapshot

    path = folder / name
    text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        if path.read_text() == text:
            return False
        raise SyncError(f"{path.name} 已存在且內容不同；舊快照不覆蓋")
    path.write_text(text)
    add_snapshot.add(path, tool, args, fetched, capture, SERVER, note)
    return True


def _save_pair(folder, base, raw, converted, tool, args, fetched) -> bool:
    raw_name, name = f"{base}.raw.json", f"{base}.json"
    added = _register(folder, raw_name, raw, f"gc:{tool}", args, fetched, "sync_raw")
    _register(folder, name, converted, tool, args, fetched, "sync_converted", note=f"由 sync.py 從 {raw_name} 轉換")
    return added


# ── Sync ───────────────────────────────────────────────────────────────

def known_ids(data_dir: Path, tool: str) -> set:
    ids = set()
    for manifest in (data_dir / "raw").glob("*/manifest.json"):
        for e in json.loads(manifest.read_text())["files"]:
            if e["tool"] == tool and "activity_id" in e["args"]:
                ids.add(str(e["args"]["activity_id"]))
    return ids


def sync(session: GarminSession, data_dir: Path, days: int = 14, log=print) -> dict:
    """Fetch the last `days` days: activity list, then summary + weather + FIT for runs not yet saved."""
    client = session.resume()
    if client is None:
        raise SyncError("還沒有登入 Garmin")
    t = now_local()
    fetched = stamp(t)
    end = t.date().isoformat()
    start = (t.date() - dt.timedelta(days=days - 1)).isoformat()
    folder = data_dir / "raw" / f"{end}-sync"
    folder.mkdir(parents=True, exist_ok=True)
    tag = t.strftime("%H%M")

    raw_list = client.get_activities_by_date(start, end)
    _save_pair(folder, f"get_activities_by_date.{start}_{end}.{tag}", raw_list,
               convert_activities(raw_list, start, end), "get_activities_by_date",
               {"start_date": start, "end_date": end}, fetched)

    runs = [a for a in raw_list if "running" in (_type_key(a.get("activityType")) or "")]
    have_fit = known_ids(data_dir, "get_activity_fit_messages")
    have_summary = known_ids(data_dir, "get_activity")
    have_weather = known_ids(data_dir, "get_activity_weather")
    new = []
    for a in runs:
        aid = a["activityId"]
        args = {"activity_id": aid}
        if str(aid) not in have_summary:
            raw = client.get_activity(aid)
            _save_pair(folder, f"get_activity.{aid}", raw, convert_activity(raw), "get_activity", args, fetched)
        if str(aid) not in have_weather:
            try:
                raw = client.get_activity_weather(aid)
            except Exception as e:  # some activities (treadmill) have no weather
                log(f"  {aid} 沒有天氣資料（{type(e).__name__}）")
            else:
                if raw:
                    _save_pair(folder, f"get_activity_weather.{aid}", raw, convert_weather(raw, aid),
                               "get_activity_weather", args, fetched)
        if str(aid) not in have_fit:
            from garminconnect import Garmin

            blob = client.download_activity(aid, dl_fmt=Garmin.ActivityDownloadFormat.ORIGINAL)
            doc = fit_messages(fit_from_zip(blob), aid)
            _register(folder, f"get_activity_fit_messages.{aid}.workout_lap_session.json", doc,
                      "get_activity_fit_messages", {"activity_id": aid, "message_types": list(FIT_TYPES)},
                      fetched, "sync_converted", note="由 sync.py 下載原始 FIT 後以 fitparse 解碼；已移除位置欄位")
            new.append(aid)
        log(f"  {aid} {a.get('activityName')}")
    return {"fetched_at": fetched, "range": [start, end], "activities": len(raw_list), "runs": len(runs),
            "new_runs": new, "folder": folder.name}
