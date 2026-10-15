"""Pull new Garmin data (activities, the Garmin Coach plan, races, nightly HRV, heart-rate zones) into data/real/raw/<YYYY-MM-DD>-sync/
for build.py; backfill() fetches years of activity lists into <YYYY-MM-DD>-history/.

Read-only on Garmin's side: only get_* / download calls and a GraphQL *query* (never a mutation); never set,
create, delete or schedule.
Needs the project venv (python-garminconnect, fitparse); build.py itself stays standard-library.

Every Garmin reply is saved twice:
  <name>.raw.json   the reply exactly as python-garminconnect returned it (capture "sync_raw")
  <name>.json       the same data converted to the shape build.py already reads from garmin_mcp
                    (capture "sync_converted", the manifest note names its raw file)
so the build does not care whether a day was captured through Claude Code + MCP or the web page.

Latitude / longitude keys are removed from every reply before it is saved (raw files included),
and position fields from the FIT file; `python sync.py --reconvert <folder> --units metric`
re-runs the converters on a folder's raw files after a converter fix.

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

from envfile import private

ROOT = Path(__file__).resolve().parent
SERVER = "coach-log sync (python-garminconnect)"
TZ = dt.timezone(dt.timedelta(hours=8))
FIT_TYPES = ("session", "lap", "zones_target", "workout", "workout_step")
# precise location never leaves the FIT file: drop every position field before saving
# (lap/session also repeat start/end positions in undocumented fields 27–30)
POSITION_UNKNOWN = {"unknown_27", "unknown_28", "unknown_29", "unknown_30"}


def is_private(message_name: str, field_name: str) -> bool:
    return "position" in field_name or (message_name in ("lap", "session") and field_name in POSITION_UNKNOWN)


def scrub(value):
    """Drop every latitude / longitude key from a JSON reply (start and end points sit there)."""
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items() if not any(w in k.lower() for w in ("latitude", "longitude"))}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    return value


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
    private(path.parent)
    private(path)
    return path


def account_file(data_dir: Path) -> Path:
    return data_dir / ".secrets" / "garmin_account.json"


class GarminSession:
    """One Garmin login for this local server. MFA is a two-step login: start → code.

    Logging in again keeps the current tokens until the new login succeeds, and refuses a
    different Garmin account: this server keeps one person's data (data/real)."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.client = None
        self._pending = None  # (Garmin, client_state) while waiting for an MFA code

    def _store(self) -> str:
        return str(token_dir(self.data_dir))

    def has_tokens(self) -> bool:
        return any(token_dir(self.data_dir).iterdir())

    def account(self):
        """{"display_name", "full_name"} of the account the tokens belong to, if known."""
        f = account_file(self.data_dir)
        return json.loads(f.read_text()) if f.exists() else None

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
        known = self.account()
        name = getattr(client, "display_name", None)
        if known and name and known.get("display_name") != name:
            raise SyncError(f"這台電腦已經連結另一個 Garmin 帳號（{known.get('full_name') or known['display_name']}）。"
                            "目前一台電腦只服務一位使用者；要換人請先按「登出並刪除登入憑證」。")
        client.client.dump(self._store())
        for f in token_dir(self.data_dir).iterdir():
            private(f)
        if name:
            f = account_file(self.data_dir)
            f.write_text(json.dumps({"display_name": name, "full_name": getattr(client, "full_name", None)}, ensure_ascii=False))
            private(f)
        self.client = client

    def logout(self):
        self.client = None
        self._pending = None
        for f in token_dir(self.data_dir).iterdir():
            f.unlink()
        account_file(self.data_dir).unlink(missing_ok=True)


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
    """get_activity: only the fields build.py reads (training effect, load, RPE, feel, and Garmin's
    own execution score for a workout, which garmin_mcp does not return)."""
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
        "workout_compliance_score": s.get("directWorkoutComplianceScore"),
    }


