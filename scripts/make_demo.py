"""Generate the synthetic, de-identified demo dataset in data/demo/.

    python3 scripts/make_demo.py && python3 build.py --dataset demo

Nothing here comes from a real account: names, IDs, dates and every number are
made up, but each file has the same shape as the real MCP response, so the demo
exercises the same build.py code path (and the tests use it as a fixture).
The demo insight's numbers are taken from build.py's own analysis of the demo
FIT file, so the verification gate passes for the same reason it does on real data.

Scenario (reproducible: data/demo/dataset.json fixes as_of = 2026-10-07 07:40):
  - three Coach captures: 10/4 07:30 (before the run), 10/4 21:00 (after — Coach swapped the
    10/4 UUID), 10/7 07:30 (today; 10/7 Tempo got a new UUID again)
  - 10/4: the Base run started from the workout (FIT embeds it → confirmed) plus a second,
    separate jog the same evening (no FIT workout → candidate)
  - 10/6: a Base workout and no run (unmatched); 9/30: a treadmill run with no distance;
    10/2: an activity of an unknown type
  - a pre-run briefing for 10/7 Tempo, written before any run exists
Stale scenario: python3 build.py --dataset demo --as-of 2026-10-09T08:00+08:00
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402

DEMO = ROOT / "data" / "demo"
CAPTURE = "demo-2026-10"
RAW = DEMO / "raw" / CAPTURE
SERVER = "demo（合成資料）"
AS_OF = "2026-10-07T07:40+08:00"
W1, W2, W3 = "2026-10-04T07:30+08:00", "2026-10-04T21:00+08:00", "2026-10-07T07:30+08:00"
FETCHED = "2026-10-04T21:00+08:00"  # activity snapshots: fetched after the 10/4 run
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
    run(8, "2026-10-04", "19:40:00", "示範 · 晚間慢跑", "running", 2.0, 14.0, 128),  # second run that day, no FIT
    {**run(9, "2026-09-30", "20:00:00", "示範 · 跑步機（無距離）", "treadmill_running", 0, 30.0, 140), "distance_meters": None},
]
OTHER = [run(30, "2026-10-02", "07:00:00", "示範 · 類型未知的活動", "unknown_sport_x", 0, 25.0, 110)]
OTHER[0]["distance_meters"] = None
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


# (date, uuid, name, kind, seconds, steps, te label, te); name None = rest day
BASE_40 = ("Base", "BASE", 2400, [hr_step(1, 2400)], "AEROBIC_BASE", 2.5)
TEMPO = ("Tempo", "TEMPO", 3000, [
    pace_step(1, "warmup", 600, 3.2, 2.9),
    {"order": 4, "type": "repeat", "end_condition": "iterations", "end_condition_value": 2.0, "repeat_count": 2,
     "steps": [pace_step(2, "interval", 600, 3.8, 3.55), pace_step(3, "recovery", 180, 2.9, 2.3)]},
    pace_step(5, "cooldown", 600, 3.2, 2.9)], "TEMPO", 3.3)
BASE_30 = ("Base", "BASE", 1800, [hr_step(1, 1800)], "AEROBIC_BASE", 2.3)
LONG = ("Long Run", "LONG_RUN", 4800, [hr_step(1, 4800)], "AEROBIC_BASE", 3.0)
REST = (None, "FORCED_REST", None, None, None, None)
WINDOWS = {  # capture time → [(date, uuid, workout)]
    W1: [("2026-10-04", "demo-wk-1", BASE_40), ("2026-10-05", "demo-rest-1", REST), ("2026-10-06", "demo-wk-2", BASE_30),
         ("2026-10-07", "demo-wk-3", TEMPO), ("2026-10-08", "demo-rest-2", REST), ("2026-10-09", "demo-wk-5", BASE_30),
         ("2026-10-10", "demo-rest-3", REST)],
    W2: [("2026-10-04", "demo-wk-1b", BASE_40), ("2026-10-05", "demo-rest-1", REST), ("2026-10-06", "demo-wk-2", BASE_30),
         ("2026-10-07", "demo-wk-3", TEMPO), ("2026-10-08", "demo-rest-2", REST), ("2026-10-09", "demo-wk-5", BASE_30),
         ("2026-10-10", "demo-rest-3", REST)],
    W3: [("2026-10-07", "demo-wk-3b", TEMPO), ("2026-10-08", "demo-rest-2", REST), ("2026-10-09", "demo-wk-5b", BASE_30),
         ("2026-10-10", "demo-rest-3", REST), ("2026-10-11", "demo-wk-7", LONG), ("2026-10-12", "demo-rest-4", REST),
         ("2026-10-13", "demo-rest-5", REST)],
}


def files():
    """name → (tool, args, fetched_at, body)"""
    out = {}
    for n, (fetched, days) in enumerate(WINDOWS.items(), 1):
        window = {"date": days[0][0], "plans": [{"name": "示範計畫（Half Marathon）", "training_plan_id": 1, "classification": "FBT_ADAPTIVE"}],
                  "workouts": []}
        for date, uuid, (name, kind, seconds, steps, te_label, te) in days:
            entry = {"date": date, "workout_uuid": uuid, "completed": False, "workout_type": kind}
            if name:
                entry.update(name=name, sport="running", estimated_duration_seconds=seconds)
                desc = "135bpm" if steps[0].get("target_type") == "heart.rate.zone" else "2x10:00@4:30/km"
                if f"get_workout_by_id.{uuid}.json" not in out:
                    out[f"get_workout_by_id.{uuid}.json"] = ("get_workout_by_id", {"workout_id": uuid}, fetched,
                                                             workout(uuid, name, desc, seconds, kind, steps, te_label, te))
            else:
                entry["is_rest_day"] = True
            window["workouts"].append(entry)
        out[f"get_garmin_coach_workouts.w{n}.json"] = ("get_garmin_coach_workouts", {"calendar_date": days[0][0]}, fetched, window)
    out["get_activities_by_date.running.json"] = ("get_activities_by_date", {"start_date": "2026-09-21", "end_date": "2026-10-07", "activity_type": "running"},
                                                  W3, {"count": len(RUNS), "activities": RUNS})
    out["get_activities_by_date.fitness_equipment.json"] = ("get_activities_by_date", {"start_date": "2026-09-21", "end_date": "2026-10-07", "activity_type": "fitness_equipment"},
                                                            W3, {"count": len(STRENGTH), "activities": STRENGTH})
    out["get_activities_by_date.other.json"] = ("get_activities_by_date", {"start_date": "2026-09-21", "end_date": "2026-10-07", "activity_type": "unknown_sport_x"},
                                                W3, {"count": len(OTHER), "activities": OTHER})
    out[f"get_activity_fit_messages.{ACTIVITY}.json"] = ("get_activity_fit_messages", {"activity_id": ACTIVITY, "message_types": ["workout", "workout_step", "lap"]},
                                                         FETCHED, fit_messages())
    out[f"get_activity.{ACTIVITY}.json"] = ("get_activity", {"activity_id": ACTIVITY}, FETCHED, {
        "id": ACTIVITY, "name": "示範 · Base", "start_time_gmt": "2026-10-04T10:30:00.0", "training_effect": 2.6,
        "anaerobic_training_effect": 0.0, "training_effect_label": "AEROBIC_BASE", "training_load": 60.0, "workout_rpe": 20, "workout_feel": 75})
    out[f"get_activity_weather.{ACTIVITY}.json"] = ("get_activity_weather", {"activity_id": ACTIVITY}, FETCHED, {
        "activity_id": ACTIVITY, "temperature": 27.0, "apparent_temperature": 30.0, "dew_point": 23.0, "humidity_percent": 80})
    out["get_calendar_events.json"] = ("get_calendar_events", {"start_date": "2026-10-05", "end_date": "2026-12-31"}, W1, {"events": [
        {"title": "示範城市半程馬拉松", "date": "2026-12-20", "is_race": True, "primary_event": True, "subscribed": True,
         "distance_meters": 21097.5, "goal_time_seconds": 5700.0, "start_time_local": "07:00"}]})
    scans = []
    for date, wt, pbf, smm in [("2026-09-24", 70.1, 16.4, 32.6), ("2026-09-24", 70.0, 16.8, 32.4), ("2026-09-10", 70.4, 16.6, 32.5),
                               ("2026-08-27", 70.8, 17.0, 32.4), ("2026-08-13", 71.0, 17.2, 32.3), ("2026-07-30", 71.3, 17.5, 32.2)]:
        scans.append({"datetime": f"{date}T07:30:00", "weight_kg": str(wt), "bmi": str(round(wt / 1.72 ** 2, 1)), "percent_body_fat": str(pbf),
                      "skeletal_muscle_mass_kg": str(smm), "body_fat_mass_kg": str(round(wt * pbf / 100, 1)),
                      "total_body_water_kg": str(round(wt * 0.6, 1)), "equipment": "H20N"})
    hrv = []
    for i in range(30):  # synthetic nightly HRV, 9/8–10/7
        day = (build.dt.date(2026, 9, 8) + build.dt.timedelta(days=i)).isoformat()
        avg = 60 + (i * 7) % 11 - (6 if i % 9 == 4 else 0)
        hrv.append({"date": day, "last_night_avg_hrv_ms": avg, "weekly_avg_hrv_ms": 62, "last_night_5min_high_hrv_ms": avg + 20,
                    "status": "UNBALANCED" if i % 9 == 4 else "BALANCED", "feedback": "DEMO"})
    out["get_hrv_trend.json"] = ("get_hrv_trend", {"start_date": "2026-09-08", "end_date": "2026-10-07"}, W3,
                                 {"start_date": "2026-09-08", "end_date": "2026-10-07", "days_with_data": 30,
                                  "period_avg_hrv_ms": round(sum(r["last_night_avg_hrv_ms"] for r in hrv) / 30, 1), "trend": hrv})
    out["inbody.list_scans.json"] = ("list_scans", {"limit": len(scans)}, W1, {"status": "success", "count": len(scans), "scans": scans})
    latest = scans[0]
    out["inbody.get_scan.latest.json"] = ("get_scan", {"datetime": "latest"}, W1, {"status": "success", "scan": {
        "datetime": latest["datetime"], "summary": {**latest},
        "BCA": {"WT": latest["weight_kg"], "BFM": latest["body_fat_mass_kg"], "FFM": str(round(70.1 - 11.5, 1)), "TBW": latest["total_body_water_kg"],
                "ICW": "0", "ECW": "0", "PROTEIN": "0", "MINERAL": "0", "SLM": "0"},
        "MFA": {"WT_MIN": "55", "WT_MAX": "74", "SMM": latest["skeletal_muscle_mass_kg"], "SMM_MIN": "28", "SMM_MAX": "34",
                "PBFM_MIN": "7.5", "PBFM_MAX": "15", "PBF": latest["percent_body_fat"], "PBF_MIN": "10", "PBF_MAX": "20",
                "BMI": latest["bmi"], "BMI_MIN": "18.5", "BMI_MAX": "23", "WHR_MIN": "0", "WHR_MAX": "0"}}})
    out["inbody.get_scan_count.json"] = ("get_scan_count", {}, W1, {"status": "success", "scan_count": len(scans)})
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
        "generated": {"by": "示範資料（由 scripts/make_demo.py 產生）", "at": "2026-10-04T21:30+08:00", "method": "合成資料；數字取自 build.py 對示範 FIT 檔的計算。",
                      "note": "這是示範資料，不是真實訓練紀錄；跑完後才寫，所以課表解說屬於回溯解說。"},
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


def pre_run_insight() -> dict:
    """Synthetic pre-run briefing for the 10/7 Tempo in the 10/7 07:30 capture (no run exists)."""
    window, detail = f"{CAPTURE}/get_garmin_coach_workouts.w3.json", f"{CAPTURE}/get_workout_by_id.demo-wk-3b.json"
    steps = "segments[0].steps"
    ev = [
        {"id": "ws_name", "kind": "garmin", "label": "課表名稱", "snapshot": window, "path": "workouts[date=2026-10-07].name", "value": "Tempo"},
        {"id": "ws_uuid", "kind": "garmin", "label": "課表 UUID", "snapshot": window, "path": "workouts[date=2026-10-07].workout_uuid", "value": "demo-wk-3b"},
        {"id": "ws_est", "kind": "garmin", "label": "預估時間（秒）", "snapshot": window, "path": "workouts[date=2026-10-07].estimated_duration_seconds", "value": 3000},
        {"id": "reps", "kind": "garmin", "label": "重複次數", "snapshot": detail, "path": f"{steps}[order=4].repeat_count", "value": 2},
        {"id": "int_time", "kind": "garmin", "label": "每趟時間（秒）", "snapshot": detail, "path": f"{steps}[order=4].steps[order=2].end_condition_value", "value": 600.0},
        {"id": "int_low", "kind": "garmin", "label": "主課快端（m/s）", "snapshot": detail, "path": f"{steps}[order=4].steps[order=2].target_value_low", "value": 3.8},
        {"id": "int_high", "kind": "garmin", "label": "主課慢端（m/s）", "snapshot": detail, "path": f"{steps}[order=4].steps[order=2].target_value_high", "value": 3.55},
        {"id": "rec_time", "kind": "garmin", "label": "恢復時間（秒）", "snapshot": detail, "path": f"{steps}[order=4].steps[order=3].end_condition_value", "value": 180.0},
        {"id": "int_fast", "kind": "derived", "label": "主課快端配速（秒/km）", "from": ["int_low"], "calc": "1000 / int_low", "value": 263.16, "display": "4:23/km"},
        {"id": "int_slow", "kind": "derived", "label": "主課慢端配速（秒/km）", "from": ["int_high"], "calc": "1000 / int_high", "value": 281.69, "display": "4:42/km"},
        {"id": "ctx_demo", "kind": "context", "label": "資料性質", "value": "合成", "source": "scripts/make_demo.py（示範資料，不是真實跑前預測）"},
    ]
    return {
        "id": "demo-2026-10-07-tempo-pre", "language": "zh-TW", "schema": 3,
        "subject": {"type": "workout_snapshot", "snapshot_id": build.snapshot_id("2026-10-07", W3, "demo-wk-3b")},
        "kind": "pre_run",
        "generated": {"by": "示範資料（由 scripts/make_demo.py 產生）", "at": "2026-10-07T07:35+08:00",
                      "method": "合成資料；格式與真實的課前解說相同。", "note": "示範用的課前解說，不是真實的跑前預測。"},
        "data_as_of": W3,
        "workout": {"source": "coach_snapshot", "source_label": "示範：10/7 07:30 擷取的課表", "name": "Tempo", "duration_s": 3000,
                    "bind": {"name": "ws_name", "duration_s": "ws_est"}, "evidence": ["ws_name", "ws_uuid", "ws_est"]},
        "summary": {"text": "示範 Tempo：2 趟 10 分鐘、4:23–4:42/km，中間慢跑 3 分鐘。", "evidence": ["reps", "int_time", "int_fast", "int_slow", "rec_time"]},
        "briefing": {"points": [
            {"text": "可能的目的（AI 推論）：在接近閾值的強度維持一段時間；分成 2 段比一次跑完容易完成。", "evidence": ["reps", "int_time", "ctx_demo"]}]},
        "segments": [{"label": "主課 ×2", "text": "每趟 10 分鐘、4:23–4:42/km；落在範圍內比追快端重要。", "evidence": ["reps", "int_time", "int_fast", "int_slow"]}],
        "limits": [{"text": "這是合成的示範資料：沒有人真的要跑這堂課，也沒有天氣預報。", "evidence": ["ctx_demo"]}],
        "evidence": ev,
    }


def main():
    # Update in place rather than deleting the folder: the project may live in a synced folder
    # (iCloud Drive), where delete-and-recreate leaves "raw 2"-style conflict copies.
    RAW.mkdir(parents=True, exist_ok=True)
    (DEMO / "insights").mkdir(exist_ok=True)
    wanted = set(files()) | {"manifest.json"}
    for stale in RAW.glob("*.json"):  # only files this script generated earlier
        if stale.name not in wanted:
            stale.unlink()
    manifest = {"mcp_server": SERVER, "captured_by": "scripts/make_demo.py", "files": []}
    for name, (tool, args, fetched, body) in files().items():
        path = RAW / name
        path.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n")
        manifest["files"].append({"file": name, "tool": tool, "args": args, "fetched_at": fetched, "capture": "synthetic",
                                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                  **({"mcp_server": "inbody（示範）"} if name.startswith("inbody.") else {})})
    (RAW / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    analysis = build.analyze_fit(json.loads((RAW / f"get_activity_fit_messages.{ACTIVITY}.json").read_text()))
    (DEMO / "insights" / "demo-2026-10-04-base.json").write_text(json.dumps(insight(analysis), ensure_ascii=False, indent=2) + "\n")
    (DEMO / "insights" / "demo-2026-10-07-tempo-pre.json").write_text(json.dumps(pre_run_insight(), ensure_ascii=False, indent=2) + "\n")
    (DEMO / "dataset.json").write_text(json.dumps({"as_of": AS_OF, "scenario": "示範情境：10/7 早上，Tempo 還沒跑；10/4 有兩筆跑步且 Coach 換過 UUID"},
                                                  ensure_ascii=False, indent=2) + "\n")
    print(f"→ {DEMO.relative_to(ROOT)}: {len(manifest['files'])} synthetic snapshots, 2 insights")


if __name__ == "__main__":
    main()
