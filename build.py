"""Build site/data/site.json from local MCP snapshots and Claude-authored insights.

    data/<dataset>/raw/<capture>/manifest.json   raw MCP responses: server, tool, args, fetched_at, sha256
    data/<dataset>/insights/*.json               coach briefings / reviews written by Claude Code
            |
            v   python3 build.py [--dataset real|demo]   (standard library only; stops on any mismatch)
    site/data/site.json                          the only file the website reads

Three layers stay separate:
  1. raw data      — snapshots, hash-checked against their manifest
  2. computed      — everything numeric this script derives (paces, totals, plan-vs-actual per step,
                     weekly summary, InBody daily means); the AI never supplies these numbers
  3. AI insight    — every claim cites evidence that this script re-checks:
       garmin    value at `path` in a raw snapshot must equal `value`
       computed  value at `path` in this script's own analysis of an activity must equal `value`
       derived   `calc` over the cited evidence must reproduce `value`
       context   non-Garmin fact; must name its `source`
     and structured fields listed in `bind` must equal the evidence they name.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
from fractions import Fraction
from pathlib import Path

import context_report
import safecalc

ROOT = Path(__file__).resolve().parent
RULES_FILE = ROOT / "rules.json"  # score parameters and rule thresholds: the one place they are set
SITE_DATA = ROOT / "site" / "data"  # one folder per dataset, so real and demo never overwrite each other

SCHEMA_VERSION = 3
# Dates and naive Garmin times are read in Asia/Taipei (no DST, fixed +08:00).
TAIPEI = dt.timezone(dt.timedelta(hours=8), "Asia/Taipei")
DATASETS = {
    "real": "真實資料：從 Garmin（網站同步或 MCP）與 InBody 擷取的個人資料",
    "demo": "示範資料：合成、去識別化的資料，用來展示功能與測試",
}
RUN_TYPES = {"running", "track_running", "treadmill_running", "trail_running"}
STRENGTH_TYPES = {"strength_training"}
# A dict carrying any of these keys is a claim shown to the reader and must cite evidence.
CLAIM_KEYS = {"text", "label", "field"}
INSIGHT_KINDS = {"pre_run", "post_run", "retrospective"}
PATH_SEGMENT = re.compile(r"([^.\[\]]+)|\[([^\]]+)\]")
# FIT `intensity` enum values the decoder leaves as numbers
FIT_INTENSITY = {0: "active", 1: "rest", 2: "warmup", 3: "cooldown", 4: "recovery", 5: "interval", 6: "other"}
WEEKS_IN_SUMMARY = 6


class BuildError(Exception):
    pass


# ── Snapshots ────────────────────────────────────────────────────────────────


class Snapshots:
    """Every raw MCP response listed in a manifest, hash-checked on load."""

    def __init__(self, raw_dir: Path):
        self.raw_dir = raw_dir
        self.entries = []
        for manifest_file in sorted(raw_dir.glob("*/manifest.json")):
            manifest = json.loads(manifest_file.read_text())
            for entry in manifest["files"]:
                file = manifest_file.parent / entry["file"]
                if not file.exists():
                    raise BuildError(f"{file}: listed in manifest but missing")
                if hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]:
                    raise BuildError(f"{file}: sha256 differs from manifest")
                self.entries.append(
                    {
                        "ref": f"{manifest_file.parent.name}/{entry['file']}",
                        "mcp_server": entry.get("mcp_server", manifest.get("mcp_server")),
                        "tool": entry["tool"],
                        "args": entry["args"],
                        "fetched_at": entry["fetched_at"],
                        "capture": entry["capture"],
                        "sha256": entry["sha256"],
                        "note": entry.get("note"),
                    }
                )
        self._docs = {}

    def doc(self, ref: str):
        if ref not in self._docs:
            if not any(e["ref"] == ref for e in self.entries):
                raise BuildError(f"{ref}: not listed in any manifest")
            self._docs[ref] = json.loads((self.raw_dir / ref).read_text())
        return self._docs[ref]

    def find(self, tool: str, server: str | None = None, **args) -> list:
        """Entries for `tool` whose args include `args`, newest first."""
        hits = [
            e
            for e in self.entries
            if e["tool"] == tool
            and (server is None or server in (e["mcp_server"] or ""))
            and all(e["args"].get(k) == v for k, v in args.items())
        ]
        return sorted(hits, key=lambda e: e["fetched_at"], reverse=True)


def resolve(doc, path: str):
    """`a.b[0].c`, plus `[k=v&k2=v2]` to pick the first list element whose fields match."""
    cur = doc
    for key, selector in PATH_SEGMENT.findall(path):
        if key:
            cur = cur[key]
        elif selector.isdigit():
            cur = cur[int(selector)]
        else:
            conditions = [c.split("=", 1) for c in selector.split("&")]
            matches = [x for x in cur if all(str(x.get(k)) == v for k, v in conditions)]
            if not matches:
                raise KeyError(f"no element matches [{selector}]")
            cur = matches[0]
    return cur


# ── Computed layer ───────────────────────────────────────────────────────────


def parse_time(text: str) -> dt.datetime:
    """ISO time → aware datetime. Times without an offset are Garmin local times (Asia/Taipei)."""
    value = text.strip().replace(" ", "T")
    if re.search(r"\.\d+$", value):  # Garmin's "…T19:59:49.0" is not ISO-parseable on Python 3.9
        value = value.split(".")[0]
    parsed = dt.datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=TAIPEI)


def pace_s_per_km(speed_mps):
    return round(1000 / speed_mps, 2) if speed_mps else None


def pace_from(time_s, distance_m):
    return round(time_s / distance_m * 1000, 2) if time_s and distance_m else None


def normalize_activities(snaps: Snapshots) -> list:
    by_id = {}
    # oldest first so newer snapshots overwrite older ones
    for entry in reversed(snaps.find("get_activities_by_date")):
        for a in snaps.doc(entry["ref"])["activities"]:
            kind = "run" if a["type"] in RUN_TYPES else "strength" if a["type"] in STRENGTH_TYPES else "other"
            # missing stays None (unknown), never 0
            distance = a.get("distance_meters")
            duration = a.get("duration_seconds")
            by_id[a["id"]] = {
                "id": a["id"],
                "name": a["name"],
                "type": a["type"],
                "kind": kind,
                "race": a.get("event_type") == "race",
                "start_local": a["start_time"].replace(" ", "T"),
                "date": a["start_time"][:10],
                "type_known": a.get("type") in TYPE_GROUPS,
                "distance_m": round(distance, 1) if distance is not None else None,
                "duration_s": round(duration, 1) if duration is not None else None,
                "pace_s_per_km": pace_from(duration, distance) if kind == "run" else None,
                "avg_hr": a.get("avg_hr_bpm"),
                "max_hr": a.get("max_hr_bpm"),
                "calories": a.get("calories"),
                "elevation_gain_m": a.get("elevation_gain_meters"),
                "src": entry["ref"],
            }
    return sorted(by_id.values(), key=lambda a: a["start_local"], reverse=True)


def fit_fields(message: dict) -> dict:
    """Field name → value. FIT messages can repeat a name; keep the first non-null value."""
    out = {}
    for f in message["fields"]:
        if out.get(f["name"]) is None:
            out[f["name"]] = f["value"]
    return out


def _positive(value, scale=1.0, digits=1):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return None
    return round(value * scale, digits)


def run_dynamics(fit_doc: dict):
    """Running dynamics of one run from its FIT session message, in the units Garmin shows: steps per minute,
    metres, milliseconds, centimetres, percent, watts. None when the run recorded none (most need a chest strap
    or running-dynamics pod); a field the run did not record stays None, never 0."""
    session = next((fit_fields(m) for m in fit_doc["messages"] if m["type"] == "session"), None)
    if not session:
        return None
    strides = _positive(session.get("avg_running_cadence"))  # FIT counts strides (one foot); Garmin shows steps
    out = {
        "cadence_spm": round((strides + (session.get("avg_fractional_cadence") or 0)) * 2, 1) if strides else None,
        "stride_m": _positive(session.get("avg_step_length"), 0.001, 2),
        "gct_ms": _positive(session.get("avg_stance_time"), 1, 0),
        "gct_balance_pct": _positive(session.get("avg_stance_time_balance"), 1, 1),
        "vo_cm": _positive(session.get("avg_vertical_oscillation"), 0.1, 1),
        "vr_pct": _positive(session.get("avg_vertical_ratio"), 1, 1),
        "power_w": _positive(session.get("avg_power"), 1, 0),
    }
    if all(v is None for v in out.values()):
        return None
    out["speed_mps"] = _positive(session.get("enhanced_avg_speed"), 1, 2) or _positive(session.get("avg_speed"), 1, 2)
    return out


def load_profile(data_dir: Path):
    """Measurements the runner entered by hand (data/<dataset>/profile.json), e.g. lab ventilatory thresholds.
    Not Garmin data and not a snapshot; the glossary shows them next to Garmin's zones, nothing is computed
    from them. Only whole-number heart rates between 60 and 230 are kept; None when there is nothing usable."""
    path = data_dir / "profile.json"
    if not path.exists():
        return None
    lab = json.loads(path.read_text()).get("lab") or {}
    bpm = {k: lab[k] for k in ("vt1_bpm", "vt2_bpm", "max_hr_bpm")
           if isinstance(lab.get(k), int) and not isinstance(lab.get(k), bool) and 60 <= lab[k] <= 230}
    if "vt1_bpm" in bpm and "vt2_bpm" in bpm and bpm["vt1_bpm"] >= bpm["vt2_bpm"]:
        raise BuildError(f"{path}: vt1_bpm must be below vt2_bpm")
    if not bpm:
        return None
    return {"lab": {**bpm, "date": lab.get("date"), "source": lab.get("source"), "max_hr_note": lab.get("max_hr_note")}}


HR_ZONE_METHODS = {"HR_MAX": "%Max HR", "HR_RESERVE": "%HRR", "LACTATE_THRESHOLD": "%LTHR"}


def _zone_rows(floors: list, top):
    return [{"zone": i + 1, "low": floors[i], "high": floors[i + 1] - 1 if i < 4 else top} for i in range(5)]


def normalize_hr_zones(snaps: Snapshots):
    """The runner's heart-rate zones in bpm. From the zone settings saved in Garmin (the running profile,
    else the default one); before those were captured, the floors Garmin used for the newest run that has
    time-in-zone data. None when neither exists."""
    for entry in snaps.find("get_heart_rate_zones"):
        doc = snaps.doc(entry["ref"])
        profiles = doc if isinstance(doc, list) else doc.get("profiles") or []
        profile = (next((p for p in profiles if p.get("sport") == "RUNNING"), None)
                   or next((p for p in profiles if p.get("sport") == "DEFAULT"), None))
        floors = [(profile or {}).get(f"zone{i}Floor") for i in range(1, 6)]
        if profile and all(isinstance(f, (int, float)) for f in floors):
            return {"basis": "settings", "sport": profile.get("sport"), "method": profile.get("trainingMethod"),
                    "method_label": HR_ZONE_METHODS.get(profile.get("trainingMethod")),
                    "max_hr": profile.get("maxHeartRateUsed"), "resting_hr": profile.get("restingHeartRateUsed"),
                    "lthr": profile.get("lactateThresholdHeartRateUsed"),
                    "zones": _zone_rows(floors, profile.get("maxHeartRateUsed")), "src": entry["ref"]}
    for entry in snaps.find("get_activity_hr_in_timezones"):
        rows = snaps.doc(entry["ref"])
        floors = [next((r.get("zoneLowBoundary") for r in rows if r.get("zoneNumber") == i), None) for i in range(1, 6)]
        if all(isinstance(f, (int, float)) for f in floors):
            return {"basis": "activity", "activity_id": entry["args"].get("activity_id"),
                    "zones": _zone_rows(floors, None), "src": entry["ref"]}
    return None


def fit_target(step: dict):
    kind = step.get("target_type")
    if kind == "speed" and step.get("custom_target_speed_low") and step.get("custom_target_speed_high"):
        low, high = sorted([step["custom_target_speed_low"], step["custom_target_speed_high"]])
        return {"type": "pace", "low_mps": low, "high_mps": high,
                "fast_s_per_km": pace_s_per_km(high), "slow_s_per_km": pace_s_per_km(low)}
    if kind == "heart_rate" and step.get("custom_target_heart_rate_low") and step.get("custom_target_heart_rate_high"):
        return {"type": "hr", "low": step["custom_target_heart_rate_low"], "high": step["custom_target_heart_rate_high"]}
    return None


def lap_record(i: int, lap: dict) -> dict:
    f = fit_fields(lap)
    return {
        "n": i + 1,
        "time_s": f.get("total_timer_time"),
        "distance_m": f.get("total_distance"),
        "avg_hr": f.get("avg_heart_rate"),
        "max_hr": f.get("max_heart_rate"),
        "speed_mps": f.get("enhanced_avg_speed"),
        "pace_s_per_km": pace_s_per_km(f.get("enhanced_avg_speed")),
        "workout_step": f.get("wkt_step_index"),
    }


def lap_check(target, laps: list):
    """How many laps' averages fell inside / outside the step target."""
    if not target:
        return None
    check = {"in_range": 0, "above": 0, "below": 0}
    for lap in laps:
        if target["type"] == "pace":
            value, low, high = lap["speed_mps"], target["low_mps"], target["high_mps"]
        else:
            value, low, high = lap["avg_hr"], target["low"], target["high"]
        if value is None:
            continue
        key = "above" if value > high else "below" if value < low else "in_range"
        check[key] += 1
    # for pace targets "above" means faster than the fast end
    check["meaning"] = "pace: above = 比目標快端還快, below = 比慢端還慢" if target["type"] == "pace" else "hr: above = 高於上限, below = 低於下限"
    return check