def convert_weather(raw: dict, activity_id, unit_system=None) -> dict:
    """get_activity_weather → garmin_mcp's shape. Temperatures always come in °F; wind already comes
    in the account's display unit (km/h for metric, mph for statute_us), as garmin_mcp documents.
    build.py reads °C and km/h. With an unknown unit system the wind speed is left out."""
    wind = raw.get("windSpeed")
    if wind is not None and unit_system == "statute_us":
        wind = round(wind * 1.609344)
    elif unit_system is None:
        wind = None
    station = raw.get("weatherStationDTO") or {}
    out = {
        "activity_id": activity_id,
        "temperature": _f_to_c(raw.get("temp")),
        "temperature_unit": "C",
        "apparent_temperature": _f_to_c(raw.get("apparentTemp")),
        "dew_point": _f_to_c(raw.get("dewPoint")),
        "humidity_percent": raw.get("relativeHumidity"),
        "wind_speed": wind,
        "wind_speed_unit": "km/h" if wind is not None else None,
        "wind_direction_degrees": raw.get("windDirection"),
        "wind_direction_compass": (raw.get("windDirectionCompassPoint") or "").lower() or None,
        "wind_gust": raw.get("windGust"),
        "weather_description": (raw.get("weatherTypeDTO") or {}).get("desc"),
        "station_id": station.get("id"),
        "station_name": station.get("name"),
        "issue_time": raw.get("issueDate"),
    }
    return {k: v for k, v in out.items() if v is not None}  # garmin_mcp leaves out empty values too


# Coach plan converters: ported from Taxuspt/garmin_mcp (MIT License, © 2025 Alexandre Domingues,
# garmin_mcp/workouts.py) so a web-page sync produces exactly the JSON the MCP tools returned.

COACH_QUERY = 'query{{trainingPlanScalar(calendarDate:"{date}", lang:"en-US", firstDayOfWeek:"monday")}}'


