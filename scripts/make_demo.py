"""Generate the synthetic, de-identified demo dataset in data/demo/.

    python3 scripts/make_demo.py && python3 build.py --dataset demo

Nothing here comes from a real account: names, IDs, dates and every number are
made up, but each file has the same shape as the real MCP response, so the demo
exercises the same build.py code path (and the tests use it as a fixture).
The demo insight's numbers are taken from build.py's own analysis of the demo
FIT file, so the verification gate passes for the same reason it does on real data.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402

DEMO = ROOT / "data" / "demo"
CAPTURE = "demo-2026-10"
RAW = DEMO / "raw" / CAPTURE
SERVER = "demo（合成資料）"
FETCHED = "2026-10-05T07:30+08:00"
ACTIVITY = 900000101  # the demo activity started from a Coach workout


def run(i, date, time, name, kind, km, minutes, hr):
    return {
        "id": 900000100 + i,
        "name": name,
        "type": kind,
        "event_type": "uncategorized",
        "start_time": f"{date} {time}",
        "distance_meters": km * 1000,
        "duration_seconds": minutes * 60,
        "calories": round(km * 70),
        "avg_hr_bpm": hr,
        "max_hr_bpm": hr + 12,
        "steps": round(km * 1000 / 1.0),
        "elevation_gain_meters": 3.0,
        "elevation_loss_meters": 3.0,
    }


RUNS = [
    run(1, "2026-10-04", "18:30:00", "示範 · Base", "running", 6.455, 42.0, 136),
    run(2, "2026-10-03", "19:00:00", "示範 · Long Run", "running", 14.0, 84.0, 142),
    run(3, "2026-10-01", "19:10:00", "示範 · Tempo", "track_running", 9.0, 46.0, 156),
    run(4, "2026-09-29", "19:00:00", "示範 · Base", "running", 6.5, 42.0, 138),
    run(5, "2026-09-27", "07:00:00", "示範 · Long Run", "running", 12.0, 72.0, 141),
    run(6, "2026-09-24", "19:00:00", "示範 · Sprint", "track_running", 5.5, 40.0, 133),
    run(7, "2026-09-22", "19:00:00", "示範 · Base", "running", 6.0, 40.0, 139),
]
STRENGTH = [
    {**run(20, "2026-10-02", "18:00:00", "示範 · 重訓（下肢）", "strength_training", 0, 50.0, 92), "distance_meters": 0.0},
    {**run(21, "2026-09-25", "18:00:00", "示範 · 重訓（上肢）", "strength_training", 0, 55.0, 88), "distance_meters": 0.0},
]

BASE_LAPS = [  # (seconds, metres, avg hr, max hr, workout step)
    (390, 1000, 128, 136, 0),
    (388, 1000, 134, 138, 0),
    (386, 1000, 136, 140, 0),
    (389, 1000, 137, 141, 0),
    (384, 1000, 139, 144, 0),
    (403, 1000, 140, 146, 0),
    (0, 0, 0, 0, None),  # placeholder replaced below
]
BASE_LAPS[-1] = (2400 - sum(l[0] for l in BASE_LAPS[:-1]), 155, 138, 142, 0)
COOLDOWN = (120, 300, 132, 136, None)  # jogged after the workout ended


def fields(**values):
    return [{"name": k, "value": v} for k, v in values.items()]


def fit_messages():
    messages = [
        {"type": "workout", "type_index": 0, "fields": fields(wkt_name="Base", unknown_17="135bpm", unknown_10=2400000, num_valid_steps=1, sport="running")},
        {"type": "workout_step", "type_index": 0, "fields": fields(duration_time=2400.0, duration_type="time", target_type="heart_rate",
                                                                   custom_target_heart_rate_low=122, custom_target_heart_rate_high=147, intensity=5)},
    ]
    for i, (sec, metres, hr, mx, step) in enumerate(BASE_LAPS + [COOLDOWN]):
        messages.append({"type": "lap", "type_index": i, "fields": fields(
            total_timer_time=float(sec), total_distance=float(metres), avg_heart_rate=hr, max_heart_rate=mx,
            enhanced_avg_speed=round(metres / sec, 3), wkt_step_index=step)})
    for i, m in enumerate(messages):
        m["message_index"] = i
    return {"activity_id": ACTIVITY, "source": "synthetic", "messages": messages}


def workout(uuid, name, description, seconds, kind, steps, te_label, te):
    return {"uuid": uuid, "name": name, "sport": "running", "created_date": "2026-10-05T07:30:00.0",
            "description": description, "estimated_duration_seconds": seconds, "workout_type": kind,
            "training_effect_label": te_label, "estimated_training_effect": te,
            "segments": [{"order": 1, "sport": "running", "steps": steps}]}


def hr_step(order, seconds):
    return {"order": order, "type": "interval", "end_condition": "time", "end_condition_value": float(seconds),
            "target_type": "heart.rate.zone", "target_value_low": 122.0, "target_value_high": 147.0}


def pace_step(order, kind, seconds, fast, slow):
    return {"order": order, "type": kind, "end_condition": "time", "end_condition_value": float(seconds),
            "target_type": "pace.zone", "target_value_low": fast, "target_value_high": slow}


PLAN = [
    ("2026-10-05", "demo-wk-1", "Base", "BASE", 2400, [hr_step(1, 2400)], "AEROBIC_BASE", 2.5),
    ("2026-10-06", "demo-wk-2", None, "FORCED_REST", None, None, None, None),
    ("2026-10-07", "demo-wk-3", "Tempo", "TEMPO", 3000, [
        pace_step(1, "warmup", 600, 3.2, 2.9),
        {"order": 4, "type": "repeat", "end_condition": "iterations", "end_condition_value": 2.0, "repeat_count": 2,
         "steps": [pace_step(2, "interval", 600, 3.8, 3.55), pace_step(3, "recovery", 180, 2.9, 2.3)]},
        pace_step(5, "cooldown", 600, 3.2, 2.9)], "TEMPO", 3.3),
    ("2026-10-08", "demo-wk-4", None, "FORCED_REST", None, None, None, None),
    ("2026-10-09", "demo-wk-5", "Base", "BASE", 1800, [hr_step(1, 1800)], "AEROBIC_BASE", 2.3),
    ("2026-10-10", "demo-wk-6", None, "FORCED_REST", None, None, None, None),
    ("2026-10-11", "demo-wk-7", "Long Run", "LONG_RUN", 4800, [hr_step(1, 4800)], "AEROBIC_BASE", 3.0),
]


def files():
    window = {"date": "2026-10-05", "plans": [{"name": "示範計畫（Half Marathon）", "training_plan_id": 1, "classification": "FBT_ADAPTIVE"}],
              "workouts": []}
    out = {}
    for date, uuid, name, kind, seconds, steps, te_label, te in PLAN:
        entry = {"date": date, "workout_uuid": uuid, "completed": False, "workout_type": kind}
        if name:
            entry.update(name=name, sport="running", estimated_duration_seconds=seconds)
            out[f"get_workout_by_id.{uuid}.json"] = ("get_workout_by_id", {"workout_id": uuid},
                                                     workout(uuid, name, "135bpm" if steps[0].get("target_type") == "heart.rate.zone" else name, seconds, kind, steps, te_label, te))
        else:
            entry["is_rest_day"] = True
        window["workouts"].append(entry)
    out["get_garmin_coach_workouts.json"] = ("get_garmin_coach_workouts", {"calendar_date": "2026-10-05"}, window)
    out["get_activities_by_date.running.json"] = ("get_activities_by_date", {"start_date": "2026-09-21", "end_date": "2026-10-05", "activity_type": "running"},
                                                  {"count": len(RUNS), "activities": RUNS})
    out["get_activities_by_date.fitness_equipment.json"] = ("get_activities_by_date", {"start_date": "2026-09-21", "end_date": "2026-10-05", "activity_type": "fitness_equipment"},
                                                            {"count": len(STRENGTH), "activities": STRENGTH})
    out[f"get_activity_fit_messages.{ACTIVITY}.json"] = ("get_activity_fit_messages", {"activity_id": ACTIVITY, "message_types": ["workout", "workout_step", "lap"]}, fit_messages())
    out[f"get_activity.{ACTIVITY}.json"] = ("get_activity", {"activity_id": ACTIVITY}, {
        "id": ACTIVITY, "name": "示範 · Base", "start_time_gmt": "2026-10-04T10:30:00.0", "training_effect": 2.6,
        "anaerobic_training_effect": 0.0, "training_effect_label": "AEROBIC_BASE", "training_load": 60.0, "workout_rpe": 20, "workout_feel": 75})
    out[f"get_activity_weather.{ACTIVITY}.json"] = ("get_activity_weather", {"activity_id": ACTIVITY}, {
        "activity_id": ACTIVITY, "temperature": 27.0, "apparent_temperature": 30.0, "dew_point": 23.0, "humidity_percent": 80})
    out["get_calendar_events.json"] = ("get_calendar_events", {"start_date": "2026-10-05", "end_date": "2026-12-31"}, {"events": [
        {"title": "示範城市半程馬拉松", "date": "2026-12-20", "is_race": True, "primary_event": True, "subscribed": True,
         "distance_meters": 21097.5, "goal_time_seconds": 5700.0, "start_time_local": "07:00"}]})
    scans = []
    for date, wt, pbf, smm in [("2026-09-24", 70.1, 16.4, 32.6), ("2026-09-24", 70.0, 16.8, 32.4), ("2026-09-10", 70.4, 16.6, 32.5),
                               ("2026-08-27", 70.8, 17.0, 32.4), ("2026-08-13", 71.0, 17.2, 32.3), ("2026-07-30", 71.3, 17.5, 32.2)]:
        scans.append({"datetime": f"{date}T07:30:00", "weight_kg": str(wt), "bmi": str(round(wt / 1.72 ** 2, 1)), "percent_body_fat": str(pbf),
                      "skeletal_muscle_mass_kg": str(smm), "body_fat_mass_kg": str(round(wt * pbf / 100, 1)),
                      "total_body_water_kg": str(round(wt * 0.6, 1)), "equipment": "H20N"})
    out["inbody.list_scans.json"] = ("list_scans", {"limit": len(scans)}, {"status": "success", "count": len(scans), "scans": scans})
    out["inbody.get_scan_count.json"] = ("get_scan_count", {}, {"status": "success", "scan_count": len(scans)})
    return out


def insight(analysis) -> dict:
    step = analysis["steps"][0]
    ev = [
        {"id": "act_id", "kind": "garmin", "label": "活動 ID", "snapshot": f"{CAPTURE}/get_activity.{ACTIVITY}.json", "path": "id", "value": ACTIVITY},
        {"id": "wkt_name", "kind": "garmin", "label": "FIT 課表名稱", "snapshot": f"{CAPTURE}/get_activity_fit_messages.{ACTIVITY}.json",
         "path": "messages[type=workout].fields[name=wkt_name].value", "value": "Base"},
        {"id": "plan_time", "kind": "computed", "label": "計畫時長（秒）", "activity_id": ACTIVITY, "path": "steps[0].planned.duration_s", "value": step["planned"]["duration_s"]},
        {"id": "hr_low", "kind": "computed", "label": "目標心率下限", "activity_id": ACTIVITY, "path": "steps[0].planned.target.low", "value": 122},
        {"id": "hr_high", "kind": "computed", "label": "目標心率上限", "activity_id": ACTIVITY, "path": "steps[0].planned.target.high", "value": 147},
        {"id": "act_time", "kind": "computed", "label": "課表段實際時間（秒）", "activity_id": ACTIVITY, "path": "steps[0].actual.time_s", "value": step["actual"]["time_s"]},
        {"id": "act_hr", "kind": "computed", "label": "課表段平均心率（時間加權）", "activity_id": ACTIVITY, "path": "steps[0].actual.avg_hr", "value": step["actual"]["avg_hr"]},
        {"id": "laps_in", "kind": "computed", "label": "平均心率落在目標內的圈數", "activity_id": ACTIVITY, "path": "steps[0].check.in_range", "value": step["check"]["in_range"]},
        {"id": "first_hr", "kind": "computed", "label": "第 1 圈平均心率", "activity_id": ACTIVITY, "path": "laps[0].avg_hr", "value": analysis["laps"][0]["avg_hr"]},
        {"id": "last_hr", "kind": "computed", "label": "第 7 圈平均心率", "activity_id": ACTIVITY, "path": "laps[6].avg_hr", "value": analysis["laps"][6]["avg_hr"]},
        {"id": "drift", "kind": "derived", "label": "心率上升（bpm）", "from": ["first_hr", "last_hr"], "calc": "last_hr - first_hr", "value": analysis["laps"][6]["avg_hr"] - analysis["laps"][0]["avg_hr"]},
        {"id": "ctx_rule", "kind": "context", "label": "示範用的個人規則", "value": 140, "display": "輕鬆跑心率上限 140", "source": "示範設定（合成資料）"},
    ]
    return {
        "id": "demo-2026-10-04-base",
        "language": "zh-TW",
        "generated": {"by": "示範資料（由 scripts/make_demo.py 產生）", "at": FETCHED, "method": "合成資料；數字取自 build.py 對示範 FIT 檔的計算。",
                      "note": "這是示範資料，不是真實訓練紀錄。"},
        "activity": {"garmin_activity_id": ACTIVITY, "date": "2026-10-04", "bind": {"garmin_activity_id": "act_id"}, "evidence": ["act_id"]},
        "workout": {"source": "fit_embedded", "source_label": "示範 FIT 檔內嵌的課表", "name": "Base", "plan": "示範計畫（Half Marathon）",
                    "description": "135bpm", "duration_s": 2400, "bind": {"name": "wkt_name", "duration_s": "plan_time"},
                    "steps": [{"label": "跑 40:00 · 心率 122–147 bpm", "duration_s": 2400, "bind": {"duration_s": "plan_time"},
                               "target": {"type": "heart_rate", "low": 122, "high": 147, "unit": "bpm", "bind": {"low": "hr_low", "high": "hr_high"}},
                               "evidence": ["plan_time", "hr_low", "hr_high"]}],
                    "evidence": ["wkt_name", "plan_time"]},
        "summary": {"text": "照表完成 40 分鐘 Base，課表段平均心率落在目標內；心率逐圈小幅上升。", "evidence": ["plan_time", "act_time", "act_hr", "laps_in", "drift"]},
        "briefing": {"points": [
            {"text": "Base 是低強度有氧跑：只看心率，維持在 122–147 bpm。", "evidence": ["hr_low", "hr_high"]},
            {"text": "示範規則：輕鬆跑心率上限 140，比 Coach 上限低，要自己看錶。", "evidence": ["ctx_rule", "hr_high"]},
        ]},
        "review": {
            "metrics": [
                {"label": "時長", "planned": "40:00", "actual": "40:00", "verdict": "ok", "evidence": ["plan_time", "act_time"]},
                {"label": "心率 vs Coach 目標", "planned": "122–147 bpm", "actual": f"平均 {step['actual']['avg_hr']}，{step['check']['in_range']} 圈都在範圍內",
                 "verdict": "ok", "evidence": ["act_hr", "laps_in"]},
            ],
            "points": [{"text": f"心率從第 1 圈的 {analysis['laps'][0]['avg_hr']} 上升到第 7 圈的 {analysis['laps'][6]['avg_hr']}。", "evidence": ["first_hr", "last_hr", "drift"]}],
            "next": [{"text": "下次維持同樣配速，觀察心率上升是否變小。", "evidence": ["drift"]}],
        },
        "chart": {"reference_lines": [{"label": "示範上限", "value": 140, "bind": {"value": "ctx_rule"}, "evidence": ["ctx_rule"]}]},
        "field_check": [{"field": "課表內容", "status": "ok", "note": "示範 FIT 檔內嵌 1 個步驟與心率目標。", "evidence": ["wkt_name", "plan_time"]}],
        "evidence": ev,
    }


def main():
    if DEMO.exists():
        shutil.rmtree(DEMO)
    RAW.mkdir(parents=True)
    manifest = {"mcp_server": SERVER, "captured_by": "scripts/make_demo.py", "files": []}
    for name, (tool, args, body) in files().items():
        path = RAW / name
        path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n")
        manifest["files"].append({"file": name, "tool": tool, "args": args, "fetched_at": FETCHED, "capture": "synthetic",
                                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                  **({"mcp_server": "inbody（示範）"} if name.startswith("inbody.") else {})})
    (RAW / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    analysis = build.analyze_fit(json.loads((RAW / f"get_activity_fit_messages.{ACTIVITY}.json").read_text()))
    (DEMO / "insights").mkdir()
    (DEMO / "insights" / "demo-2026-10-04-base.json").write_text(json.dumps(insight(analysis), ensure_ascii=False, indent=2) + "\n")
    print(f"→ {DEMO.relative_to(ROOT)}: {len(manifest['files'])} synthetic snapshots, 1 insight")


if __name__ == "__main__":
    main()