def summarize_laps(laps: list):
    if not laps:
        return None
    time_s = sum(l["time_s"] or 0 for l in laps)
    distance = sum(l["distance_m"] or 0 for l in laps)
    hr_time = [(l["avg_hr"], l["time_s"]) for l in laps if l["avg_hr"] and l["time_s"]]
    paces = [l["pace_s_per_km"] for l in laps if l["pace_s_per_km"]]
    avg_hrs = [l["avg_hr"] for l in laps if l["avg_hr"]]
    return {
        "laps": len(laps),
        "time_s": round(time_s, 3),
        "distance_m": round(distance, 2),
        "pace_s_per_km": pace_from(time_s, distance),
        "lap_pace_fastest": min(paces) if paces else None,
        "lap_pace_slowest": max(paces) if paces else None,
        "avg_hr": round(sum(h * t for h, t in hr_time) / sum(t for _, t in hr_time), 1) if hr_time else None,
        "lap_avg_hr_min": min(avg_hrs) if avg_hrs else None,
        "lap_avg_hr_max": max(avg_hrs) if avg_hrs else None,
        "max_hr": max((l["max_hr"] for l in laps if l["max_hr"]), default=None),
    }


def analyze_fit(doc: dict) -> dict:
    """Plan vs actual for an activity started from a workout (FIT workout + workout_step + lap)."""
    messages = doc["messages"]
    laps = [lap_record(i, m) for i, m in enumerate(m for m in messages if m["type"] == "lap")]
    workout = next((fit_fields(m) for m in messages if m["type"] == "workout"), None)
    raw_steps = [fit_fields(m) for m in messages if m["type"] == "workout_step"]
    result = {"laps": laps, "workout": None, "steps": [], "off_plan": summarize_laps([l for l in laps if l["workout_step"] is None])}
    if not workout:
        return result
    result["workout"] = {
        "name": workout.get("wkt_name"),
        "description": workout.get("unknown_17"),  # undocumented field; same text as Coach API `description`
        "estimated_duration_s": (workout.get("unknown_10") or 0) / 1000 or None,
        "steps": len(raw_steps),
    }
    repeats = {}
    for i, step in enumerate(raw_steps):
        if step.get("duration_type") == "repeat_until_steps_cmplt":
            for j in range(step.get("duration_step", 0), i):
                repeats[j] = step.get("repeat_steps")
    for i, step in enumerate(raw_steps):
        intensity = step.get("intensity")
        kind = FIT_INTENSITY.get(intensity, intensity) if isinstance(intensity, int) else intensity
        if step.get("duration_type") == "repeat_until_steps_cmplt":
            result["steps"].append({"index": i, "kind": "repeat", "repeat": step.get("repeat_steps"),
                                    "from_step": step.get("duration_step"), "planned": None, "actual": None, "check": None})
            continue
        target = fit_target(step)
        step_laps = [l for l in laps if l["workout_step"] == i]
        result["steps"].append(
            {
                "index": i,
                "kind": kind,
                "planned": {
                    "duration_s": step.get("duration_time"),
                    "distance_m": step.get("duration_distance"),
                    "repeat": repeats.get(i),
                    "target": target,
                },
                "actual": summarize_laps(step_laps),
                "check": lap_check(target, step_laps),
            }
        )
    in_plan = [l for l in laps if l["workout_step"] is not None]
    result["totals"] = {"workout_time_s": round(sum(l["time_s"] or 0 for l in in_plan), 3),
                        "workout_distance_m": round(sum(l["distance_m"] or 0 for l in in_plan), 2)}
    return result


def activity_details(snaps: Snapshots, activity_ids) -> dict:
    details = {}
    for activity_id in activity_ids:
        detail = {}
        summary = snaps.find("get_activity", activity_id=activity_id)
        if summary:
            # a web-page sync also carries Garmin's own execution score; MCP snapshots do not
            chosen = next((e for e in summary if "workout_compliance_score" in snaps.doc(e["ref"])), summary[0])
            s = snaps.doc(chosen["ref"])
            detail["summary"] = {
                "training_effect": s.get("training_effect"),
                "anaerobic_training_effect": s.get("anaerobic_training_effect"),
                "training_effect_label": s.get("training_effect_label"),
                "training_load": s.get("training_load"),
                "rpe": s.get("workout_rpe") / 10 if s.get("workout_rpe") else None,
                "feel": s.get("workout_feel"),
                "garmin_execution_score": s.get("workout_compliance_score"),
                "src": chosen["ref"],
            }
        for entry in snaps.find("get_activity_fit_messages", activity_id=activity_id):
            doc = snaps.doc(entry["ref"])
            if not any(m["type"] == "lap" for m in doc["messages"]):
                continue
            detail["analysis"] = analyze_fit(doc)
            detail["analysis_src"] = entry["ref"]
            dynamics = run_dynamics(doc)
            if dynamics:
                detail["dynamics"] = {**dynamics, "src": entry["ref"]}
            break
        weather = snaps.find("get_activity_weather", activity_id=activity_id)
        if weather:
            w = snaps.doc(weather[0]["ref"])
            detail["weather"] = {
                "temp_c": w.get("temperature"),
                "dew_point_c": w.get("dew_point"),
                "feels_like_c": w.get("apparent_temperature"),
                "humidity": w.get("humidity_percent"),
                "wind_kmh": w.get("wind_speed"),
                "wind_from": w.get("wind_direction_compass"),
                "wind_deg": w.get("wind_direction_degrees"),
                "station": w.get("station_name"),
                "src": weather[0]["ref"],
            }
        if detail:
            details[str(activity_id)] = detail
    return details


def normalize_target(step: dict):
    kind = step.get("target_type")
    low, high = step.get("target_value_low"), step.get("target_value_high")
    if kind == "heart.rate.zone" and low and high:
        return {"type": "hr", "low": min(low, high), "high": max(low, high)}
    if kind == "pace.zone" and low and high:
        # Coach API sends m/s and its "low" is the faster end; order by speed instead.
        return {"type": "pace", "fast_s_per_km": pace_s_per_km(max(low, high)), "slow_s_per_km": pace_s_per_km(min(low, high))}
    return None


