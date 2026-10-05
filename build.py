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
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = ROOT / "site" / "data" / "site.json"

SCHEMA_VERSION = 2
DATASETS = {
    "real": "真實資料：本機用 Garmin MCP／InBody MCP 擷取的個人資料",
    "demo": "示範資料：合成、去識別化的資料，用來展示功能與測試",
}
RUN_TYPES = {"running", "track_running", "treadmill_running", "trail_running"}
STRENGTH_TYPES = {"strength_training"}
# A dict carrying any of these keys is a claim shown to the reader and must cite evidence.
CLAIM_KEYS = {"text", "label", "field"}
CALC_FUNCS = {"round": round, "min": min, "max": max, "sum": sum, "abs": abs}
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
            distance = a.get("distance_meters") or 0
            duration = a.get("duration_seconds") or 0
            by_id[a["id"]] = {
                "id": a["id"],
                "name": a["name"],
                "type": a["type"],
                "kind": kind,
                "race": a.get("event_type") == "race",
                "start_local": a["start_time"].replace(" ", "T"),
                "date": a["start_time"][:10],
                "distance_m": round(distance, 1),
                "duration_s": round(duration, 1),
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
            s = snaps.doc(summary[0]["ref"])
            detail["summary"] = {
                "training_effect": s.get("training_effect"),
                "anaerobic_training_effect": s.get("anaerobic_training_effect"),
                "training_effect_label": s.get("training_effect_label"),
                "training_load": s.get("training_load"),
                "rpe": s.get("workout_rpe") / 10 if s.get("workout_rpe") else None,
                "feel": s.get("workout_feel"),
                "src": summary[0]["ref"],
            }
        for entry in snaps.find("get_activity_fit_messages", activity_id=activity_id):
            doc = snaps.doc(entry["ref"])
            if not any(m["type"] == "lap" for m in doc["messages"]):
                continue
            detail["analysis"] = analyze_fit(doc)
            detail["analysis_src"] = entry["ref"]
            break
        weather = snaps.find("get_activity_weather", activity_id=activity_id)
        if weather:
            w = snaps.doc(weather[0]["ref"])
            detail["weather"] = {
                "temp_c": w.get("temperature"),
                "dew_point_c": w.get("dew_point"),
                "feels_like_c": w.get("apparent_temperature"),
                "humidity": w.get("humidity_percent"),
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


def normalize_plan(snaps: Snapshots):
    windows = snaps.find("get_garmin_coach_workouts")
    if not windows:
        return None
    ref = windows[0]["ref"]
    window = snaps.doc(ref)
    days = []
    for w in window["workouts"]:
        day = {
            "date": w["date"],
            "uuid": w["workout_uuid"],
            "name": w.get("name"),
            "rest": bool(w.get("is_rest_day")),
            "workout_type": w.get("workout_type"),
            "completed": w.get("completed"),
            "estimated_duration_s": w.get("estimated_duration_seconds"),
            "src": ref,
        }
        detail = snaps.find("get_workout_by_id", workout_id=w["workout_uuid"])
        if detail:
            d = snaps.doc(detail[0]["ref"])
            day["detail"] = {
                "description": d.get("description"),
                "training_effect_label": d.get("training_effect_label"),
                "estimated_training_effect": d.get("estimated_training_effect"),
                "steps": [s for seg in d.get("segments", []) for s in normalize_steps(seg["steps"])],
                "src": detail[0]["ref"],
            }
        days.append(day)
    plan = window["plans"][0] if window.get("plans") else {}
    return {
        "name": plan.get("name"),
        "classification": plan.get("classification"),
        "captured_at": windows[0]["fetched_at"],
        "days": sorted(days, key=lambda d: d["date"]),
        "src": ref,
    }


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
            "src": ref,
        }
        for e in snaps.doc(ref)["events"]
        if e.get("is_race")
    ]


def weekly_summary(activities: list) -> list:
    """Monday-based weeks, newest first, for the most recent weeks that have activities."""
    weeks = {}
    for a in activities:
        day = dt.date.fromisoformat(a["date"])
        monday = (day - dt.timedelta(days=day.weekday())).isoformat()
        w = weeks.setdefault(monday, {"week_start": monday, "run_count": 0, "run_distance_m": 0.0,
                                      "run_time_s": 0.0, "longest_run_m": 0.0, "strength_count": 0, "strength_time_s": 0.0})
        if a["kind"] == "run":
            w["run_count"] += 1
            w["run_distance_m"] += a["distance_m"]
            w["run_time_s"] += a["duration_s"]
            w["longest_run_m"] = max(w["longest_run_m"], a["distance_m"])
        elif a["kind"] == "strength":
            w["strength_count"] += 1
            w["strength_time_s"] += a["duration_s"]
    out = sorted(weeks.values(), key=lambda w: w["week_start"], reverse=True)[:WEEKS_IN_SUMMARY]
    for w in out:
        for k in ("run_distance_m", "run_time_s", "longest_run_m", "strength_time_s"):
            w[k] = round(w[k], 1)
    return out