def _no_none(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


def _scheduled_workout(w: dict) -> dict:
    done = w.get("associatedActivityId") is not None
    out = {
        "date": w.get("scheduleDate"), "scheduled_workout_id": w.get("scheduledWorkoutId"),
        "workout_uuid": w.get("workoutUuid"), "workout_id": w.get("workoutId"),
        "training_plan_id": w.get("trainingPlanId"), "fbt_adaptive_plan_id": w.get("fbtAdaptivePlanId"),
        "tp_type": w.get("tpType"), "name": w.get("workoutName"), "sport": w.get("workoutType"), "completed": done,
    }
    if w.get("tpPlanName"):
        out["training_plan"] = w["tpPlanName"]
    if w.get("workoutPhrase"):
        out["workout_type"] = w["workoutPhrase"]
    if w.get("isRestDay"):
        out["is_rest_day"] = True
    if w.get("race"):
        out["is_race_day"] = True
    if w.get("estimatedDurationInSecs"):
        out["estimated_duration_seconds"] = w["estimatedDurationInSecs"]
    if w.get("estimatedDistanceInMeters"):
        out["estimated_distance_meters"] = w["estimatedDistanceInMeters"]
    if done:
        out["activity_id"] = w["associatedActivityId"]
    return _no_none(out)


def convert_coach_window(raw: dict, calendar_date: str):
    """trainingPlanScalar GraphQL reply → get_garmin_coach_workouts' JSON; None when there is no plan."""
    data = raw.get("data") if isinstance(raw, dict) else None
    scalar = (data or {}).get("trainingPlanScalar") if isinstance(data, dict) else None
    plans_raw = (scalar or {}).get("trainingPlanWorkoutScheduleDTOS") if isinstance(scalar, dict) else None
    if not isinstance(plans_raw, list):
        return None
    names, plans, workouts = [], [], []
    for plan in plans_raw:
        if not isinstance(plan, dict):
            continue
        name = plan.get("planName")
        if name and name not in names:
            names.append(name)
        details = plan.get("trainingPlanDetailsDTO") if isinstance(plan.get("trainingPlanDetailsDTO"), dict) else {}
        summary = _no_none({"name": name, "training_plan_id": plan.get("trainingPlanId"),
                            "classification": plan.get("trainingPlanClassification"), "training_type": details.get("trainingType")})
        if summary:
            plans.append(summary)
        workouts += [_scheduled_workout(w) for w in plan.get("workoutScheduleSummaries") or [] if isinstance(w, dict)]
    if not workouts:
        return None
    return _no_none({"date": calendar_date, "training_plans": names or None, "plans": plans or None,
                     "count": len(workouts), "workouts": workouts})


def _target(out: dict, step: dict, field: str, one: str, two: str, zone: str, prefix: str = "") -> None:
    kind = step.get(field) if isinstance(step.get(field), dict) else {}
    key = kind.get("workoutTargetTypeKey")
    if not key or key == "no.target":
        return
    out[f"{prefix}target_type"] = key
    if step.get(one) is not None:
        out[f"{prefix}target_value_low"] = step[one]
    if step.get(two) is not None:
        out[f"{prefix}target_value_high"] = step[two]
    if step.get(zone) is not None:
        out[f"{prefix}target_zone"] = step[zone]


def _workout_step(step: dict) -> dict:
    end = step.get("endCondition") or {}
    out = {"order": step.get("stepOrder"), "type": (step.get("stepType") or {}).get("stepTypeKey")}
    if step.get("description"):
        out["description"] = step["description"]
    if end.get("conditionTypeKey"):
        out["end_condition"] = end["conditionTypeKey"]
    if step.get("endConditionValue"):
        out["end_condition_value"] = step["endConditionValue"]
    _target(out, step, "targetType", "targetValueOne", "targetValueTwo", "zoneNumber")
    _target(out, step, "secondaryTargetType", "secondaryTargetValueOne", "secondaryTargetValueTwo", "secondaryZoneNumber", "secondary_")
    for field, key, name in (("strokeType", "strokeTypeKey", "stroke_type"), ("equipmentType", "equipmentTypeKey", "equipment_type"),
                             ("drillType", "drillTypeKey", "drill_type")):
        if isinstance(step.get(field), dict) and step[field].get(key):
            out[name] = step[field][key]
    if step.get("category"):
        out["category"] = step["category"]
    if step.get("exerciseName"):
        out["exercise_name"] = step["exerciseName"]
    if step.get("weightValue") is not None:
        out["weight_value"] = step["weightValue"]
        if (step.get("weightUnit") or {}).get("unitKey"):
            out["weight_unit"] = step["weightUnit"]["unitKey"]
    if step.get("type") == "RepeatGroupDTO":
        out["repeat_count"] = step.get("numberOfIterations")
        if step.get("workoutSteps"):
            out["steps"] = [_workout_step(x) for x in step["workoutSteps"]]
            out["step_count"] = len(step["workoutSteps"])
    return _no_none(out)


def convert_workout(raw: dict) -> dict:
    """Coach workout (fbt-adaptive endpoint) or library workout → get_workout_by_id's JSON."""
    out = {"id": raw.get("workoutId"), "uuid": raw.get("workoutUuid"), "name": raw.get("workoutName"),
           "sport": (raw.get("sportType") or {}).get("sportTypeKey"), "provider": raw.get("workoutProvider"),
           "created_date": raw.get("createdDate"), "updated_date": raw.get("updatedDate")}
    if raw.get("description"):
        out["description"] = raw["description"]
    duration = raw.get("estimatedDuration") or raw.get("estimatedDurationInSecs")
    distance = raw.get("estimatedDistance") or raw.get("estimatedDistanceInMeters")
    for key, value in (("estimated_duration_seconds", duration), ("estimated_distance_meters", distance),
                       ("avg_training_speed_mps", raw.get("avgTrainingSpeed")), ("workout_type", raw.get("workoutPhrase")),
                       ("training_effect_label", raw.get("trainingEffectLabel")),
                       ("estimated_training_effect", raw.get("estimatedTrainingEffect"))):
        if value:
            out[key] = value
    segments = raw.get("workoutSegments") or []
    if segments:
        out["segments"] = []
        for seg in segments:
            item = {"order": seg.get("segmentOrder"), "sport": (seg.get("sportType") or {}).get("sportTypeKey")}
            if seg.get("estimatedDurationInSecs"):
                item["estimated_duration_seconds"] = seg["estimatedDurationInSecs"]
            if seg.get("estimatedDistanceInMeters"):
                item["estimated_distance_meters"] = seg["estimatedDistanceInMeters"]
            if seg.get("workoutSteps"):
                item["steps"] = [_workout_step(x) for x in seg["workoutSteps"]]
                item["step_count"] = len(seg["workoutSteps"])
            out["segments"].append(_no_none(item))
        out["segment_count"] = len(segments)
    return _no_none(out)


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


RAW_NOTE = "python-garminconnect 的原始回應；經緯度欄位在存檔前已移除"


def _save_pair(folder, base, raw, converted, tool, args, fetched) -> bool:
    raw_name, name = f"{base}.raw.json", f"{base}.json"
    added = _register(folder, raw_name, scrub(raw), f"gc:{tool}", args, fetched, "sync_raw", note=RAW_NOTE)
    _register(folder, name, converted, tool, args, fetched, "sync_converted", note=f"由 sync.py 從 {raw_name} 轉換")
    return added


# ── Sync ───────────────────────────────────────────────────────────────

def known_ids(data_dir: Path, tool: str, capture=None, key="activity_id") -> set:
    ids = set()
    for manifest in (data_dir / "raw").glob("*/manifest.json"):
        for e in json.loads(manifest.read_text())["files"]:
            if e["tool"] == tool and key in e["args"] and capture in (None, e["capture"]):
                ids.add(str(e["args"][key]))
    return ids


def auto_sync_due(state: dict, now: dt.datetime, minutes: int = 15) -> bool:
    """Automatic sync is on and `minutes` have passed since the last sync *or attempt* (so a
    failing sync, e.g. Garmin rate limiting, is retried every `minutes`, not every check)."""
    auto = state.get("auto_sync") or {}
    if not auto.get("enabled"):
        return False
    times = [t for t in ((state.get("last_sync") or {}).get("fetched_at"), auto.get("last_attempt")) if t]
    if not times:
        return True
    last = max(dt.datetime.fromisoformat(t) for t in times)
    return now - last >= dt.timedelta(minutes=auto.get("minutes", minutes))


def unit_system(client):
    try:
        return client.get_unit_system()
    except Exception:  # unknown: the weather converter then leaves the wind speed out
        return None


def sync(session: GarminSession, data_dir: Path, days: int = 14, log=print) -> dict:
    """Fetch the last `days` days: activity list, then summary + weather + FIT for runs not yet saved;
    then the Garmin Coach plan from today on."""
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

    units = unit_system(client)
    raw_list = client.get_activities_by_date(start, end)
    _save_pair(folder, f"get_activities_by_date.{start}_{end}.{tag}", raw_list,
               convert_activities(raw_list, start, end), "get_activities_by_date",
               {"start_date": start, "end_date": end}, fetched)

    runs = [a for a in raw_list if "running" in (_type_key(a.get("activityType")) or "")]
    have_fit = known_ids(data_dir, "get_activity_fit_messages")
    # an MCP-era summary lacks Garmin's execution score, so runs without a synced one are fetched again
    have_summary = known_ids(data_dir, "get_activity", capture="sync_converted")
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
                    _save_pair(folder, f"get_activity_weather.{aid}", raw, convert_weather(raw, aid, units),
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
    try:
        coach = sync_coach(client, data_dir, folder, t.date(), fetched, tag, log)
    except Exception as e:  # no Coach plan, or Garmin changed the endpoint: activities are still saved
        log(f"  Coach 課表讀取失敗（{type(e).__name__}）")
        coach = {"error": f"Coach 課表讀取失敗（{type(e).__name__}）"}
    extras = {}
    for name, step in (("races", sync_races), ("hrv", sync_hrv), ("hr_zones", sync_hr_zones)):
        try:
            extras[name] = step(client, data_dir, folder, t, fetched, tag, log)
        except Exception as e:  # these pages are extras: the activities and the plan are already saved
            log(f"  {name} 讀取失敗（{type(e).__name__}）")
            extras[name] = {"error": f"{type(e).__name__}"}
    return {"fetched_at": fetched, "range": [start, end], "activities": len(raw_list), "runs": len(runs),
            "new_runs": new, "folder": folder.name, "coach": coach, **extras}


def sync_coach(client, data_dir: Path, folder: Path, today: dt.date, fetched: str, tag: str, log=print) -> dict:
    """Today's Garmin Coach window (today and the next days Garmin has generated, usually 7),
    plus the steps of every workout in it.

    Garmin does not keep past days in the window, so it is saved whenever it differs from the last
    saved window for the same days; an unchanged window is not saved again."""
    day = today.isoformat()
    raw = client.query_garmin_graphql({"query": COACH_QUERY.format(date=day)})
    window = convert_coach_window(raw, day)
    if window is None:
        return {"window": "none", "days": 0, "new_workouts": 0}
    dates = sorted(w["date"] for w in window["workouts"])
    previous = _latest_window(data_dir, dates)
    if previous is not None and previous.get("workouts") == window["workouts"]:
        status = "unchanged"
    else:
        _save_pair(folder, f"get_garmin_coach_workouts.{day}.{tag}", raw, window, "get_garmin_coach_workouts",
                   {"calendar_date": day}, fetched)
        status = "saved"
    have = known_ids(data_dir, "get_workout_by_id", key="workout_id")
    details = 0
    for w in window["workouts"]:
        wid = w.get("workout_uuid") or (str(w["workout_id"]) if w.get("workout_id") else None)
        if w.get("is_rest_day") or not wid or wid in have:
            continue
        raw = client.connectapi(f"workout-service/fbt-adaptive/{wid}") if "-" in wid else client.get_workout_by_id(int(wid))
        if raw:
            _save_pair(folder, f"get_workout_by_id.{wid}", raw, convert_workout(raw), "get_workout_by_id",
                       {"workout_id": wid}, fetched)
            have.add(wid)
            details += 1
            log(f"  Coach {w['date']} {w.get('name')}")
    return {"window": status, "days": len(dates), "first": dates[0], "last": dates[-1], "new_workouts": details}


def _latest_window(data_dir: Path, dates: list):
    """The last saved Coach window covering the same days."""
    best = None
    for manifest in (data_dir / "raw").glob("*/manifest.json"):
        for e in json.loads(manifest.read_text())["files"]:
            if e["tool"] != "get_garmin_coach_workouts":
                continue
            doc = json.loads((manifest.parent / e["file"]).read_text())
            if sorted(w["date"] for w in doc.get("workouts", [])) == dates and (best is None or e["fetched_at"] > best[0]):
                best = (e["fetched_at"], doc)
    return best[1] if best else None


# ── Races and nightly HRV: not every 15 minutes, they change at most once a day ──────────
# Converters ported from Taxuspt/garmin_mcp (MIT License, © 2025 Alexandre Domingues,
# garmin_mcp/calendar_events.py and training.py get_hrv_trend), so they write the JSON those tools returned.
RACES_EVERY = dt.timedelta(hours=24)
HRV_EVERY = dt.timedelta(hours=6)
RACE_DAYS = 365
HRV_NIGHTS = 30  # the first sync fills the last 30 nights; later ones only the nights since the last capture
_DISTANCE_UNIT_TO_METERS = {"meter": 1.0, "kilometer": 1000.0, "yard": 0.9144, "mile": 1609.344}


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _clean_str(value):
    return value.strip() or None if isinstance(value, str) else None


def _month_range(start: dt.date, end: dt.date):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _target_distance_meters(item: dict):
    target = _as_dict(item.get("completionTarget"))
    value, scale = target.get("value"), _DISTANCE_UNIT_TO_METERS.get(target.get("unit"))
    if target.get("unitType") != "distance" or not isinstance(value, (int, float)) or isinstance(value, bool) or scale is None:
        return None
    return float(value) * scale


def _goal_time_seconds(detail: dict):
    goal = _as_dict(_as_dict(detail.get("eventCustomization")).get("customGoal"))
    value = goal.get("value")
    if goal.get("unitType") != "time" or goal.get("unit") != "second" or not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return float(value)


def _event_detail_path(item: dict):
    """(key, connectapi path) of an event's detail, which holds the runner's own goal time."""
    event_id, uuid = item.get("id"), _clean_str(item.get("shareableEventUuid"))
    if isinstance(event_id, (int, str)) and not isinstance(event_id, bool):
        return str(event_id), f"/calendar-service/event/{event_id}"
    if uuid:
        return uuid, f"/calendar-service/event/{uuid}/shareable"
    return None, None


def convert_calendar_events(months: dict, details: dict, start: str, end: str) -> dict:
    """Garmin's monthly calendar feeds (+ event details) → get_calendar_events' shape: races and events only."""
    events, seen = [], set()
    for key in sorted(months):
        items = _as_dict(months[key]).get("calendarItems")
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or item.get("itemType") != "event":
                continue
            day = item.get("date")
            if not isinstance(day, str) or not start <= day <= end:
                continue
            seen_key = (item.get("shareableEventUuid"), item.get("title"), day)
            if seen_key in seen:  # an event can show up in two months' feeds
                continue
            seen.add(seen_key)
            detail = _as_dict(details.get(_event_detail_path(item)[0]))
            time = _as_dict(item.get("eventTimeLocal"))
            events.append({
                "title": item.get("title"), "date": day, "is_race": bool(item.get("isRace")),
                "primary_event": bool(item.get("primaryEvent")), "subscribed": bool(item.get("subscribed")),
                "distance_meters": _target_distance_meters(item), "goal_time_seconds": _goal_time_seconds(detail),
                "start_time_local": time.get("startTimeHhMm"), "time_zone": time.get("timeZoneId"),
                "location": _clean_str(item.get("location")), "url": item.get("url"), "event_uuid": item.get("shareableEventUuid"),
            })
    events.sort(key=lambda e: (e["date"], e["title"] or ""))
    return {"count": len(events), "date_range": {"start": start, "end": end}, "events": events}


def convert_hrv(nights: dict, start: str, end: str) -> dict:
    """{date: get_hrv_data reply or None} → get_hrv_trend's shape (nights without a value are left out)."""
    trend = []
    for date in sorted(nights):
        summary = _as_dict(_as_dict(nights[date]).get("hrvSummary"))
        entry = {"date": date}
        for field, key in (("lastNightAvg", "last_night_avg_hrv_ms"), ("weeklyAvg", "weekly_avg_hrv_ms"),
                           ("lastNight5MinHigh", "last_night_5min_high_hrv_ms")):
            if summary.get(field) is not None:
                entry[key] = round(summary[field], 1)
        if summary.get("status"):
            entry["status"] = summary["status"]
        if summary.get("feedbackPhrase"):
            entry["feedback"] = summary["feedbackPhrase"]
        if len(entry) > 1:
            trend.append(entry)
    values = [e["last_night_avg_hrv_ms"] for e in trend if "last_night_avg_hrv_ms" in e]
    return {"start_date": start, "end_date": end, "days_with_data": len(trend),
            "period_avg_hrv_ms": round(sum(values) / len(values), 1) if values else None, "trend": trend}


def _newest(data_dir: Path, tool: str):
    """(fetched_at, args) of the newest snapshot of `tool`, or None."""
    best = None
    for manifest in (data_dir / "raw").glob("*/manifest.json"):
        for e in json.loads(manifest.read_text())["files"]:
            if e["tool"] == tool and (best is None or e["fetched_at"] > best[0]):
                best = (e["fetched_at"], e["args"])
    return best


def _due(data_dir: Path, tool: str, now: dt.datetime, every: dt.timedelta) -> bool:
    newest = _newest(data_dir, tool)
    return newest is None or now - dt.datetime.fromisoformat(newest[0]) >= every


def fetch_calendar(client, start: dt.date, end: dt.date):
    months, details = {}, {}
    for year, month in _month_range(start, end):
        # despite its name this returns the whole month's calendar feed, races included (read-only)
        feed = client.get_scheduled_workouts(year, month)
        months[f"{year}-{month:02d}"] = feed if isinstance(feed, dict) else {}
        for item in _as_dict(feed).get("calendarItems") or []:
            if isinstance(item, dict) and item.get("itemType") == "event":
                key, path = _event_detail_path(item)
                if path and key not in details:
                    try:
                        details[key] = _as_dict(client.connectapi(path))
                    except Exception:  # a missing goal must not lose the race list
                        details[key] = {}
    return months, details


def sync_races(client, data_dir: Path, folder: Path, now: dt.datetime, fetched: str, tag: str, log=print, force=False) -> dict:
    """Races on the Garmin calendar from today for a year, once a day (the home page's race card)."""
    if not force and not _due(data_dir, "get_calendar_events", now, RACES_EVERY):
        return {"status": "not_due"}
    start, end = now.date(), now.date() + dt.timedelta(days=RACE_DAYS)
    months, details = fetch_calendar(client, start, end)
    doc = convert_calendar_events(months, details, start.isoformat(), end.isoformat())
    _save_pair(folder, f"get_calendar_events.{start}_{end}.{tag}", {"months": months, "event_details": details}, doc,
               "get_calendar_events", {"start_date": start.isoformat(), "end_date": end.isoformat()}, fetched)
    races = [e for e in doc["events"] if e["is_race"]]
    log(f"  賽事 {len(races)} 場")
    return {"status": "saved", "races": len(races)}


ZONES_EVERY = dt.timedelta(hours=24)


def sync_hr_zones(client, data_dir: Path, folder: Path, now: dt.datetime, fetched: str, tag: str, log=print) -> dict:
    """The heart-rate zone settings (method, max / resting / threshold HR, five floors per sport), once a day:
    the glossary page shows the runner's own Z1–Z5 in bpm. A copy is saved every day (a few hundred bytes), so the
    capture time says when they were last checked; the result tells whether they changed."""
    if not _due(data_dir, "get_heart_rate_zones", now, ZONES_EVERY):
        return {"status": "not_due"}
    raw = client.get_heart_rate_zones()  # read-only: biometric-service/heartRateZones
    profiles = raw if isinstance(raw, list) else []
    previous = None
    for manifest in (data_dir / "raw").glob("*/manifest.json"):
        for e in json.loads(manifest.read_text())["files"]:
            if e["tool"] == "get_heart_rate_zones" and (previous is None or e["fetched_at"] > previous[0]):
                previous = (e["fetched_at"], json.loads((manifest.parent / e["file"]).read_text()))
    if previous is not None and previous[1] == profiles:
        status = "unchanged"
    else:
        status = "saved"
    _save_pair(folder, f"get_heart_rate_zones.{now.date()}.{tag}", raw, profiles, "get_heart_rate_zones", {}, fetched)
    log(f"  心率區間 {len(profiles)} 組（{'有變動' if status == 'saved' else '沒有變動'}）")
    return {"status": status, "profiles": len(profiles)}


def known_hrv_nights(data_dir: Path) -> set:
    nights = set()
    for manifest in (data_dir / "raw").glob("*/manifest.json"):
        for e in json.loads(manifest.read_text())["files"]:
            if e["tool"] == "get_hrv_trend":
                doc = json.loads((manifest.parent / e["file"]).read_text())
                nights.update(d["date"] for d in doc.get("trend", []) if d.get("last_night_avg_hrv_ms") is not None)
    return nights


def _save_hrv(client, folder: Path, dates: list, fetched: str, tag: str) -> int:
    nights = {}
    for date in dates:
        try:
            nights[date] = client.get_hrv_data(date)
        except Exception:  # no watch that night, or no HRV yet this morning
            nights[date] = None
    doc = convert_hrv(nights, dates[0], dates[-1])
    _save_pair(folder, f"get_hrv_trend.{dates[0]}_{dates[-1]}.{tag}", nights, doc, "get_hrv_trend",
               {"start_date": dates[0], "end_date": dates[-1]}, fetched)
    return doc["days_with_data"]


def sync_hrv(client, data_dir: Path, folder: Path, now: dt.datetime, fetched: str, tag: str, log=print) -> dict:
    """Last night's HRV (and any night since the last capture, up to 30) every 6 hours. The night before
    the last capture is asked again, since Garmin can fill it in late; nights with a value are not."""
    if not _due(data_dir, "get_hrv_trend", now, HRV_EVERY):
        return {"status": "not_due"}
    today = now.date()
    first = today - dt.timedelta(days=HRV_NIGHTS - 1)
    newest = _newest(data_dir, "get_hrv_trend")
    if newest and newest[1].get("end_date"):
        first = max(first, dt.date.fromisoformat(newest[1]["end_date"]) - dt.timedelta(days=1))
    have = known_hrv_nights(data_dir)
    dates = [d.isoformat() for d in _days_between(first, today) if d.isoformat() not in have]
    if not dates:
        return {"status": "up_to_date"}
    found = _save_hrv(client, folder, dates, fetched, tag)
    log(f"  HRV {found}/{len(dates)} 晚")
    return {"status": "saved", "nights": found, "asked": len(dates)}


def _days_between(first: dt.date, last: dt.date):
    day = first
    while day <= last:
        yield day
        day += dt.timedelta(days=1)


# ── History backfill (a button on the sync page) ──────────────────────
HISTORY_YEARS = 5
HISTORY_HRV_NIGHTS = 90


def _complete_list_years(data_dir: Path) -> set:
    """Years a saved all-types activity list already covers from 1/1 to 12/31."""
    years = set()
    for manifest in (data_dir / "raw").glob("*/manifest.json"):
        for e in json.loads(manifest.read_text())["files"]:
            a = e["args"]
            if e["tool"] != "get_activities_by_date" or a.get("activity_type") or a.get("page") or not a.get("start_date"):
                continue
            doc = json.loads((manifest.parent / e["file"]).read_text())
            if doc.get("has_more"):
                continue
            first, last = int(a["start_date"][:4]), int(a["end_date"][:4])
            years.update(y for y in range(first, last + 1) if a["start_date"] <= f"{y}-01-01" and a["end_date"] >= f"{y}-12-31")
    return years


def backfill(session: GarminSession, data_dir: Path, years: int = HISTORY_YEARS, hrv_nights: int = HISTORY_HRV_NIGHTS, log=print) -> dict:
    """Activity lists for this year and the `years` before (one per calendar year, skipping years already
    fully saved), and HRV for the last `hrv_nights` nights not saved yet: the trends page's history.
    For a new account (or a fresh online copy), so long-term trends do not wait months to fill up."""
    client = session.resume()
    if client is None:
        raise SyncError("還沒有登入 Garmin")
    t = now_local()
    fetched, tag, today = stamp(t), t.strftime("%H%M"), t.date()
    folder = data_dir / "raw" / f"{today}-history"
    folder.mkdir(parents=True, exist_ok=True)
    done = _complete_list_years(data_dir)
    lists = []
    for year in range(today.year, today.year - years - 1, -1):
        if year in done and year != today.year:
            lists.append({"year": year, "status": "already_saved"})
            continue
        start, end = f"{year}-01-01", min(f"{year}-12-31", today.isoformat())
        raw = client.get_activities_by_date(start, end)
        _save_pair(folder, f"get_activities_by_date.{start}_{end}.{tag}", raw, convert_activities(raw, start, end),
                   "get_activities_by_date", {"start_date": start, "end_date": end}, fetched)
        lists.append({"year": year, "activities": len(raw)})
        log(f"  {year}：{len(raw)} 筆活動")
    have = known_hrv_nights(data_dir)
    missing = [d.isoformat() for d in _days_between(today - dt.timedelta(days=hrv_nights - 1), today) if d.isoformat() not in have]
    nights = 0
    for i in range(0, len(missing), HRV_NIGHTS):  # 30 nights per snapshot, like the MCP tool's limit
        nights += _save_hrv(client, folder, missing[i:i + HRV_NIGHTS], fetched, f"{tag}.{i // HRV_NIGHTS}")
    if missing:
        log(f"  HRV {nights}/{len(missing)} 晚")
    return {"fetched_at": fetched, "folder": folder.name, "years": lists,
            "activities": sum(x.get("activities", 0) for x in lists), "hrv_nights": nights, "hrv_asked": len(missing)}


def reconvert(folder: Path, units) -> list:
    """Re-run the converters on a sync folder's saved raw replies (after a converter fix).

    Raw files only lose latitude / longitude keys; converted files are rewritten. Both keep their
    original fetched_at; manifest entries are replaced with the new sha256."""
    sys_path = str(ROOT / "scripts")
    import sys

    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    import add_snapshot

    manifest = json.loads((folder / "manifest.json").read_text())
    entries = {e["file"]: e for e in manifest["files"]}
    changed = []
    for raw_name, e in entries.items():
        if e["capture"] != "sync_raw":
            continue
        raw = json.loads((folder / raw_name).read_text())
        tool, args = e["tool"].removeprefix("gc:"), e["args"]
        if tool == "get_activities_by_date":
            converted = convert_activities(raw, args["start_date"], args["end_date"])
        elif tool == "get_activity":
            converted = convert_activity(raw)
        elif tool == "get_activity_weather":
            converted = convert_weather(raw, args["activity_id"], units)
        elif tool == "get_garmin_coach_workouts":
            converted = convert_coach_window(raw, args["calendar_date"])
        elif tool == "get_workout_by_id":
            converted = convert_workout(raw)
        else:
            continue
        if converted is None:
            continue
        name = raw_name.removesuffix(".raw.json") + ".json"
        for file, doc, capture, tool_name, note in (
                (raw_name, scrub(raw), "sync_raw", e["tool"], RAW_NOTE),
                (name, converted, "sync_converted", tool, f"由 sync.py 從 {raw_name} 轉換")):
            text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
            path = folder / file
            if path.read_text() != text:
                path.write_text(text)
                add_snapshot.add(path, tool_name, args, e["fetched_at"], capture, SERVER, note, replace=True)
                changed.append(file)
    return changed


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Re-run sync.py's converters on saved raw replies")
    p.add_argument("--reconvert", type=Path, required=True, help="a data/real/raw/<date>-sync folder")
    p.add_argument("--units", choices=["metric", "statute_us"], required=True, help="the Garmin account's unit system")
    a = p.parse_args()
    for f in reconvert(a.reconvert, a.units):
        print("✓", f)