def normalize_steps(steps: list) -> list:
    out = []
    for step in sorted(steps, key=lambda s: s["order"]):
        item = {
            "kind": step["type"],
            "end": {"type": step.get("end_condition"), "value": step.get("end_condition_value")},
            "target": normalize_target(step),
        }
        if step["type"] == "repeat":
            item["repeat"] = step.get("repeat_count")
            item["steps"] = normalize_steps(step.get("steps", []))
        out.append(item)
    return out


def step_signature(steps: list) -> list:
    """Coach steps (nested) → flat [("step", end type, value) | ("repeat", n)] in FIT order:
    a repeat's children come first, then the repeat marker — the order FIT workout_step uses."""
    out = []
    for s in steps:
        if s["kind"] == "repeat":
            out += step_signature(s.get("steps", []))
            out.append(("repeat", s.get("repeat")))
        else:
            out.append(("step", s["end"]["type"], s["end"]["value"]))
    return out


def fit_signature(analysis: dict) -> list:
    out = []
    for s in analysis.get("steps", []):
        if s["kind"] == "repeat":
            out.append(("repeat", s.get("repeat")))
        else:
            planned = s["planned"] or {}
            if planned.get("duration_s") is not None:
                out.append(("step", "time", planned["duration_s"]))
            elif planned.get("distance_m") is not None:
                out.append(("step", "distance", planned["distance_m"]))
            else:
                out.append(("step", None, None))
    return out


def signatures_match(a: list, b: list) -> bool:
    return len(a) == len(b) and all(
        x[0] == y[0] and x[1:-1] == y[1:-1] and same(x[-1], y[-1], 0.5) for x, y in zip(a, b))


def planned_seconds(steps: list):
    """Total planned time with repeats expanded; None when any step is not time-based."""
    total = 0.0
    for s in steps:
        if s["kind"] == "repeat":
            inner = planned_seconds(s.get("steps", []))
            if inner is None or s.get("repeat") is None:
                return None
            total += inner * s["repeat"]
        elif s["end"]["type"] == "time" and s["end"]["value"] is not None:
            total += s["end"]["value"]
        else:
            return None
    return round(total, 1)


def snapshot_id(date: str, captured_at: str, uuid: str) -> str:
    stamp = parse_time(captured_at).astimezone(TAIPEI).strftime("%Y%m%dT%H%M")
    return f"ws-{date}-{stamp}-{re.sub(r'[^0-9A-Za-z]', '', uuid)[:8]}"


def workout_snapshots(snaps: Snapshots) -> list:
    """Every Coach workout in every captured window, kept separately — a later capture never
    replaces an earlier one. Detail (nested steps) comes from get_workout_by_id for that UUID."""
    out = []
    for entry in snaps.find("get_garmin_coach_workouts"):
        window = snaps.doc(entry["ref"])
        plan = window["plans"][0] if window.get("plans") else {}
        for w in window.get("workouts", []):
            uuid = w.get("workout_uuid") or str(w.get("workout_id") or "")
            item = {
                "id": snapshot_id(w["date"], entry["fetched_at"], uuid or "nouuid"),
                "garmin_uuid": uuid or None,
                "date": w["date"],
                "captured_at": entry["fetched_at"],
                "plan": plan.get("name"),
                "name": w.get("name"),
                "rest": bool(w.get("is_rest_day")),
                "workout_type": w.get("workout_type"),
                "completed_flag": w.get("completed"),
                "estimated_duration_s": w.get("estimated_duration_seconds"),
                "src": entry["ref"],
                "sources": {entry["ref"]: entry["sha256"]},
                "detail": None,
                "detail_status": "rest" if w.get("is_rest_day") else "missing",
            }
            detail = snaps.find("get_workout_by_id", workout_id=uuid) if uuid else []
            if detail and not item["rest"]:
                d = snaps.doc(detail[0]["ref"])
                steps = [s for seg in d.get("segments", []) for s in normalize_steps(seg["steps"])]
                item["detail"] = {
                    "description": d.get("description"),
                    "training_effect_label": d.get("training_effect_label"),
                    "estimated_training_effect": d.get("estimated_training_effect"),
                    "created_date": d.get("created_date"),
                    "steps": steps,
                    "planned_total_s": planned_seconds(steps),
                    "captured_at": detail[0]["fetched_at"],
                    "src": detail[0]["ref"],
                }
                item["sources"][detail[0]["ref"]] = detail[0]["sha256"]
                item["detail_status"] = "ok" if steps else "no_steps"
            out.append(item)
    return sorted(out, key=lambda s: (s["date"], s["captured_at"]))


def normalize_plan(snaps: Snapshots, snapshots: list, today=None, activities=(), details=None):
    """This week, Monday to Sunday around `today`, as a week view.

    Days in the latest Coach window point at its workout snapshot. Garmin drops days that have
    passed, so an earlier day shows the workout the watch executed (from the FIT file) when a run
    was started from it, else the last snapshot captured for that day, else nothing (unknown,
    which is not the same as rest)."""
    windows = snaps.find("get_garmin_coach_workouts")
    if not windows:
        return None
    latest = windows[0]
    window = snaps.doc(latest["ref"])
    by_key = {(s["src"], s["date"]): s for s in snapshots}
    in_window = {w["date"] for w in window.get("workouts", [])}
    if today is None:
        today = dt.date.fromisoformat(min(in_window)) if in_window else dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    details = details or {}
    days = []
    for date in ((monday + dt.timedelta(days=i)).isoformat() for i in range(7)):
        history = [x["id"] for x in snapshots if x["date"] == date]
        day = {"date": date, "history": history,
               "uuids_seen": sorted({x["garmin_uuid"] for x in snapshots if x["date"] == date and x["garmin_uuid"]})}
        run = next((a for a in activities if a["date"] == date and a["kind"] == "run"
                    and ((details.get(str(a["id"])) or {}).get("analysis") or {}).get("workout")), None)
        if date in in_window:
            day["snapshot_id"] = by_key[(latest["ref"], date)]["id"]
        elif run:
            w = details[str(run["id"])]["analysis"]["workout"]
            day["executed"] = {"activity_id": run["id"], "name": w["name"], "description": w.get("description"),
                               "estimated_duration_s": w.get("estimated_duration_s")}
        elif history:
            day["snapshot_id"] = history[-1]  # snapshots are sorted by capture time: the last one is the newest
        else:
            day["missing"] = True
        days.append(day)
    plan = window["plans"][0] if window.get("plans") else {}
    return {
        "name": plan.get("name"),
        "classification": plan.get("classification"),
        "captured_at": latest["fetched_at"],
        "week_of": monday.isoformat(),
        "days": days,
        "src": latest["ref"],
    }


def pair_activities(activities: list, snapshots: list, details: dict, today: str) -> list:
    """Coach workout snapshot ↔ activity, with an explicit status and the evidence used.

    confirmed  the activity's FIT file embeds a workout whose name and step structure equal
               a Coach snapshot of that date
    candidate  same date only (or a partial match); never treated as "done that workout"
    unmatched  a run with no Coach snapshot for its date, or a past workout with no run
    upcoming   a workout dated today or later with no run yet
    """
    out = []
    workouts = [s for s in snapshots if not s["rest"]]
    runs = [a for a in activities if a["kind"] == "run"]
    dates = sorted({a["date"] for a in runs} | {s["date"] for s in workouts})
    for date in dates:
        day_snaps = [s for s in workouts if s["date"] == date]
        day_runs = sorted((a for a in runs if a["date"] == date), key=lambda a: a["start_local"])
        uuid_changed = len({s["garmin_uuid"] for s in snapshots if s["date"] == date}) > 1
        for a in day_runs:
            analysis = details.get(str(a["id"]), {}).get("analysis") or {}
            fit = analysis.get("workout")
            record = {"date": date, "activity_id": a["id"], "snapshot_id": None, "status": "unmatched",
                      "basis": [], "issues": [], "fit_workout": fit["name"] if fit else None,
                      "multiple_runs_that_day": len(day_runs) > 1, "uuid_changed": uuid_changed}
            if not day_snaps:
                record["issues"].append("no_snapshot_for_date")
                if fit:
                    record["basis"].append("fit_embedded_workout_only")
                out.append(record)
                continue
            start = parse_time(a["start_local"])
            before = [s for s in day_snaps if parse_time(s["captured_at"]) <= start]
            chosen = (before or day_snaps)[-1]
            record["snapshot_id"] = chosen["id"]
            record["basis"].append("same_date")
            record["basis"].append("snapshot_before_start" if before else "snapshot_after_start")
            match = None
            if fit:
                for s in reversed(before or day_snaps):
                    if s["name"] == fit["name"] and s["detail"] and signatures_match(
                            step_signature(s["detail"]["steps"]), fit_signature(analysis)):
                        match = s
                        break
            if match:
                record.update(snapshot_id=match["id"], status="confirmed")
                record["basis"] += ["fit_workout_name", "fit_step_structure"]
            else:
                record["status"] = "candidate"
                if not fit:
                    record["issues"].append("no_fit_workout")
                elif chosen["name"] != fit["name"]:
                    record["issues"].append("fit_name_differs")
                elif not chosen["detail"]:
                    record["issues"].append("snapshot_without_steps")
                else:
                    record["issues"].append("fit_steps_differ")
            if not before:
                record["issues"].append("only_post_run_snapshot")
            out.append(record)
        if not day_runs:
            chosen = day_snaps[-1]
            out.append({"date": date, "activity_id": None, "snapshot_id": chosen["id"],
                        "status": "upcoming" if date >= today else "unmatched",
                        "basis": [], "issues": [] if date >= today else ["no_activity_found"],
                        "fit_workout": None, "multiple_runs_that_day": False, "uuid_changed": uuid_changed})
    # a FIT file can confirm only one run per snapshot; any second claimant falls back to candidate
    claimed = set()
    for r in out:
        if r["status"] == "confirmed":
            if r["snapshot_id"] in claimed:
                r["status"] = "candidate"
                r["issues"].append("snapshot_already_confirmed")
            claimed.add(r["snapshot_id"])
    return out