INBODY_FIELDS = {
    "weight_kg": "體重",
    "percent_body_fat": "體脂率",
    "skeletal_muscle_mass_kg": "骨骼肌量",
    "body_fat_mass_kg": "體脂肪量",
    "total_body_water_kg": "總體水分",
    "bmi": "BMI",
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
        daily.append(entry)
    unavailable = []
    full = snaps.find("get_scan", server="inbody")
    if full:
        bca = snaps.doc(full[0]["ref"])["scan"].get("BCA", {})
        unavailable = [k for k in ("ICW", "ECW", "PROTEIN", "MINERAL", "SLM", "ICWRA", "ICWRL", "ICWLL") if bca.get(k) in ("0", 0)]
    count = snaps.find("get_scan_count", server="inbody")
    return {
        "fields": INBODY_FIELDS,
        "scans": scans,
        "daily": daily,
        "latest": scans[0] if scans else None,
        "max_same_day_spread": {k: max((d[f"{k}_spread"] for d in daily), default=0.0) for k in INBODY_FIELDS},
        "unavailable_fields": unavailable,
        "total_scans_in_account": snaps.doc(count[0]["ref"]).get("scan_count") if count else None,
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
            analysis = details.get(str(ev["activity_id"]), {}).get("analysis")
            if analysis is None:
                raise BuildError(f"{eid}: no computed analysis for activity {ev['activity_id']}")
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
            actual = eval(ev["calc"], {"__builtins__": {}}, {**CALC_FUNCS, **scope})  # noqa: S307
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


def load_insights(insights_dir: Path, snaps: Snapshots, details: dict, activity_ids: set, log) -> list:
    insights = []
    for file in sorted(insights_dir.glob("*.json")):
        item = json.loads(file.read_text())
        try:
            values, published = verify_evidence(item, snaps, details)
            verify_claims({k: v for k, v in item.items() if k != "evidence"}, values, "item")
        except BuildError as e:
            raise BuildError(f"{file.name}: {e}")
        if item["activity"]["garmin_activity_id"] not in activity_ids:
            log(f"! {file.name}: activity {item['activity']['garmin_activity_id']} is not in any activity list")
        item["evidence"] = published
        insights.append(item)
        log(f"✓ {file.name}: {len(published)} evidence entries verified")
    return insights


# ── Main ─────────────────────────────────────────────────────────────────────


def build(data_dir: Path, dataset: str, log=print) -> dict:
    snaps = Snapshots(data_dir / "raw")
    activities = normalize_activities(snaps)
    ids = {a["id"] for a in activities}
    detail_ids = ids & {e["args"].get("activity_id") for e in snaps.entries}
    details = activity_details(snaps, sorted(detail_ids))
    insights = load_insights(data_dir / "insights", snaps, details, ids, log)
    for a in activities:
        a["insight"] = next((i["id"] for i in insights if i["activity"]["garmin_activity_id"] == a["id"]), None)
        a["has_analysis"] = bool(details.get(str(a["id"]), {}).get("analysis", {}).get("workout"))
    captured = [e["fetched_at"] for e in snaps.entries]
    return {
        "schema_version": SCHEMA_VERSION,
        "built_at": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "dataset": {"kind": dataset, "label": DATASETS[dataset], "latest_capture": max(captured) if captured else None},
        "plan": normalize_plan(snaps),
        "races": normalize_races(snaps),
        "activities": activities,
        "weeks": weekly_summary(activities),
        "details": details,
        "body": normalize_body(snaps),
        "insights": insights,
        "sources": snaps.entries,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", choices=sorted(DATASETS), default="real")
    parser.add_argument("--data-dir", type=Path, help="override data/<dataset> (used by tests)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    data_dir = args.data_dir or ROOT / "data" / args.dataset
    if not data_dir.exists():
        print(f"✗ {data_dir} 不存在。真實資料只在本機；沒有的話用 --dataset demo。", file=sys.stderr)
        return 1
    try:
        site = build(data_dir, args.dataset)
    except BuildError as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(site, ensure_ascii=False, indent=1) + "\n")
    print(
        f"→ {args.out}: [{args.dataset}] {len(site['activities'])} activities, "
        f"{len(site['plan']['days']) if site['plan'] else 0} plan days, "
        f"{len(site['insights'])} insight(s), {len(site['sources'])} snapshots"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
