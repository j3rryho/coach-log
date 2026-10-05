"""Build site/data/site.json from local Garmin MCP snapshots and Claude-authored insights.

    data/raw/<capture-date>/manifest.json   raw MCP responses: tool, args, fetched_at, sha256
    data/insights/*.json                    coach briefings / reviews written by Claude Code
            |
            v   python3 build.py   (standard library only; stops on any mismatch)
    site/data/site.json                     the only file the website reads

Everything on the site is either
  - normalized deterministically from a raw snapshot (plan, activities, laps, races), or
  - an insight whose every claim cites evidence that this script re-checks:
      garmin   value at `path` in a snapshot must equal `value`
      derived  `calc` over the cited evidence must reproduce `value`
      context  non-Garmin fact; must name its `source`
    and whose structured fields listed in `bind` must equal the evidence they name.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
INSIGHTS_DIR = ROOT / "data" / "insights"
OUT_FILE = ROOT / "site" / "data" / "site.json"

SCHEMA_VERSION = 1
RUN_TYPES = {"running", "track_running", "treadmill_running", "trail_running"}
STRENGTH_TYPES = {"strength_training"}
# A dict carrying any of these keys is a claim shown to the reader and must cite evidence.
CLAIM_KEYS = {"text", "label", "field"}
CALC_FUNCS = {"round": round, "min": min, "max": max, "sum": sum, "abs": abs}
PATH_SEGMENT = re.compile(r"([^.\[\]]+)|\[([^\]]+)\]")


class BuildError(Exception):
    pass


# ── Snapshots ────────────────────────────────────────────────────────────────


class Snapshots:
    """Every raw MCP response listed in a manifest, hash-checked on load."""

    def __init__(self, raw_dir: Path):
        self.entries = []
        for manifest_file in sorted(raw_dir.glob("*/manifest.json")):
            manifest = json.loads(manifest_file.read_text())
            for entry in manifest["files"]:
                file = manifest_file.parent / entry["file"]
                if hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]:
                    raise BuildError(f"{file.relative_to(ROOT)}: sha256 differs from manifest")
                ref = f"{manifest_file.parent.name}/{entry['file']}"
                self.entries.append(
                    {
                        "ref": ref,
                        "tool": entry["tool"],
                        "args": entry["args"],
                        "fetched_at": entry["fetched_at"],
                        "capture": entry["capture"],
                        "sha256": entry["sha256"],
                        "mcp_server": manifest.get("mcp_server"),
                    }
                )
        self._docs = {}

    def doc(self, ref: str):
        if ref not in self._docs:
            if not any(e["ref"] == ref for e in self.entries):
                raise BuildError(f"{ref}: not listed in any manifest")
            self._docs[ref] = json.loads((RAW_DIR / ref).read_text())
        return self._docs[ref]

    def meta(self, ref: str) -> dict:
        return next(e for e in self.entries if e["ref"] == ref)

    def find(self, tool: str, **args) -> list:
        """Entries for `tool` whose args include `args`, newest first."""
        hits = [
            e
            for e in self.entries
            if e["tool"] == tool and all(e["args"].get(k) == v for k, v in args.items())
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


# ── Deterministic normalization ─────────────────────────────────────────────


def pace_s_per_km(speed_mps):
    return round(1000 / speed_mps, 2) if speed_mps else None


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
                "pace_s_per_km": round(duration / distance * 1000, 2) if kind == "run" and distance > 0 else None,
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


def activity_details(snaps: Snapshots, activity_ids) -> dict:
    details = {}
    for activity_id in activity_ids:
        detail = {}
        summary = snaps.find("get_activity", activity_id=activity_id)
        if summary:
            s = snaps.doc(summary[0]["ref"])
            detail["summary"] = {
                "training_effect": s.get("training_effect"),
                "training_effect_label": s.get("training_effect_label"),
                "training_load": s.get("training_load"),
                "avg_cadence": s.get("avg_cadence"),
                "rpe": s.get("workout_rpe"),
                "feel": s.get("workout_feel"),
                "src": summary[0]["ref"],
            }
        for entry in snaps.find("get_activity_fit_messages", activity_id=activity_id):
            laps = [m for m in snaps.doc(entry["ref"])["messages"] if m["type"] == "lap"]
            if not laps:
                continue
            detail["laps"] = []
            for i, lap in enumerate(laps):
                f = fit_fields(lap)
                detail["laps"].append(
                    {
                        "n": i + 1,
                        "time_s": f.get("total_timer_time"),
                        "distance_m": f.get("total_distance"),
                        "avg_hr": f.get("avg_heart_rate"),
                        "max_hr": f.get("max_heart_rate"),
                        "pace_s_per_km": pace_s_per_km(f.get("enhanced_avg_speed")),
                        "workout_step": f.get("wkt_step_index"),
                    }
                )
            detail["laps_src"] = entry["ref"]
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
        # Garmin sends m/s and its "low" is often the faster end; order by speed instead.
        return {
            "type": "pace",
            "fast_s_per_km": pace_s_per_km(max(low, high)),
            "slow_s_per_km": pace_s_per_km(min(low, high)),
        }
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
            "url": e.get("url"),
            "src": ref,
        }
        for e in snaps.doc(ref)["events"]
        if e.get("is_race")
    ]


# ── Insight verification ─────────────────────────────────────────────────────


def same(a, b, tolerance=0.0) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tolerance
    return a == b


def verify_evidence(item: dict, snaps: Snapshots):
    values, published = {}, []
    for ev in item["evidence"]:
        eid, kind = ev["id"], ev["kind"]
        if not eid.isidentifier():
            raise BuildError(f"evidence id {eid!r} must be an identifier")
        if eid in values:
            raise BuildError(f"duplicate evidence id {eid}")
        if kind == "garmin":
            try:
                actual = resolve(snaps.doc(ev["snapshot"]), ev["path"])
            except (KeyError, IndexError, TypeError) as e:
                raise BuildError(f"{eid}: path {ev['path']} not found ({e})")
            if not same(actual, ev["value"], ev.get("tolerance", 0)):
                raise BuildError(f"{eid}: snapshot has {actual!r}, insight says {ev['value']!r}")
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


def load_insights(snaps: Snapshots, activity_ids: set) -> list:
    insights = []
    for file in sorted(INSIGHTS_DIR.glob("*.json")):
        item = json.loads(file.read_text())
        try:
            values, published = verify_evidence(item, snaps)
            verify_claims({k: v for k, v in item.items() if k != "evidence"}, values, "item")
        except BuildError as e:
            raise BuildError(f"{file.relative_to(ROOT)}: {e}")
        if item["activity"]["garmin_activity_id"] not in activity_ids:
            print(f"! {file.name}: activity {item['activity']['garmin_activity_id']} is not in any activity list")
        item["evidence"] = published
        insights.append(item)
        print(f"✓ {file.name}: {len(published)} evidence entries verified")
    return insights


# ── Main ─────────────────────────────────────────────────────────────────────


def build() -> dict:
    snaps = Snapshots(RAW_DIR)
    activities = normalize_activities(snaps)
    ids = {a["id"] for a in activities}
    insights = load_insights(snaps, ids)
    for a in activities:
        a["insight"] = next(
            (i["id"] for i in insights if i["activity"]["garmin_activity_id"] == a["id"]), None
        )
    detail_ids = {a["id"] for a in activities} & {
        e["args"].get("activity_id") for e in snaps.entries
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "built_at": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "plan": normalize_plan(snaps),
        "races": normalize_races(snaps),
        "activities": activities,
        "details": activity_details(snaps, sorted(detail_ids)),
        "insights": insights,
        "sources": [{k: v for k, v in e.items()} for e in snaps.entries],
    }


def main() -> int:
    try:
        site = build()
    except BuildError as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(site, ensure_ascii=False, indent=1) + "\n")
    print(
        f"→ {OUT_FILE.relative_to(ROOT)}: {len(site['activities'])} activities, "
        f"{len(site['plan']['days']) if site['plan'] else 0} plan days, "
        f"{len(site['insights'])} insight(s), {len(site['sources'])} snapshots"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