def normalize_races(snaps: Snapshots) -> list:
    found = snaps.find("get_calendar_events")
    if not found:
        return []
    ref = found[0]["ref"]
    return [
        {
            "date": e["date"],
            "title": e["title"],
            "distance_m": e.get("distance_meters"),
            "goal_time_s": e.get("goal_time_seconds"),
            "start_time_local": e.get("start_time_local"),
            "primary": bool(e.get("primary_event")),
            "registered": bool(e.get("subscribed")),
            "even_splits": even_splits(e.get("distance_meters"), e.get("goal_time_seconds")),
            "src": ref,
        }
        for e in snaps.doc(ref)["events"]
        if e.get("is_race")
    ]


SPLIT_EVERY_M = 5000
MAX_RACE_M = 400_000  # past this the "distance" is a data error, not a road race


def _positive_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if value > 0 and value != float("inf") else None  # NaN fails value > 0


def even_splits(distance_m, goal_time_s, every_m=SPLIT_EVERY_M):
    """Elapsed time from the start at every 5 km and at the finish, if the goal were run at one even pace.

    A pacing reference derived only from the race's own goal time and distance -- not a Garmin Coach
    recommendation and not a prediction. Returns None when either value is missing or invalid, so the
    page shows the race card without the table. Checkpoints round half up to whole seconds; the finish
    is the goal time itself, never a rounded product.
    """
    distance, goal = _positive_number(distance_m), _positive_number(goal_time_s)
    if distance is None or goal is None or distance > MAX_RACE_M:
        return None
    points, d = [], every_m
    while d < distance:
        exact = Fraction(goal) * d / Fraction(distance)  # exact rational, so x.5 always rounds up
        points.append({"distance_m": d, "elapsed_s": math.floor(exact + Fraction(1, 2)), "finish": False})
        d += every_m
    finish = int(goal) if float(goal).is_integer() else goal
    shown_finish = math.floor(Fraction(goal) + Fraction(1, 2))  # what the page displays for the finish
    points = [p for p in points if p["elapsed_s"] < shown_finish]  # a mark a few metres from the line would repeat the finish time
    points.append({"distance_m": distance, "elapsed_s": finish, "finish": True})
    times = [p["elapsed_s"] for p in points]
    if any(b <= a for a, b in zip(times, times[1:])):
        return None  # a goal too short to give each checkpoint its own second is not a usable goal
    return {"basis": "goal_time_even_pace", "pace_s_per_km": round(goal / (distance / 1000), 1), "points": points}


def load_rules(path: Path = RULES_FILE) -> dict:
    return json.loads(path.read_text())


STEP_LABEL = {"warmup": "熱身", "cooldown": "緩和", "recovery": "恢復", "active": "主課", "interval": "主課", "other": "主課"}
COMPASS_ZH = {"n": "北", "nne": "北北東", "ne": "東北", "ene": "東北東", "e": "東", "ese": "東南東", "se": "東南", "sse": "南南東",
              "s": "南", "ssw": "南南西", "sw": "西南", "wsw": "西南西", "w": "西", "wnw": "西北西", "nw": "西北", "nnw": "北北西"}


def clock_pace(seconds) -> str:
    if not seconds:
        return "—"
    total = int(seconds + 0.5)
    return f"{total // 60}:{total % 60:02d}"


def _lap_score(value, low, high, penalty):
    """100 inside [low, high]; outside, `penalty` points per 1% beyond the nearer edge (both directions)."""
    if value is None:
        return None, None
    if value > high:
        return max(0.0, 100 - penalty * (value - high) / high * 100), "above"
    if value < low:
        return max(0.0, 100 - penalty * (low - value) / low * 100), "below"
    return 100.0, "in"


def weather_sentence(weather):
    """Temperature, humidity, dew point and wind together (any of them may be missing)."""
    if not weather:
        return None
    parts = []
    if weather.get("temp_c") is not None:
        parts.append(f"{weather['temp_c']:g}°C")
    if weather.get("humidity") is not None:
        parts.append(f"濕度 {weather['humidity']}%")
    if weather.get("dew_point_c") is not None:
        parts.append(f"露點 {weather['dew_point_c']:g}°C")
    if weather.get("wind_kmh") is not None:
        direction = COMPASS_ZH.get((weather.get("wind_from") or "").lower(), "")
        parts.append(f"{direction}風 {weather['wind_kmh']} km/h" if direction else f"風速 {weather['wind_kmh']} km/h")
    return "、".join(parts) or None


def _completion(planned: dict, laps: list, repeat: int) -> float:
    """Share of the planned time (or distance) the laps covered; 1.0 for open (lap-button) steps."""
    if planned["duration_s"]:
        return sum(l["time_s"] or 0 for l in laps) / (planned["duration_s"] * repeat)
    if planned["distance_m"]:
        return sum(l.get("distance_m") or 0 for l in laps) / (planned["distance_m"] * repeat)
    return 1.0


def _planned_time(planned: dict, run_s: float, completion: float, repeat: int, avg_speed) -> float:
    """Planned seconds; for distance steps, the time the planned distance takes at the pace run."""
    if planned["duration_s"]:
        return planned["duration_s"] * repeat
    if not planned["distance_m"] or completion >= 1:
        return run_s
    if completion > 0:
        return run_s / completion
    target = planned["target"]
    speed = (target["low_mps"] + target["high_mps"]) / 2 if target and target["type"] == "pace" else avg_speed
    return planned["distance_m"] * repeat / speed if speed else 0.0


def execution_score(analysis, weather, rules) -> dict | None:
    """Score how closely the run followed the workout the watch executed (FIT-embedded plan).

    Deterministic, from lap averages only; parameters come from rules.json. Planned time that
    was never run scores 0. None when the run has no workout with targets (then the page says
    there is no plan to compare against)."""
    if not analysis or not analysis.get("workout"):
        return None
    cfg = rules["execution_score"]
    laps_by_step = {}
    for lap in analysis["laps"]:
        if lap["workout_step"] is not None:
            laps_by_step.setdefault(lap["workout_step"], []).append(lap)
    in_plan = [lap for laps in laps_by_step.values() for lap in laps]
    run_total = sum(l["time_s"] or 0 for l in in_plan)
    avg_speed = sum(l.get("distance_m") or 0 for l in in_plan) / run_total if run_total else None
    steps, lap_side = [], {}
    for step in analysis["steps"]:
        if step["kind"] in ("repeat", "rest") or not step["planned"]:
            if step["kind"] == "rest" and step["planned"]:
                steps.append({"index": step["index"], "kind": "rest", "label": "休息", "status": "rest", "score": None,
                              "planned_s": (step["planned"]["duration_s"] or 0) * (step["planned"]["repeat"] or 1)})
            continue
        planned = step["planned"]
        target = planned["target"]
        repeat = planned["repeat"] or 1
        label = STEP_LABEL.get(step["kind"], "主課")
        if step["kind"] in cfg["main_kinds"]:
            label = cfg["main_labels"].get(analysis["workout"]["name"], label)
        if repeat > 1:
            label = f"{repeat} 趟{label}"
        laps = laps_by_step.get(step["index"], [])
        run_s = sum(l["time_s"] or 0 for l in laps)
        completion = _completion(planned, laps, repeat)
        planned_s = _planned_time(planned, run_s, completion, repeat, avg_speed)
        entry = {"index": step["index"], "kind": step["kind"], "label": label, "planned_s": round(planned_s, 1),
                 "run_s": round(run_s, 1), "completion": round(min(completion, 1.0), 3), "laps": len(laps),
                 "target": target, "actual": step["actual"]}
        if not target:
            entry.update(status="open", score=None)  # no target: shown, not scored
            steps.append(entry)
            continue
        scored, sides = [], []
        for lap in laps:
            value = lap["speed_mps"] if target["type"] == "pace" else lap["avg_hr"]
            low, high = (target["low_mps"], target["high_mps"]) if target["type"] == "pace" else (target["low"], target["high"])
            score, side = _lap_score(value, low, high, cfg["penalty_per_pct"])
            lap_side[lap["n"]] = side
            if score is not None:
                scored.append((score, lap["time_s"] or 1))
                sides.append(side)
        if not scored:
            entry.update(status="missing", score=0.0, completion=0.0)
            steps.append(entry)
            continue
        complete = completion >= cfg["complete_at"]
        quality = sum(sc * t for sc, t in scored) / sum(t for _, t in scored)
        off = [x for x in sides if x != "in"]
        if not off:
            quality_status = "in"
        elif len(set(off)) == 1:
            fast = off[0] == "above"
            quality_status = ("fast" if fast else "slow") if target["type"] == "pace" else ("high" if fast else "low")
        else:
            quality_status = "mixed"
        entry.update(quality=round(quality, 1), score=round(quality * (1.0 if complete else completion), 1),
                     quality_status=quality_status, status=quality_status if complete else "partial",
                     in_range=sides.count("in"), off_laps=len(off))
        if not complete and repeat > 1:
            per_rep = planned["duration_s"] or planned["distance_m"]
            done = run_s if planned["duration_s"] else sum(l.get("distance_m") or 0 for l in laps)
            entry["reps_done"] = int(done / per_rep + 1e-6) if per_rep else None
        steps.append(entry)
    scored = [st for st in steps if st.get("score") is not None]
    if not scored:
        return None
    # main set and support steps each get a fixed share; inside a group, planned time decides
    groups = {"main": [st for st in scored if st["kind"] in cfg["main_kinds"]],
              "support": [st for st in scored if st["kind"] not in cfg["main_kinds"]]}
    shares = {"main": cfg["main_share"], "support": 1 - cfg["main_share"]}
    if not groups["main"] or not groups["support"]:
        shares = {k: 1.0 if groups[k] else 0.0 for k in groups}
    total = 0.0
    for key, group in groups.items():
        time = sum(st["planned_s"] for st in group) or 1
        for st in group:
            st["weight"] = round(shares[key] * st["planned_s"] / time, 3)
            total += st["weight"] * st["score"]
    score = int(total + 0.5)
    problems = [st for st in steps if st["status"] not in ("in", "rest", "open")]
    if problems and score == 100:
        score = 99  # 100 only when every scored lap was in range and the whole workout was run
    grade = next(g["label"] for g in cfg["grades"] if score >= g["min"])
    good, attention = [], []
    for st in steps:
        if st["status"] in ("rest", "open"):
            continue
        (good if st["status"] == "in" else attention).append(_step_phrase(st))
    main = [st for st in problems if st["kind"] in cfg["main_kinds"]]
    main_short = [st for st in main if st["status"] in ("missing", "partial")]
    if not problems:
        headline = "照課表完成"
    elif main_short:
        headline = "課表沒有跑完，" + _step_short(main_short[0])
    elif main:
        st = main[0]
        if _minority(st):
            headline = f"大致照課表完成，{st['label']} {st['off_laps']} 圈{OFF_WORD.get(st['status'], '超出目標')}"
        else:
            word = {"fast": "跑得比課表快", "slow": "跑得比課表慢", "high": "心率比課表高", "low": "心率比課表低"}.get(st["status"], "沒有落在目標內")
            headline = f"課表完成了，但{' ' if st['label'][0].isdigit() else ''}{st['label']}{word}"
    else:
        headline = "主課照表完成，" + "、".join(_step_short(st) for st in problems)
    # the numbers behind the headline, for the notification's second sentence
    main_in = [st for st in steps if st["kind"] in cfg["main_kinds"] and st["status"] == "in"]
    focus = next((d for d in map(_step_detail, main_short + main + problems + main_in + steps) if d), None)
    # chronological blocks, one per lap, for the timeline (sprint, rest, sprint, rest, …),
    # then one block for the planned time that was never run
    kinds = {st["index"]: st["kind"] for st in analysis["steps"]}
    by_index = {st["index"]: st for st in steps}
    segments = []
    for lap in analysis["laps"]:
        i = lap["workout_step"]
        if i is None or i not in kinds:
            continue
        st = by_index.get(i)
        side = lap_side.get(lap["n"])
        if kinds[i] == "rest" or not st or st["status"] == "open" or side is None:
            status = "rest"
        elif side == "in":
            status = "in"
        else:
            target = st["target"]["type"]
            status = {("pace", "above"): "fast", ("pace", "below"): "slow", ("hr", "above"): "high", ("hr", "below"): "low"}[(target, side)]
        segments.append({"step": i, "label": st["label"] if st else "休息", "status": status, "seconds": lap["time_s"]})
    unrun = sum(max(0.0, st["planned_s"] - st["run_s"]) for st in steps if st["status"] in ("missing", "partial"))
    if unrun:
        segments.append({"step": None, "label": "沒跑到", "status": "missing", "seconds": round(unrun, 1)})
    sky = weather_sentence(weather)
    summary = "；".join(good + attention) + "。" + (f"當天 {sky}。" if sky else "")
    return {
        "score": score, "grade": grade, "rule_version": cfg["version"], "basis": "fit_workout",
        "workout": analysis["workout"]["name"],
        "main_share": cfg["main_share"], "penalty_per_pct": cfg["penalty_per_pct"],
        "headline": headline, "focus": focus, "summary": summary, "good": good, "attention": attention, "weather": sky,
        "steps": steps, "segments": segments, "in_range_laps": sum(st.get("in_range", 0) for st in steps),
        "scored_laps": sum(st["laps"] for st in steps if st.get("score") is not None),
        "unrun_s": round(unrun, 1), "garmin_score": None,
    }


OFF_WORD = {"fast": "比課表快", "slow": "比課表慢", "high": "心率偏高", "low": "心率偏低"}


def _minority(st) -> bool:
    """Fewer than half of the step's laps were outside the target."""
    return 0 < st.get("off_laps", 0) and st["off_laps"] * 2 < st["in_range"] + st["off_laps"]


def _step_short(st) -> str:
    if st["status"] == "missing":
        return f"{st['label']}沒有跑到"
    if st["status"] == "partial":
        if st.get("reps_done") is not None:
            return f"{st['label']}只跑完 {st['reps_done']} 趟"
        return f"{st['label']}只跑了 {round(st['completion'] * 100)}%"
    return f"{st['label']}偏離目標"


def _step_detail(st):
    """「平均 4:38/km，目標 4:23–4:44」: what was run against the target; None when nothing was run."""
    if st["status"] in ("missing", "rest", "open"):
        return None
    target, actual = st["target"], st["actual"] or {}
    if target["type"] == "pace":
        detail = f"平均 {clock_pace(actual.get('pace_s_per_km'))}/km，目標 {clock_pace(target['fast_s_per_km'])}–{clock_pace(target['slow_s_per_km'])}"
    else:
        detail = f"平均心率 {round(actual.get('avg_hr') or 0)}，目標 {target['low']}–{target['high']}"
    return f"跑到的部分{detail}" if st["status"] == "partial" else detail


def _step_phrase(st) -> str:
    if st["status"] == "missing":
        return f"{st['label']}沒有跑到"
    detail = _step_detail(st)
    if st["status"] == "partial":
        return f"{_step_short(st)}（{detail}）"
    if st["status"] == "in":
        return f"{st['label']}在目標內（{detail}）"
    if _minority(st):
        return f"{st['label']}大致在目標內，{st['off_laps']} 圈{OFF_WORD.get(st['status'], '超出目標')}（{detail}）"
    mixed = "時快時慢" if st["target"]["type"] == "pace" else "心率時高時低"
    return f"{st['label']}{OFF_WORD.get(st['status'], mixed)}（{detail}）"


def line_text(activity, execution) -> str:
    """The notification text (also LINE's altText, which the watch shows)."""
    date = f"{int(activity['date'][5:7])}/{int(activity['date'][8:10])}"
    garmin = f"（Garmin {execution['garmin_score']}%）" if execution.get("garmin_score") is not None else ""
    head = f"{date} {execution.get('workout') or activity['name']}　執行分數 {execution['score']}%｜{execution['grade']}{garmin}"
    focus = f"{execution['focus']}。" if execution.get("focus") else ""
    return f"{head}\n{execution['headline']}。{focus}"


def weekly_summary(activities: list, limit=WEEKS_IN_SUMMARY) -> list:
    """Monday-based weeks, newest first, for the most recent weeks that have activities."""
    weeks = {}
    for a in activities:
        day = dt.date.fromisoformat(a["date"])
        monday = (day - dt.timedelta(days=day.weekday())).isoformat()
        w = weeks.setdefault(monday, {"week_start": monday, "run_count": 0, "run_distance_m": 0.0,
                                      "run_time_s": 0.0, "longest_run_m": 0.0, "strength_count": 0, "strength_time_s": 0.0,
                                      "other_count": 0, "missing_values": 0})
        if a["kind"] == "run":
            w["run_count"] += 1
            if a["distance_m"] is None or a["duration_s"] is None:
                w["missing_values"] += 1  # totals then cover only the runs that have the value
            w["run_distance_m"] += a["distance_m"] or 0
            w["run_time_s"] += a["duration_s"] or 0
            w["longest_run_m"] = max(w["longest_run_m"], a["distance_m"] or 0)
        elif a["kind"] == "strength":
            w["strength_count"] += 1
            if a["duration_s"] is None:
                w["missing_values"] += 1
            w["strength_time_s"] += a["duration_s"] or 0
        else:
            w["other_count"] += 1
    out = sorted(weeks.values(), key=lambda w: w["week_start"], reverse=True)[:limit]
    for w in out:
        for k in ("run_distance_m", "run_time_s", "longest_run_m", "strength_time_s"):
            w[k] = round(w[k], 1)
    return out


# activity_type argument of get_activities_by_date → which activity kinds that list covers
LIST_COVERS = {"running": {"run"}, "fitness_equipment": {"strength"}, "": {"run", "strength", "other"}}
TREND_KINDS = ("run", "strength", "other")
# Garmin activity type → display group (trends page). Types not listed are "unknown".
TYPE_GROUPS = {
    "running": "road", "trail_running": "road", "track_running": "track", "treadmill_running": "treadmill",
    "strength_training": "strength", "hiit": "strength",
    "cycling": "cycling", "indoor_cycling": "cycling", "road_biking": "cycling",
    "walking": "walk", "hiking": "walk",
    "breathwork": "other", "meditation": "other", "yoga": "other",
}


def _days(start: str, end: str):
    day, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    while day <= last:
        yield day.isoformat()
        day += dt.timedelta(days=1)


def activity_coverage(snaps: Snapshots) -> dict:
    """date → set of activity kinds whose list was captured for that date.

    A paginated query covers its whole start..end range only when every page 0..N of it was
    captured and the last one says has_more=false. Otherwise each page only covers the dates
    its own items span (page 0 up to end_date). A date missing here (or missing a kind) is
    unknown, not a rest day."""
    covered = {}

    def mark(kinds, start, end):
        for day in _days(start, end):
            covered.setdefault(day, set()).update(kinds)

    queries = {}
    for entry in snaps.find("get_activities_by_date"):
        args = entry["args"]
        if not args.get("start_date") or not args.get("end_date"):
            continue
        key = (args["start_date"], args["end_date"], args.get("activity_type", ""), args.get("page_size"))
        queries.setdefault(key, {})[args.get("page", 0)] = snaps.doc(entry["ref"])
    for (start, end, activity_type, _), pages in queries.items():
        kinds = LIST_COVERS.get(activity_type, set())
        numbers = sorted(pages)
        complete = numbers == list(range(len(numbers))) and not pages[numbers[-1]].get("has_more")
        if complete:
            mark(kinds, start, end)
            continue
        for n, doc in pages.items():
            dates = sorted(a["start_time"][:10] for a in doc.get("activities", []))
            if not dates:
                if not doc.get("has_more") and n == 0:
                    mark(kinds, start, end)  # an empty, complete answer: nothing in the range
                continue
            mark(kinds, dates[0] if doc.get("has_more") else start, end if n == 0 else dates[-1])
    return covered


def _span_summary(activities: list, calendar: dict, start: str, end: str) -> dict:
    groups, count, run_m, runs = {}, 0, 0.0, 0
    for a in activities:
        if start <= a["date"] <= end and calendar.get(a["date"], {}).get("main_covered"):
            g = TYPE_GROUPS.get(a["type"], "unknown")
            groups[g] = round(groups.get(g, 0) + (a["duration_s"] or 0), 1)
            count += 1
            if a["kind"] == "run":
                runs += 1
                run_m += a["distance_m"] or 0
    days = [d for d in _days(start, end)]
    covered = sum(1 for d in days if calendar.get(d, {}).get("main_covered"))
    return {"start": start, "end": end, "days": len(days), "covered_days": covered,
            "by_group": groups, "total_s": round(sum(groups.values()), 1), "count": count,
            "run_distance_m": round(run_m, 1), "run_count": runs}


def trends(activities: list, snaps: Snapshots, today: dt.date) -> dict:
    """Calendar heatmap, year-over-year balance, monthly and weekly series — all computed here.

    Only the activity kinds actually captured count: a day whose run and strength lists were
    both captured but has no activity is "no recorded activity"; a day outside every list is
    "not captured". The heatmap colour is training time (run + strength); walks, rides and
    other activities are counted separately. Missing durations are counted, never set to 0.
    """
    covered = activity_coverage(snaps)
    if not covered or not activities:
        return None
    first = max(min(covered), min(a["date"] for a in activities))  # before the first activity: account not in use
    last = max(covered)
    by_day = {}
    for a in activities:
        by_day.setdefault(a["date"], []).append(a)
    calendar = []
    for day in _days(first, last):
        items = by_day.get(day, [])
        row = {"date": day, "covered": sorted(covered.get(day, set())), "count": len(items)}
        for kind in TREND_KINDS:
            row[f"{kind}_s"] = round(sum(a["duration_s"] or 0 for a in items if a["kind"] == kind), 1)
        row["training_count"] = sum(1 for a in items if a["kind"] in ("run", "strength"))
        row["training_s"] = round(row["run_s"] + row["strength_s"], 1)
        row["missing_duration"] = sum(1 for a in items if a["duration_s"] is None)
        row["total_s"] = round(sum(row[f"{k}_s"] for k in TREND_KINDS), 1)
        # "main" = both run and strength lists captured, so an empty day really had none of either
        row["main_covered"] = {"run", "strength"} <= covered.get(day, set())
        calendar.append(row)
    cal = {r["date"]: r for r in calendar}

    main_days = [r for r in calendar if r["main_covered"]]
    active = [r for r in main_days if r["training_count"]]
    streak = best = 0
    best_end = None
    for r in calendar:
        if r["main_covered"] and r["training_count"]:
            streak += 1
            if streak > best:
                best, best_end = streak, r["date"]
        else:
            streak = 0  # an uncovered day also breaks the streak: we cannot claim it was active

    months = {}
    for r in calendar:
        if not r["main_covered"]:
            continue
        m = months.setdefault(r["date"][:7], {"month": r["date"][:7], "covered_days": 0, "by_type": {}, "by_group": {},
                                              "total_s": 0.0, "count": 0, "run_distance_m": 0.0, "run_count": 0,
                                              "strength_count": 0, "missing_values": 0})
        m["covered_days"] += 1
    for a in activities:
        m = months.get(a["date"][:7])
        if m is None or not cal.get(a["date"], {}).get("main_covered"):
            continue
        sec = a["duration_s"] or 0
        g = TYPE_GROUPS.get(a["type"], "unknown")
        m["by_type"][a["type"]] = round(m["by_type"].get(a["type"], 0) + sec, 1)
        m["by_group"][g] = round(m["by_group"].get(g, 0) + sec, 1)
        m["total_s"] = round(m["total_s"] + sec, 1)
        m["count"] += 1
        if a["kind"] == "run":
            m["run_count"] += 1
            m["run_distance_m"] = round(m["run_distance_m"] + (a["distance_m"] or 0), 1)
            m["missing_values"] += a["distance_m"] is None
        elif a["kind"] == "strength":
            m["strength_count"] += 1
    for m in months.values():
        y, mo = map(int, m["month"].split("-"))
        m["days_in_month"] = (dt.date(y + mo // 12, mo % 12 + 1, 1) - dt.date(y, mo, 1)).days
        m["partial"] = m["covered_days"] < m["days_in_month"]

    # year-over-year: Jan 1 → the last covered day this year, against the same span last year
    end_day = min(dt.date.fromisoformat(last), today)
    this_start = dt.date(end_day.year, 1, 1)
    try:
        prev_end = end_day.replace(year=end_day.year - 1)
    except ValueError:  # Feb 29
        prev_end = end_day.replace(year=end_day.year - 1, day=28)
    yoy = {"this": _span_summary(activities, cal, this_start.isoformat(), end_day.isoformat()),
           "previous": _span_summary(activities, cal, dt.date(end_day.year - 1, 1, 1).isoformat(), prev_end.isoformat())}

    return {
        "first": first,
        "last": last,
        "calendar": calendar,
        "covered_main_days": len(main_days),
        "active_days": len(active),
        "longest_streak": {"days": best, "end": best_end},
        "months": sorted(months.values(), key=lambda m: m["month"]),
        "yoy": yoy,
        "weeks": weekly_summary(activities, limit=None)[:26],
        "types": sorted({a["type"] for a in activities}),
        "type_groups": TYPE_GROUPS,
    }


WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]


def normalize_hrv(snaps: Snapshots, calendar: list):
    """Nightly HRV from get_hrv_trend snapshots (newest capture wins per date), with that
    day's training time next to it. Shown side by side only; no correlation is computed."""
    found = snaps.find("get_hrv_trend")
    if not found:
        return None
    days, refs = {}, []
    for entry in reversed(found):  # oldest first, newer captures overwrite
        refs.append(entry["ref"])
        for d in snaps.doc(entry["ref"]).get("trend", []):
            days[d["date"]] = {"date": d["date"], "avg_ms": d.get("last_night_avg_hrv_ms"), "weekly_ms": d.get("weekly_avg_hrv_ms"),
                               "high_ms": d.get("last_night_5min_high_hrv_ms"), "status": d.get("status"), "src": entry["ref"]}
    cal = {r["date"]: r for r in calendar or []}
    series = []
    for date in sorted(days):
        row = dict(days[date])
        c = cal.get(date)
        row["training_s"] = c["training_s"] if c and c["main_covered"] else None
        series.append(row)
    values = [r["avg_ms"] for r in series if r["avg_ms"] is not None]
    weekdays = []
    for i, label in enumerate(WEEKDAYS):
        vals = [r["avg_ms"] for r in series if r["avg_ms"] is not None and dt.date.fromisoformat(r["date"]).weekday() == i]
        weekdays.append({"weekday": label, "n": len(vals), "mean_ms": round(sum(vals) / len(vals), 1) if vals else None,
                         "min_ms": min(vals) if vals else None, "max_ms": max(vals) if vals else None})
    return {
        "days": series,
        "first": series[0]["date"] if series else None,
        "last": series[-1]["date"] if series else None,
        "mean_ms": round(sum(values) / len(values), 1) if values else None,
        "min": min(series, key=lambda r: r["avg_ms"] or 1e9) if values else None,
        "max": max(series, key=lambda r: r["avg_ms"] or -1) if values else None,
        "unbalanced_days": sum(1 for r in series if r["status"] == "UNBALANCED"),
        "weekdays": weekdays,
        "srcs": refs,
    }


INBODY_FIELDS = {
    "weight_kg": "體重",
    "percent_body_fat": "體脂率",
    "skeletal_muscle_mass_kg": "骨骼肌量",
    "body_fat_mass_kg": "體脂肪量",
    "total_body_water_kg": "總體水分",
    "bmi": "BMI",
}


# InBody result-sheet ranges (MFA block of get_scan): device-provided, based on height and sex
INBODY_RANGES = {
    "weight_kg": ("WT", "WT_MIN", "WT_MAX"),
    "skeletal_muscle_mass_kg": ("SMM", "SMM_MIN", "SMM_MAX"),
    "body_fat_mass_kg": ("BFM", "PBFM_MIN", "PBFM_MAX"),  # BFM value lives in BCA; its range in MFA
    "percent_body_fat": ("PBF", "PBF_MIN", "PBF_MAX"),
    "bmi": ("BMI", "BMI_MIN", "BMI_MAX"),
}


def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number


def inbody_detail(scan: dict, ref: str) -> dict:
    """One full scan: values, InBody's own standard ranges, fat-free mass. A range of 0–0
    means the device does not provide it; it is dropped, never shown as a range."""
    bca, mfa = scan.get("BCA", {}), scan.get("MFA", {})
    metrics = {}
    for key, (field, lo, hi) in INBODY_RANGES.items():
        value = _num(mfa.get(field)) if field in mfa else _num(bca.get(field))
        low, high = _num(mfa.get(lo)), _num(mfa.get(hi))
        rng = {"low": low, "high": high} if low is not None and high and high > low else None
        verdict = None
        if value is not None and rng:
            verdict = "below" if value < low else "above" if value > high else "within"
        metrics[key] = {"value": value, "range": rng, "verdict": verdict}
    weight, fat, ffm = _num(bca.get("WT")), _num(bca.get("BFM")), _num(bca.get("FFM"))
    return {
        "datetime": scan.get("datetime"),
        "equipment": (scan.get("summary") or {}).get("equipment"),
        "metrics": metrics,
        "composition": {"weight_kg": weight, "body_fat_mass_kg": fat, "fat_free_mass_kg": ffm,
                        "skeletal_muscle_mass_kg": _num(mfa.get("SMM")), "total_body_water_kg": _num(bca.get("TBW")),
                        # fat + fat-free should equal weight; reported so the page can show the rounding gap
                        "sum_check_kg": round(fat + ffm - weight, 2) if None not in (weight, fat, ffm) else None},
        "src": ref,
    }


def normalize_body(snaps: Snapshots):
    found = snaps.find("list_scans", server="inbody")
    if not found:
        return None
    ref = found[0]["ref"]
    scans = []
    for s in snaps.doc(ref)["scans"]:
        row = {"datetime": s["datetime"], "date": s["datetime"][:10], "equipment": s.get("equipment")}
        for key in INBODY_FIELDS:
            value = s.get(key)
            row[key] = float(value) if value not in (None, "") else None
        scans.append(row)
    days = {}
    for s in scans:
        days.setdefault(s["date"], []).append(s)
    daily = []
    for date, group in sorted(days.items()):
        entry = {"date": date, "scans": len(group)}
        for key in INBODY_FIELDS:
            values = [g[key] for g in group if g[key] is not None]
            entry[key] = round(sum(values) / len(values), 2) if values else None
            entry[f"{key}_spread"] = round(max(values) - min(values), 2) if len(values) > 1 else 0.0
            entry[f"{key}_min"] = min(values) if values else None
            entry[f"{key}_max"] = max(values) if values else None
        entry["times"] = sorted(g["datetime"][11:16] for g in group)
        daily.append(entry)
    unavailable = []
    detail = None
    full = snaps.find("get_scan", server="inbody")
    if full:
        scan = snaps.doc(full[0]["ref"])["scan"]
        bca, mfa = scan.get("BCA", {}), scan.get("MFA", {})
        unavailable = [k for k in ("ICW", "ECW", "PROTEIN", "MINERAL", "SLM", "ICWRA", "ICWRL", "ICWLL") if bca.get(k) in ("0", 0)]
        detail = inbody_detail(scan, full[0]["ref"])
    count = snaps.find("get_scan_count", server="inbody")
    return {
        "fields": INBODY_FIELDS,
        "scans": scans,
        "daily": daily,
        "latest": scans[0] if scans else None,
        "max_same_day_spread": {k: max((d[f"{k}_spread"] for d in daily), default=0.0) for k in INBODY_FIELDS},
        "unavailable_fields": unavailable,
        "total_scans_in_account": snaps.doc(count[0]["ref"]).get("scan_count") if count else None,
        "detail": detail,
        # the full scan must be the same measurement as the latest list entry, or its ranges are not shown as "latest"
        "detail_matches_latest": bool(detail and scans and (detail["datetime"] or "")[:16] == scans[0]["datetime"][:16]),
        "src": ref,
        "detail_src": full[0]["ref"] if full else None,
    }


# ── Insight verification ─────────────────────────────────────────────────────


def same(a, b, tolerance=0.0) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tolerance
    return a == b


def verify_evidence(item: dict, snaps: Snapshots, details: dict):
    values, published = {}, []
    for ev in item["evidence"]:
        eid, kind = ev["id"], ev["kind"]
        if not eid.isidentifier():
            raise BuildError(f"evidence id {eid!r} must be an identifier")
        if eid in values:
            raise BuildError(f"duplicate evidence id {eid}")
        if kind in ("garmin", "inbody"):
            try:
                actual = resolve(snaps.doc(ev["snapshot"]), ev["path"])
            except (KeyError, IndexError, TypeError) as e:
                raise BuildError(f"{eid}: path {ev['path']} not found ({e})")
            if not same(actual, ev["value"], ev.get("tolerance", 0)):
                raise BuildError(f"{eid}: snapshot has {actual!r}, insight says {ev['value']!r}")
        elif kind == "computed":
            # `of` picks which build.py result the path is read from (default: the lap analysis)
            scope = ev.get("of", "analysis")
            if scope not in ("analysis", "execution", "weather"):
                raise BuildError(f"{eid}: unknown computed scope {scope!r}")
            analysis = details.get(str(ev["activity_id"]), {}).get(scope)
            if analysis is None:
                raise BuildError(f"{eid}: no computed {scope} for activity {ev['activity_id']}")
            try:
                actual = resolve(analysis, ev["path"])
            except (KeyError, IndexError, TypeError) as e:
                raise BuildError(f"{eid}: computed path {ev['path']} not found ({e})")
            if not same(actual, ev["value"], ev.get("tolerance", 0)):
                raise BuildError(f"{eid}: build.py computed {actual!r}, insight says {ev['value']!r}")
        elif kind == "derived":
            missing = [i for i in ev["from"] if i not in values]
            if missing:
                raise BuildError(f"{eid}: cites unknown or later evidence {missing}")
            scope = {i: values[i] for i in ev["from"]}
            try:
                actual = safecalc.evaluate(ev["calc"], scope)
            except safecalc.CalcError as e:
                raise BuildError(f"{eid}: calc rejected: {e}")
            if not same(actual, ev["value"], ev.get("tolerance", 0.01)):
                raise BuildError(f"{eid}: {ev['calc']} = {actual!r}, insight says {ev['value']!r}")
        elif kind == "context":
            if not ev.get("source"):
                raise BuildError(f"{eid}: context evidence needs a source")
        else:
            raise BuildError(f"{eid}: unknown kind {kind}")
        values[eid] = ev.get("value")
        published.append(ev)
    return values, published


def verify_claims(node, values: dict, where: str):
    if isinstance(node, dict):
        if CLAIM_KEYS & node.keys() or "evidence" in node:
            cited = node.get("evidence")
            if not cited:
                raise BuildError(f"{where}: claim without evidence: {node}")
            unknown = [c for c in cited if c not in values]
            if unknown:
                raise BuildError(f"{where}: cites unknown evidence {unknown}")
        for field, eid in node.get("bind", {}).items():
            if eid not in values:
                raise BuildError(f"{where}.bind.{field}: unknown evidence {eid}")
            if not same(node.get(field), values[eid]):
                raise BuildError(f"{where}.{field} = {node.get(field)!r}, but {eid} = {values[eid]!r}")
        for key, child in node.items():
            if key != "bind":
                verify_claims(child, values, f"{where}.{key}")
    elif isinstance(node, list):
        for i, child in enumerate(node):
            verify_claims(child, values, f"{where}[{i}]")


def insight_meta(item: dict, file_name: str, snaps: Snapshots, activities: dict, snapshots: dict) -> dict:
    """Subject, kind and timing of an insight, checked against the data it cites.

    Insight files from schema 2 have no `subject`/`kind`; they are read as an activity
    insight whose briefing was written after the run (retrospective) plus a post-run review.
    """
    generated = item.get("generated") or {}
    if not generated.get("at"):
        raise BuildError("generated.at is required")
    written = parse_time(generated.get("updated_at") or generated["at"])
    cited = sorted({e["snapshot"] for e in item["evidence"] if e.get("snapshot")})
    fetched = {e["ref"]: e["fetched_at"] for e in snaps.entries}
    for ref in cited:
        if parse_time(fetched[ref]) > written:
            raise BuildError(f"cites {ref} captured {fetched[ref]}, after the insight was written ({generated.get('updated_at') or generated['at']})")
    data_as_of = item.get("data_as_of") or (max((fetched[r] for r in cited), key=parse_time) if cited else None)
    if data_as_of and parse_time(data_as_of) > written:
        raise BuildError("data_as_of is later than the time the insight was written")

    subject = item.get("subject")
    if subject is None:  # schema 2
        subject = {"type": "activity", "activity_id": item["activity"]["garmin_activity_id"]}
    kind = item.get("kind")
    if subject["type"] == "activity":
        activity = activities.get(str(subject["activity_id"]))
        start = parse_time(activity["start_local"]) if activity else None
        if kind is None:
            kind = "post_run"
        if kind == "pre_run":
            raise BuildError("an activity insight cannot be pre_run; bind a pre-run insight to a workout snapshot")
        # the briefing half of an activity insight is labelled by when it was written
        briefing_kind = "pre_run" if start and written < start else "retrospective"
        return {"subject": subject, "kind": kind, "briefing_kind": briefing_kind if item.get("briefing") else None,
                "written_at": generated.get("updated_at") or generated["at"], "data_as_of": data_as_of,
                "activity_known": activity is not None, "cited_snapshots": cited}
    if subject["type"] == "workout_snapshot":
        snap = snapshots.get(subject.get("snapshot_id"))
        if snap is None:
            raise BuildError(f"subject snapshot {subject.get('snapshot_id')} is not a captured workout snapshot")
        if snap["src"] not in cited and (snap["detail"] or {}).get("src") not in cited:
            raise BuildError("a workout-snapshot insight must cite that snapshot's own files")
        if kind not in INSIGHT_KINDS - {"post_run"}:
            raise BuildError(f"workout-snapshot insight kind must be pre_run or retrospective, not {kind!r}")
        return {"subject": subject, "kind": kind, "briefing_kind": kind, "written_at": generated.get("updated_at") or generated["at"],
                "data_as_of": data_as_of, "garmin_uuid": snap["garmin_uuid"], "date": snap["date"], "cited_snapshots": cited}
    raise BuildError(f"unknown subject type {subject.get('type')!r}")


def check_pre_run_timing(insights: list, pairings: list, activities: dict):
    """A pre-run insight must be written before any run that is paired with its workout date."""
    for item in insights:
        meta = item["meta"]
        if meta["kind"] != "pre_run" or meta["subject"]["type"] != "workout_snapshot":
            continue
        for p in pairings:
            if p["date"] == meta["date"] and p["activity_id"]:
                start = parse_time(activities[str(p["activity_id"])]["start_local"])
                if parse_time(meta["written_at"]) >= start:
                    raise BuildError(f"{item['id']}: marked pre_run but written after the run started ({start.isoformat()})")


def load_insights(insights_dir: Path, snaps: Snapshots, details: dict, activities: dict, snapshots: dict, log) -> list:
    insights = []
    for file in sorted(insights_dir.glob("*.json")):
        item = json.loads(file.read_text())
        try:
            values, published = verify_evidence(item, snaps, details)
            verify_claims({k: v for k, v in item.items() if k != "evidence"}, values, "item")
            item["meta"] = insight_meta(item, file.name, snaps, activities, snapshots)
        except BuildError as e:
            raise BuildError(f"{file.name}: {e}")
        if item["meta"]["subject"]["type"] == "activity" and not item["meta"]["activity_known"]:
            log(f"! {file.name}: activity {item['meta']['subject']['activity_id']} is not in any activity list")
        item["evidence"] = published
        insights.append(item)
        log(f"✓ {file.name}: {item['meta']['kind']}, {len(published)} evidence entries verified")
    return insights


# ── Main ─────────────────────────────────────────────────────────────────────


def build(data_dir: Path, dataset: str, log=print, as_of=None) -> dict:
    settings_file = data_dir / "dataset.json"
    settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
    as_of = parse_time(as_of or settings.get("as_of") or dt.datetime.now(TAIPEI).isoformat(timespec="minutes")).astimezone(TAIPEI)
    snaps = Snapshots(data_dir / "raw")
    activities = normalize_activities(snaps)
    by_id = {str(a["id"]): a for a in activities}
    detail_ids = {a["id"] for a in activities} & {e["args"].get("activity_id") for e in snaps.entries}
    details = activity_details(snaps, sorted(detail_ids))
    rules = load_rules()
    for aid, detail in details.items():
        execution = execution_score(detail.get("analysis"), detail.get("weather"), rules)
        if execution and aid in by_id:
            execution["garmin_score"] = (detail.get("summary") or {}).get("garmin_execution_score")
            execution["line_text"] = line_text(by_id[aid], execution)
            detail["execution"] = execution
    snapshots = workout_snapshots(snaps)
    # what to call the main set in plain words (Base → 有氧跑, Tempo → 節奏跑); same table as the score
    for snap in snapshots:
        if snap["detail"]:
            snap["detail"]["main_label"] = rules["execution_score"]["main_labels"].get(snap["name"])
    snapshot_index = {s["id"]: s for s in snapshots}
    pairings = pair_activities(activities, snapshots, details, as_of.date().isoformat())
    insights = load_insights(data_dir / "insights", snaps, details, by_id, snapshot_index, log)
    check_pre_run_timing(insights, pairings, by_id)
    for a in activities:
        a["insight"] = next((i["id"] for i in insights if i["meta"]["subject"].get("activity_id") == a["id"]), None)
        a["has_analysis"] = bool(details.get(str(a["id"]), {}).get("analysis", {}).get("workout"))
        a["pairing"] = next((p for p in pairings if p["activity_id"] == a["id"]), None)
    captured = [e["fetched_at"] for e in snaps.entries]
    site = {
        "schema_version": SCHEMA_VERSION,
        "built_at": dt.datetime.now(TAIPEI).isoformat(timespec="seconds"),
        "as_of": as_of.isoformat(timespec="minutes"),
        "timezone": "Asia/Taipei",
        "dataset": {"kind": dataset, "label": DATASETS[dataset], "scenario": settings.get("scenario"),
                    "latest_capture": max(captured, key=parse_time) if captured else None},
        "plan": normalize_plan(snaps, snapshots, as_of.date(), activities, details),
        "workout_snapshots": snapshots,
        "pairings": pairings,
        "races": normalize_races(snaps),
        "hr_zones": normalize_hr_zones(snaps),
        "profile": load_profile(data_dir),
        "activities": activities,
        "weeks": weekly_summary(activities),
        "trends": trends(activities, snaps, as_of.date()),
        "details": details,
        "body": normalize_body(snaps),
        "insights": insights,
        "sources": snaps.entries,
    }
    site["hrv"] = normalize_hrv(snaps, (site["trends"] or {}).get("calendar"))
    if site["trends"]:
        site["trends"]["highlights"] = trend_highlights(site["trends"], site["hrv"], as_of.date())
    if site["body"]:
        site["body"]["highlights"] = body_highlights(site["body"], as_of.date(), rules)
    site["context"] = context_report.report(site, as_of, parse_time)
    return site


def _md(date: str) -> str:
    return f"{int(date[5:7])}/{int(date[8:10])}"


def trend_highlights(trends, hrv, today: dt.date) -> list:
    """A few plain sentences for the top of the trends page; every number comes from `trends` / `hrv`."""
    if not trends:
        return []
    out = []
    yoy = trends.get("yoy") or {}
    this, prev = yoy.get("this"), yoy.get("previous")
    if this and prev and this.get("run_distance_m") is not None and prev.get("run_distance_m") is not None:
        a, b = this["run_distance_m"] / 1000, prev["run_distance_m"] / 1000
        head = f"今年 {_md(this['start'])}–{_md(this['end'])} 跑了 {a:,.0f} km（{this['run_count']} 次）"
        if not prev.get("covered_days"):
            out.append({"text": head + "；去年同一段日期沒有擷取資料，無法比較。"})
        else:
            word = "多" if a >= b else "少"
            out.append({"text": f"{head}，比去年同一段日期{word} {abs(a - b):,.0f} km。", "tone": "ok" if a >= b else "warn"})
    weeks = sorted(trends.get("weeks") or [], key=lambda w: w["week_start"])
    done = [w for w in weeks if dt.date.fromisoformat(w["week_start"]) + dt.timedelta(days=6) < today]
    if len(done) >= 8:
        recent = sum(w["run_distance_m"] or 0 for w in done[-4:]) / 4000
        before = sum(w["run_distance_m"] or 0 for w in done[-8:-4]) / 4000
        out.append({"text": f"最近 4 個完整週平均每週跑 {recent:.1f} km，再前 4 週是 {before:.1f} km（{recent - before:+.1f} km）。"})
    start = (today - dt.timedelta(days=30)).isoformat()
    last30 = [c for c in trends.get("calendar") or [] if start < c["date"] <= today.isoformat()]
    if last30:
        trained = sum(1 for c in last30 if c.get("training_count"))
        known = sum(1 for c in last30 if c.get("main_covered"))
        out.append({"text": f"最近 30 天有 {trained} 天跑步或重訓（其中 {known} 天有擷取到活動清單）。"})
    if hrv and hrv.get("days"):
        nights = sorted(hrv["days"], key=lambda d: d["date"])[-7:]
        avg = sum(d["avg_ms"] for d in nights) / len(nights)
        out.append({"text": f"最近 {len(nights)} 晚的夜間 HRV 平均 {avg:.0f} ms；{_md(hrv['first'])}–{_md(hrv['last'])} 整段平均 {hrv['mean_ms']:g} ms。"
                            "HRV 只和訓練並排呈現，不推論原因。", "tone": "muted"})
    return out


def body_highlights(body, today: dt.date, rules: dict) -> list:
    """Latest InBody values, the change since the previous day measured (against same-day noise), and age."""
    if not body or not body.get("latest"):
        return []
    latest, fields, noise = body["latest"], body["fields"], body.get("max_same_day_spread") or {}
    out = [{"text": f"最新量測 {_md(latest['date'])}：體重 {latest['weight_kg']:g} kg、體脂率 {latest['percent_body_fat']:g}%、"
                    f"骨骼肌量 {latest['skeletal_muscle_mass_kg']:g} kg。"}]
    daily = sorted(body.get("daily") or [], key=lambda d: d["date"])
    if len(daily) >= 2:
        cur, prev = daily[-1], daily[-2]
        parts = []
        for key, unit in (("weight_kg", " kg"), ("percent_body_fat", " 個百分點"), ("skeletal_muscle_mass_kg", " kg")):
            if cur.get(key) is None or prev.get(key) is None:
                continue
            change = round(cur[key] - prev[key], 2)
            limit = noise.get(key) or 0
            if change == 0:
                parts.append(f"{fields[key]} 持平")
                continue
            verdict = "在同日重測的差距內，先當作沒變" if abs(change) <= limit else f"超過同日重測的差距 {limit:g}"
            parts.append(f"{fields[key]} {change:+g}{unit}（{verdict}）")
        if parts:
            out.append({"text": f"和上一次 {_md(prev['date'])} 比（同一天量多次取平均）：" + "；".join(parts) + "。"})
    age = (today - dt.date.fromisoformat(latest["date"])).days
    stale = rules["context"]["inbody_stale_after_days"]
    out.append({"text": f"距離上次量測 {age} 天" + ("。" if age <= stale else f"，已超過 {stale} 天，趨勢可能不是最新。"),
                "tone": "warn" if age > stale else None})
    return out  # the page's own card already says body composition is background only


def default_out(dataset: str) -> Path:
    return SITE_DATA / dataset / "site.json"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", choices=sorted(DATASETS), default="real")
    parser.add_argument("--data-dir", type=Path, help="override data/<dataset> (used by tests)")
    parser.add_argument("--out", type=Path, help="default: site/data/<dataset>/site.json")
    parser.add_argument("--as-of", help="reference time for freshness checks (default: now, Asia/Taipei)")
    args = parser.parse_args(argv)
    args.out = args.out or default_out(args.dataset)
    data_dir = args.data_dir or ROOT / "data" / args.dataset
    if not data_dir.exists():
        print(f"✗ {data_dir} 不存在。真實資料只在本機；沒有的話用 --dataset demo。", file=sys.stderr)
        return 1
    try:
        site = build(data_dir, args.dataset, as_of=args.as_of)
    except BuildError as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(site, ensure_ascii=False, indent=1) + "\n")
    print(
        f"→ {args.out}: [{args.dataset}] {len(site['activities'])} activities, "
        f"{len(site['plan']['days']) if site['plan'] else 0} plan days, "
        f"{len(site['insights'])} insight(s), {len(site['sources'])} snapshots, "
        f"{sum(r['status'] == 'triggered' for r in site['context']['rules'])} alert rule(s) triggered"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
