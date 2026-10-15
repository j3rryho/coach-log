"""Acceptance tests for the 10/8 integration (schema 3): workout snapshots, pairing,
pre-run insights, context report and the restricted calc. Standard library only; uses
the synthetic demo dataset, so it runs offline and without any model API.
"""

import copy
import datetime as dt
import os
import hashlib
import base64
import json
import threading
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402
import envfile  # noqa: E402
import context_report  # noqa: E402
import safecalc  # noqa: E402
import ai  # noqa: E402
import sync  # noqa: E402
import notify_line  # noqa: E402

DEMO = ROOT / "data" / "demo"
QUIET = lambda *_: None  # noqa: E731


def setUpModule():
    if not DEMO.exists():  # regenerate only when missing; data/demo is committed
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_demo.py")], check=True, capture_output=True)


def rule(site, rule_id):
    return next(r for r in site["context"]["rules"] if r["id"] == rule_id)


def source(site, source_id):
    return next(s for s in site["context"]["sources"] if s["id"] == source_id)


class TempDemo:
    """A throwaway copy of data/demo that a test may edit."""

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "demo"
        shutil.copytree(DEMO, self.dir)
        return self

    def __exit__(self, *exc):
        self.tmp.cleanup()

    def drop_snapshot(self, name):
        manifest_file = next((self.dir / "raw").glob("*/manifest.json"))
        manifest = json.loads(manifest_file.read_text())
        manifest["files"] = [f for f in manifest["files"] if f["file"] != name]
        manifest_file.write_text(json.dumps(manifest))
        (manifest_file.parent / name).unlink()

    def rewrite_snapshot(self, name, edit):
        """Edit a raw file and re-register its sha256, as add_snapshot.py would for a new capture."""
        manifest_file = next((self.dir / "raw").glob("*/manifest.json"))
        path = manifest_file.parent / name
        doc = json.loads(path.read_text())
        edit(doc)
        path.write_text(json.dumps(doc, ensure_ascii=False))
        manifest = json.loads(manifest_file.read_text())
        for f in manifest["files"]:
            if f["file"] == name:
                f["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest_file.write_text(json.dumps(manifest))

    def write_insight(self, name, item):
        (self.dir / "insights" / name).write_text(json.dumps(item, ensure_ascii=False))

    def insight(self, name):
        return json.loads((self.dir / "insights" / name).read_text())

    def build(self, **kw):
        return build.build(self.dir, "demo", log=QUIET, **kw)


class Pairing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = build.build(DEMO, "demo", log=QUIET)
        cls.pairs = cls.site["pairings"]
        cls.snaps = {s["id"]: s for s in cls.site["workout_snapshots"]}

    def on(self, date):
        return [p for p in self.pairs if p["date"] == date]

    def test_schema_version_and_timezone(self):
        self.assertEqual(self.site["schema_version"], 3)
        self.assertEqual(self.site["timezone"], "Asia/Taipei")
        self.assertTrue(self.site["as_of"].endswith("+08:00"))

    def test_same_day_two_runs_only_one_confirmed(self):
        day = self.on("2026-10-04")
        self.assertEqual(len(day), 2)
        self.assertEqual(sorted(p["status"] for p in day), ["candidate", "confirmed"])
        confirmed = next(p for p in day if p["status"] == "confirmed")
        self.assertIn("fit_step_structure", confirmed["basis"])
        self.assertTrue(all(p["multiple_runs_that_day"] for p in day))

    def test_same_date_alone_is_only_a_candidate(self):
        jog = next(p for p in self.on("2026-10-04") if p["status"] == "candidate")
        self.assertEqual(jog["basis"], ["same_date", "snapshot_before_start"])
        self.assertIn("no_fit_workout", jog["issues"])

    def test_uuid_change_pairs_with_pre_run_snapshot_and_keeps_both(self):
        confirmed = next(p for p in self.on("2026-10-04") if p["status"] == "confirmed")
        chosen = self.snaps[confirmed["snapshot_id"]]
        self.assertEqual(chosen["garmin_uuid"], "demo-wk-1")
        self.assertTrue(confirmed["uuid_changed"])
        versions = [s for s in self.site["workout_snapshots"] if s["date"] == "2026-10-04"]
        self.assertEqual({s["garmin_uuid"] for s in versions}, {"demo-wk-1", "demo-wk-1b"})

    def test_past_workout_without_run_is_unmatched(self):
        (p,) = self.on("2026-10-06")
        self.assertEqual(p["status"], "unmatched")
        self.assertIsNone(p["activity_id"])
        self.assertIn("no_activity_found", p["issues"])

    def test_future_workout_is_upcoming_not_unmatched(self):
        (p,) = self.on("2026-10-07")
        self.assertEqual(p["status"], "upcoming")

    def test_no_snapshot_is_unknown_not_rest_or_easy(self):
        (p,) = self.on("2026-09-30")
        self.assertEqual(p["status"], "unmatched")
        self.assertIn("no_snapshot_for_date", p["issues"])
        self.assertFalse([s for s in self.site["workout_snapshots"] if s["date"] == "2026-09-30"])
        activity = next(a for a in self.site["activities"] if a["date"] == "2026-09-30")
        self.assertNotIn("rest", json.dumps(activity["pairing"]))
        self.assertNotIn("easy", json.dumps(activity["pairing"]))

    def test_missing_distance_stays_null(self):
        treadmill = next(a for a in self.site["activities"] if a["date"] == "2026-09-30")
        self.assertIsNone(treadmill["distance_m"])
        self.assertIsNone(treadmill["pace_s_per_km"])
        week = next(w for w in self.site["weeks"] if w["week_start"] == "2026-09-28")
        self.assertEqual(week["missing_values"], 1)

    def test_unknown_type_is_other_not_run(self):
        other = next(a for a in self.site["activities"] if a["type"] == "unknown_sport_x")
        self.assertEqual(other["kind"], "other")
        self.assertFalse(other["type_known"])
        self.assertIsNone(other["pairing"])

    def test_repeats_stay_nested(self):
        tempo = next(s for s in self.site["workout_snapshots"] if s["name"] == "Tempo")
        repeat = next(s for s in tempo["detail"]["steps"] if s["kind"] == "repeat")
        self.assertEqual(repeat["repeat"], 2)
        self.assertEqual([s["kind"] for s in repeat["steps"]], ["interval", "recovery"])
        self.assertEqual(tempo["detail"]["planned_total_s"], 600 + 2 * (600 + 180) + 600)

    def test_nested_repeat_signature_and_total(self):
        def step(order, kind, sec):
            return {"order": order, "type": kind, "end_condition": "time", "end_condition_value": float(sec)}
        # the shape of the real 10/12 Sprint (3 × [3 × (15 s + 180 s rest) + 300 s recovery]); Coach `order` numbers
        raw = [step(1, "warmup", 900),
               {"order": 6, "type": "repeat", "repeat_count": 3, "steps": [
                   {"order": 4, "type": "repeat", "repeat_count": 3, "steps": [step(2, "interval", 15), step(3, "rest", 180)]},
                   step(5, "recovery", 300)]},
               step(7, "cooldown", 600)]
        steps = build.normalize_steps(raw)
        self.assertEqual(build.planned_seconds(steps), 900 + 3 * (3 * (15 + 180) + 300) + 600)
        self.assertEqual(build.step_signature(steps), [
            ("step", "time", 900.0), ("step", "time", 15.0), ("step", "time", 180.0), ("repeat", 3),
            ("step", "time", 300.0), ("repeat", 3), ("step", "time", 600.0)])

    def test_coach_and_fit_workouts_are_kept_apart(self):
        detail = self.site["details"]["900000101"]["analysis"]["workout"]
        self.assertEqual(detail["name"], "Base")  # FIT-embedded, in details
        self.assertTrue(all("analysis" not in s for s in self.site["workout_snapshots"]))  # Coach, in snapshots


class PreRunInsight(unittest.TestCase):
    def test_pre_run_insight_without_any_activity(self):
        site = build.build(DEMO, "demo", log=QUIET)
        pre = next(i for i in site["insights"] if i["meta"]["kind"] == "pre_run")
        self.assertEqual(pre["meta"]["subject"]["type"], "workout_snapshot")
        self.assertFalse([a for a in site["activities"] if a["date"] == pre["meta"]["date"]])

    def test_old_activity_insight_briefing_is_retrospective(self):
        site = build.build(DEMO, "demo", log=QUIET)
        post = next(i for i in site["insights"] if i["meta"]["subject"]["type"] == "activity")
        self.assertEqual(post["meta"]["kind"], "post_run")
        self.assertEqual(post["meta"]["briefing_kind"], "retrospective")

    def test_pre_run_written_after_the_run_is_rejected(self):
        with TempDemo() as demo:
            item = demo.insight("demo-2026-10-07-tempo-pre.json")
            item["id"] = "late"
            item["subject"]["snapshot_id"] = build.snapshot_id("2026-10-04", "2026-10-04T07:30+08:00", "demo-wk-1")
            window = next(e for e in item["evidence"] if e["id"] == "ws_name")
            for e in item["evidence"]:
                if e.get("snapshot"):
                    e["snapshot"] = e["snapshot"].replace("w3", "w1").replace("demo-wk-3b", "demo-wk-3")
            window.update(path="workouts[date=2026-10-04].name", value="Base")
            next(e for e in item["evidence"] if e["id"] == "ws_uuid").update(path="workouts[date=2026-10-04].workout_uuid", value="demo-wk-1")
            next(e for e in item["evidence"] if e["id"] == "ws_est").update(path="workouts[date=2026-10-04].estimated_duration_seconds", value=2400)
            item["workout"].update(name="Base", duration_s=2400)
            item["generated"]["at"] = "2026-10-04T20:00+08:00"  # the run started 18:30
            item["data_as_of"] = "2026-10-04T07:30+08:00"
            demo.write_insight("late.json", item)
            with self.assertRaisesRegex(build.BuildError, "written after the run started"):
                demo.build()

    def test_citing_a_later_capture_is_rejected(self):
        with TempDemo() as demo:
            item = demo.insight("demo-2026-10-07-tempo-pre.json")
            item["generated"]["at"] = "2026-10-07T07:00+08:00"  # before the 07:30 capture it cites
            demo.write_insight("demo-2026-10-07-tempo-pre.json", item)
            with self.assertRaisesRegex(build.BuildError, "after the insight was written"):
                demo.build()

    def test_unknown_subject_snapshot_is_rejected(self):
        with TempDemo() as demo:
            item = demo.insight("demo-2026-10-07-tempo-pre.json")
            item["subject"]["snapshot_id"] = "ws-2026-10-07-made-up"
            demo.write_insight("demo-2026-10-07-tempo-pre.json", item)
            with self.assertRaisesRegex(build.BuildError, "not a captured workout snapshot"):
                demo.build()

    def test_activity_insight_cannot_claim_pre_run(self):
        with TempDemo() as demo:
            item = demo.insight("demo-2026-10-04-base.json")
            item["kind"] = "pre_run"
            demo.write_insight("demo-2026-10-04-base.json", item)
            with self.assertRaisesRegex(build.BuildError, "cannot be pre_run"):
                demo.build()


class SafeCalc(unittest.TestCase):
    def test_allowed_expressions(self):
        scope = {"a": 3.0, "b": 4.0, "c": 2}
        self.assertEqual(safecalc.evaluate("a + b * c", scope), 11.0)
        self.assertEqual(safecalc.evaluate("round((a + b) / 3, 1)", scope), 2.3)
        self.assertEqual(safecalc.evaluate("max(a, b, c) - min(a, b)", scope), 1.0)
        self.assertIs(safecalc.evaluate("a > b", scope), False)
        self.assertEqual(safecalc.evaluate("-a + abs(-b)", scope), 1.0)

    def test_every_calc_in_the_datasets_still_parses(self):
        for file in (ROOT / "data").glob("*/insights/*.json"):
            for ev in json.loads(file.read_text())["evidence"]:
                if ev["kind"] == "derived":
                    safecalc.evaluate(ev["calc"], {i: 1.0 for i in ev["from"]})

    def test_rejects_code(self):
        for bad in ["__import__('os').system('true')", "a.real", "'x' * 3", "(lambda: 1)()", "[a for a in b]",
                    "round(a, ndigits=1)", "open('f')", "a if b else c", "a ** b", "a < b < c", "a[0]", "", "x"]:
            with self.subTest(bad=bad), self.assertRaises(safecalc.CalcError):
                safecalc.evaluate(bad, {"a": 1.0, "b": 2.0, "c": 3.0})

    def test_rejects_division_by_zero_and_non_numbers(self):
        with self.assertRaises(safecalc.CalcError):
            safecalc.evaluate("a / b", {"a": 1.0, "b": 0})
        with self.assertRaises(safecalc.CalcError):
            safecalc.evaluate("a + 1", {"a": "Tempo"})

    def test_build_rejects_disallowed_calc(self):
        with TempDemo() as demo:
            item = demo.insight("demo-2026-10-04-base.json")
            next(e for e in item["evidence"] if e["id"] == "drift")["calc"] = "__import__('os').getcwd()"
            demo.write_insight("demo-2026-10-04-base.json", item)
            with self.assertRaisesRegex(build.BuildError, "calc rejected"):
                demo.build()


class ContextReport(unittest.TestCase):
    def test_fresh_demo_scenario(self):
        site = build.build(DEMO, "demo", log=QUIET)
        self.assertEqual(source(site, "coach_plan")["status"], "ok")
        self.assertEqual(rule(site, "CL-DATA-01")["status"], "clear")
        self.assertEqual(rule(site, "CL-PLAN-01")["status"], "clear")  # 10/7 has a pre-run insight
        self.assertEqual(rule(site, "CL-DATA-02")["status"], "triggered")
        for r in site["context"]["rules"]:
            self.assertRegex(r["id"], r"^CL-[A-Z]+-\d\d$")
            self.assertIsInstance(r["version"], int)
            self.assertTrue(r["source"]["text"] and r["limits"])

    def test_system_rules_are_kept_off_the_home_page(self):
        site = build.build(DEMO, "demo", log=QUIET)
        audience = {r["id"]: r["audience"] for r in site["context"]["rules"]}
        self.assertTrue(set(audience.values()) <= context_report.AUDIENCES)
        self.assertEqual({k for k, v in audience.items() if v == "system"}, {"CL-DATA-02", "CL-DATA-04"})
        # moving a rule changes only where it is shown, not whether it runs
        self.assertEqual(rule(site, "CL-DATA-02")["status"], "triggered")

    def test_stale_plan_disables_dependent_rule_with_reason(self):
        site = build.build(DEMO, "demo", log=QUIET, as_of="2026-10-09T08:00+08:00")
        self.assertEqual(source(site, "coach_plan")["status"], "stale")
        self.assertEqual(rule(site, "CL-DATA-01")["status"], "triggered")
        plan_rule = rule(site, "CL-PLAN-01")
        self.assertEqual(plan_rule["status"], "disabled")
        self.assertIn("stale", plan_rule["reason"])

    def test_missing_required_field_disables_rules(self):
        with TempDemo() as demo:
            (demo.dir / "insights" / "demo-2026-10-07-tempo-pre.json").unlink()  # it cites the dropped file
            demo.drop_snapshot("get_workout_by_id.demo-wk-3b.json")
            site = demo.build()
            coach = source(site, "coach_plan")
            self.assertEqual(coach["status"], "partial")
            self.assertIn("2026-10-07", coach["reason"])
            self.assertEqual(rule(site, "CL-PLAN-01")["status"], "disabled")

    def test_heat_rule_is_removed_and_weather_is_raw(self):
        site = build.build(DEMO, "demo", log=QUIET)
        self.assertNotIn("CL-ENV-01", {r["id"] for r in site["context"]["rules"]})
        self.assertNotIn("weather_forecast", {s["id"] for s in site["context"]["sources"]})

    def test_inbody_rule_does_not_explain_performance(self):
        site = build.build(DEMO, "demo", log=QUIET)
        bio = rule(site, "CL-BIO-01")
        self.assertEqual(bio["status"], "triggered")
        self.assertIn("不用來解釋", bio["alerts"][0]["text"])
        self.assertIn("未知", source(site, "inbody")["reason"])

    def test_context_report_changes_nothing(self):
        site = build.build(DEMO, "demo", log=QUIET)
        before = copy.deepcopy({k: v for k, v in site.items() if k != "context"})
        hashes = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in DEMO.rglob("*.json")}
        context_report.report(site, build.parse_time(site["as_of"]), build.parse_time)
        context_report.report(site, build.parse_time("2026-10-20T08:00+08:00"), build.parse_time)
        self.assertEqual(before, {k: v for k, v in site.items() if k != "context"})
        self.assertEqual(hashes, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in DEMO.rglob("*.json")})

    def test_empty_dataset_reports_everything_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "raw").mkdir()
            (Path(tmp) / "insights").mkdir()
            site = build.build(Path(tmp), "demo", log=QUIET)
            self.assertTrue(all(s["status"] == "missing" for s in site["context"]["sources"]))
            self.assertTrue(all(r["status"] == "disabled" for r in site["context"]["rules"]))


class Trends(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = build.build(DEMO, "demo", log=QUIET)
        cls.t = cls.site["trends"]
        cls.days = {r["date"]: r for r in cls.t["calendar"]}

    def test_calendar_starts_at_the_first_activity(self):
        # the lists start 9/21 but the first activity is 9/22: earlier days are not shown
        self.assertEqual((self.t["first"], self.t["last"]), ("2026-09-22", "2026-10-07"))
        self.assertEqual(len(self.t["calendar"]), 16)

    def test_day_totals_add_up_and_missing_duration_is_counted(self):
        day = self.days["2026-10-04"]  # Base 42 min + evening jog 14 min
        self.assertEqual(day["count"], 2)
        self.assertEqual(day["run_s"], (42 + 14) * 60)
        week_runs = sum(r["run_s"] for r in self.t["calendar"])
        self.assertAlmostEqual(week_runs, sum(a["duration_s"] or 0 for a in self.site["activities"] if a["kind"] == "run"))

    def test_empty_covered_day_is_not_the_same_as_uncaptured(self):
        with TempDemo() as demo:
            manifest_file = next((demo.dir / "raw").glob("*/manifest.json"))
            manifest = json.loads(manifest_file.read_text())
            for f in manifest["files"]:
                if f["tool"] == "get_activities_by_date" and f["args"].get("activity_type") == "fitness_equipment":
                    f["args"]["start_date"] = "2026-10-01"  # strength list now misses 9/21–9/30
            manifest_file.write_text(json.dumps(manifest))
            t = demo.build()["trends"]
            days = {r["date"]: r for r in t["calendar"]}
            self.assertFalse(days["2026-09-23"]["main_covered"])  # only the run list covers it: unknown
            self.assertTrue(days["2026-10-05"]["main_covered"])
            self.assertEqual(days["2026-10-05"]["count"], 0)       # covered and empty: "no recorded activity"
            self.assertLess(t["covered_main_days"], len(t["calendar"]))

    def test_streak_and_months(self):
        self.assertEqual(self.t["longest_streak"]["days"], max(
            len(run) for run in "".join("x" if r["main_covered"] and r["training_count"] else " " for r in self.t["calendar"]).split()))
        sept = next(m for m in self.t["months"] if m["month"] == "2026-09")
        self.assertTrue(sept["partial"])
        self.assertEqual(sept["covered_days"], 9)
        self.assertAlmostEqual(sum(sept["by_type"].values()), sept["total_s"])

    def test_paginated_list_covers_only_its_own_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw" / "c"
            raw.mkdir(parents=True)
            (Path(tmp) / "insights").mkdir()
            act = lambda i, day: {"id": i, "name": "x", "type": "running", "start_time": f"{day} 07:00:00", "distance_meters": 5000.0, "duration_seconds": 1800.0}
            pages = {"p0.json": ({"page": 0, "page_size": 2}, {"has_more": True, "activities": [act(3, "2026-03-20"), act(2, "2026-03-10")]}),
                     "p1.json": ({"page": 1, "page_size": 2}, {"has_more": False, "activities": [act(1, "2026-02-01")]})}
            files = []
            for name, (extra, body) in pages.items():
                (raw / name).write_text(json.dumps(body))
                files.append({"file": name, "tool": "get_activities_by_date", "fetched_at": "2026-03-21T08:00+08:00", "capture": "synthetic",
                              "args": {"start_date": "2000-01-01", "end_date": "2026-03-21", "activity_type": "", **extra},
                              "sha256": hashlib.sha256((raw / name).read_bytes()).hexdigest()})
            (raw / "manifest.json").write_text(json.dumps({"files": files}))
            snaps = build.Snapshots(Path(tmp) / "raw")
            covered = build.activity_coverage(snaps)
            self.assertIn("2026-03-15", covered)          # between page 0's items
            self.assertIn("2026-02-20", covered)          # all pages present: the gap between pages is covered too
            self.assertIn("2000-01-01", covered)          # the final page (has_more=false) covers back to start_date
            files.pop()  # without page 1, nothing before 3/10 is known
            (raw / "p1.json").unlink()
            (raw / "manifest.json").write_text(json.dumps({"files": files}))
            covered = build.activity_coverage(build.Snapshots(Path(tmp) / "raw"))
            self.assertNotIn("2026-03-01", covered)
            self.assertIn("2026-03-10", covered)

    def test_hrv_is_read_from_snapshots_and_not_correlated(self):
        hrv = self.site["hrv"]
        self.assertEqual(len(hrv["days"]), 30)
        values = [d["avg_ms"] for d in hrv["days"]]
        self.assertAlmostEqual(hrv["mean_ms"], round(sum(values) / len(values), 1))
        self.assertEqual(sum(w["n"] for w in hrv["weekdays"]), 30)
        self.assertEqual(hrv["unbalanced_days"], sum(1 for d in hrv["days"] if d["status"] == "UNBALANCED"))
        self.assertFalse({"correlation", "r", "slope"} & set(hrv))
        day = next(d for d in hrv["days"] if d["date"] == "2026-10-04")
        self.assertEqual(day["training_s"], (42 + 14) * 60)


class BodyComposition(unittest.TestCase):
    def test_inbody_ranges_come_from_the_scan(self):
        body = build.build(DEMO, "demo", log=QUIET)["body"]
        self.assertTrue(body["detail_matches_latest"])
        pbf = body["detail"]["metrics"]["percent_body_fat"]
        self.assertEqual(pbf["range"], {"low": 10.0, "high": 20.0})
        self.assertEqual(pbf["verdict"], "within")

    def test_zero_ranges_are_dropped_and_verdicts_follow_the_value(self):
        scan = {"datetime": "2026-01-01T07:00:00", "BCA": {"WT": "70", "BFM": "12", "FFM": "58"},
                "MFA": {"WT_MIN": "0", "WT_MAX": "0", "BMI": "24", "BMI_MIN": "18.5", "BMI_MAX": "23", "PBF": "9", "PBF_MIN": "10", "PBF_MAX": "20"}}
        d = build.inbody_detail(scan, "x")
        self.assertIsNone(d["metrics"]["weight_kg"]["range"])       # 0–0 is "not provided", not a range
        self.assertIsNone(d["metrics"]["weight_kg"]["verdict"])
        self.assertEqual(d["metrics"]["bmi"]["verdict"], "above")
        self.assertEqual(d["metrics"]["percent_body_fat"]["verdict"], "below")
        self.assertEqual(d["composition"]["sum_check_kg"], 0.0)

    def test_daily_min_max_bracket_the_mean(self):
        body = build.build(DEMO, "demo", log=QUIET)["body"]
        for d in body["daily"]:
            self.assertLessEqual(d["percent_body_fat_min"], d["percent_body_fat"])
            self.assertGreaterEqual(d["percent_body_fat_max"], d["percent_body_fat"])
            self.assertEqual(len(d["times"]), d["scans"])


class EvenSplits(unittest.TestCase):
    """Synthetic distances and goals only; no real health data is needed."""

    def times(self, splits):
        return [p["elapsed_s"] for p in splits["points"]]

    def assert_well_formed(self, splits, goal):
        times = self.times(splits)
        self.assertTrue(all(b > a for a, b in zip(times, times[1:])), times)
        self.assertTrue(splits["points"][-1]["finish"])
        self.assertEqual(splits["points"][-1]["elapsed_s"], goal)
        self.assertFalse(any(p["finish"] for p in splits["points"][:-1]))

    def test_half_marathon_checkpoints_every_5_km(self):
        s = build.even_splits(21097.5, 5700.0)
        self.assertEqual([p["distance_m"] for p in s["points"]], [5000, 10000, 15000, 20000, 21097.5])
        self.assertEqual(self.times(s), [1351, 2702, 4053, 5403, 5700])  # 5700 * 5000 / 21097.5 = 1350.87 → 1351
        self.assertEqual(s["basis"], "goal_time_even_pace")
        self.assert_well_formed(s, 5700)

    def test_race_shorter_than_5_km_has_only_the_finish(self):
        s = build.even_splits(3000, 750)
        self.assertEqual(s["points"], [{"distance_m": 3000, "elapsed_s": 750, "finish": True}])

    def test_distance_not_a_multiple_of_5_km(self):
        s = build.even_splits(10080, 2580)
        self.assertEqual([p["distance_m"] for p in s["points"]], [5000, 10000, 10080])
        self.assertEqual(self.times(s), [1280, 2560, 2580])
        self.assert_well_formed(s, 2580)

    def test_exact_5_km_multiple_does_not_repeat_the_finish(self):
        s = build.even_splits(10000, 2700)
        self.assertEqual([p["distance_m"] for p in s["points"]], [5000, 10000])

    def test_rounds_half_up_and_keeps_a_fractional_goal(self):
        s = build.even_splits(10000, 3001)  # 5 km mark is exactly 1500.5 s
        self.assertEqual(self.times(s), [1501, 3001])
        s = build.even_splits(21098, 5550.4)
        self.assert_well_formed(s, 5550.4)

    def test_mark_next_to_the_line_is_dropped_not_duplicated(self):
        s = build.even_splits(20000.5, 6000)
        self.assertEqual([p["distance_m"] for p in s["points"]], [5000, 10000, 15000, 20000.5])

    def test_missing_or_invalid_goal_gives_no_table(self):
        for distance, goal in [(None, 5700), (21097, None), (21097, 0), (21097, -1), (0, 5700),
                               (21097, "1:35:00"), (21097, True), (21097, float("nan")), (float("inf"), 5700),
                               (21097, 3), (10 ** 9, 5700)]:
            self.assertIsNone(build.even_splits(distance, goal), (distance, goal))

    def test_every_race_in_the_build_carries_consistent_splits(self):
        site = build.build(DEMO, "demo", log=QUIET)
        self.assertTrue(site["races"])
        for race in site["races"]:
            self.assertIn("even_splits", race)
            if race["even_splits"]:
                self.assert_well_formed(race["even_splits"], race["goal_time_s"])
                self.assertEqual(race["even_splits"]["points"][-1]["distance_m"], race["distance_m"])

    def test_race_without_goal_keeps_its_card_data(self):
        def drop_goals(doc):
            for e in doc["events"]:
                e.pop("goal_time_seconds", None)

        with TempDemo() as d:
            d.rewrite_snapshot("get_calendar_events.json", drop_goals)
            races = d.build()["races"]
        self.assertTrue(races)
        self.assertTrue(all(r["even_splits"] is None and r["title"] for r in races))


_LAP_N = iter(range(1, 10_000))


def _lap(step, speed=None, hr=None, time_s=60, distance_m=None):
    return {"n": next(_LAP_N), "workout_step": step, "speed_mps": speed, "avg_hr": hr, "time_s": time_s, "distance_m": distance_m}


def _step(index, kind, target, duration_s=60, repeat=None, actual=None, distance_m=None):
    return {"index": index, "kind": kind, "planned": {"duration_s": duration_s, "distance_m": distance_m, "repeat": repeat, "target": target},
            "actual": actual or {"pace_s_per_km": 300, "avg_hr": 140}}


HR = {"type": "hr", "low": 118, "high": 141}


PACE = {"type": "pace", "low_mps": 3.0, "high_mps": 4.0, "fast_s_per_km": 250, "slow_s_per_km": 333.33}


class ExecutionScore(unittest.TestCase):
    """Deterministic score from lap averages; parameters from rules.json."""

    rules = build.load_rules()

    def analysis(self, steps, laps):
        return {"workout": {"name": "Tempo"}, "steps": steps, "laps": laps}

    def test_every_lap_in_range_scores_100(self):
        e = build.execution_score(self.analysis([_step(0, "warmup", PACE), _step(1, "active", PACE)],
                                                [_lap(0, 3.5), _lap(1, 3.2)]), None, self.rules)
        self.assertEqual((e["score"], e["grade"], e["headline"]), (100, "優秀", "照課表完成"))

    def test_faster_than_target_is_penalised_like_slower(self):
        cfg = self.rules["execution_score"]
        fast = build.execution_score(self.analysis([_step(0, "active", PACE)], [_lap(0, 4.2)]), None, self.rules)
        slow = build.execution_score(self.analysis([_step(0, "active", PACE)], [_lap(0, 3.0 * 0.95)]), None, self.rules)
        self.assertEqual(fast["score"], round(100 - cfg["penalty_per_pct"] * 5))  # 5% beyond the fast edge
        self.assertEqual(fast["score"], slow["score"])
        self.assertEqual(fast["steps"][0]["status"], "fast")
        self.assertIn("比課表快", fast["headline"])

    def test_main_set_carries_its_share_however_short(self):
        cfg = self.rules["execution_score"]
        steps = [_step(0, "warmup", PACE, 900), _step(1, "interval", PACE, 10, repeat=7), _step(2, "cooldown", PACE, 600)]
        laps = [_lap(0, 3.5, time_s=900)] + [_lap(1, 4.2, time_s=10) for _ in range(7)] + [_lap(2, 3.5, time_s=600)]
        e = build.execution_score(self.analysis(steps, laps), None, self.rules)
        main = next(st for st in e["steps"] if st["kind"] == "interval")
        self.assertAlmostEqual(main["weight"], cfg["main_share"])
        self.assertEqual(e["score"], int(cfg["main_share"] * main["score"] + (1 - cfg["main_share"]) * 100 + 0.5))  # half up
        self.assertEqual(main["label"], "7 趟節奏跑")

    def test_timeline_segments_follow_lap_order(self):
        steps = [_step(0, "interval", PACE, 10, repeat=2), _step(1, "rest", None, 60, repeat=2)]
        laps = [_lap(0, 4.2, time_s=10), _lap(1, 1.0), _lap(0, 3.5, time_s=10), _lap(1, 1.0)]
        e = build.execution_score(self.analysis(steps, laps), None, self.rules)
        self.assertEqual([seg["status"] for seg in e["segments"]], ["fast", "rest", "in", "rest"])

    def test_planned_step_without_laps_counts_as_missing(self):
        e = build.execution_score(self.analysis([_step(0, "warmup", PACE), _step(1, "active", PACE)], [_lap(0, 3.5)]), None, self.rules)
        self.assertEqual(e["steps"][1]["status"], "missing")
        self.assertEqual(e["headline"], "課表沒有跑完，節奏跑沒有跑到")
        self.assertEqual(e["segments"][-1], {"step": None, "label": "沒跑到", "status": "missing", "seconds": 60.0})

    def test_stopping_early_scores_the_unrun_time_as_zero(self):
        # 10/8 shape: warm-up, 3 × (10 min tempo + 3 min recovery), cool-down; stopped 38 s into rep 2
        steps = [_step(0, "warmup", PACE, 600), _step(1, "interval", PACE, 600, repeat=3),
                 _step(2, "recovery", PACE, 180, repeat=3), _step(3, "cooldown", PACE, 600)]
        laps = [_lap(0, 3.5, time_s=600), _lap(1, 3.6, time_s=600), _lap(2, 3.0, time_s=180), _lap(1, 3.6, time_s=38)]
        e = build.execution_score(self.analysis(steps, laps), None, self.rules)
        tempo, recovery = e["steps"][1], e["steps"][2]
        self.assertEqual((tempo["status"], tempo["reps_done"], tempo["quality_status"]), ("partial", 1, "in"))
        self.assertAlmostEqual(tempo["score"], 100 * 638 / 1800, places=1)
        self.assertEqual((recovery["status"], recovery["reps_done"]), ("partial", 1))
        self.assertEqual(e["steps"][3]["status"], "missing")
        self.assertEqual(e["headline"], "課表沒有跑完，3 趟節奏跑只跑完 1 趟")
        self.assertEqual(e["focus"], "跑到的部分平均 5:00/km，目標 4:10–5:33")
        self.assertLess(e["score"], 60)
        self.assertEqual(e["unrun_s"], 1800 - 638 + 540 - 180 + 600)

    def test_distance_steps_count_completion_by_distance(self):
        steps = [_step(0, "interval", PACE, None, repeat=4, distance_m=400)]
        e = build.execution_score(self.analysis(steps, [_lap(0, 3.5, time_s=114, distance_m=400) for _ in range(2)]), None, self.rules)
        st = e["steps"][0]
        self.assertEqual((st["status"], st["reps_done"], st["completion"]), ("partial", 2, 0.5))
        self.assertEqual(st["planned_s"], 456.0)  # the planned distance at the pace actually run

    def test_100_only_when_every_lap_is_in_range(self):
        laps = [_lap(0, hr=139, time_s=360) for _ in range(10)] + [_lap(0, hr=142, time_s=81)]
        e = build.execution_score(self.analysis([_step(0, "interval", HR, 3681)], laps), None, self.rules)
        self.assertEqual(e["score"], 99)  # 99.9 would round to 100
        self.assertEqual(e["headline"], "大致照課表完成，節奏跑 1 圈心率偏高")
        self.assertTrue(e["attention"][0].startswith("節奏跑大致在目標內，1 圈心率偏高"))

    def test_heart_rate_steps_never_say_fast_or_slow(self):
        laps = [_lap(0, hr=150), _lap(0, hr=110)]
        e = build.execution_score(self.analysis([_step(0, "interval", HR, 120)], laps), None, self.rules)
        self.assertEqual(e["steps"][0]["status"], "mixed")
        self.assertIn("心率時高時低", e["attention"][0])
        self.assertNotIn("時快時慢", e["summary"])

    def test_no_workout_or_no_targets_gives_no_score(self):
        self.assertIsNone(build.execution_score({"workout": None, "steps": [], "laps": []}, None, self.rules))
        self.assertIsNone(build.execution_score(self.analysis([_step(0, "active", None)], [_lap(0, 3.5)]), None, self.rules))

    def test_summary_reports_all_four_weather_items(self):
        weather = {"temp_c": 23.3, "humidity": 93, "dew_point_c": 22.2, "wind_kmh": 6, "wind_from": "e"}
        e = build.execution_score(self.analysis([_step(0, "active", PACE)], [_lap(0, 3.5)]), weather, self.rules)
        self.assertIn("23.3°C、濕度 93%、露點 22.2°C、東風 6 km/h", e["summary"])

    def test_garmin_score_from_a_synced_summary_reaches_the_line_text(self):
        with TempDemo() as d:
            d.rewrite_snapshot("get_activity.900000101.json", lambda doc: doc.update(workout_compliance_score=91))
            site = d.build()
        e = site["details"]["900000101"]["execution"]
        self.assertEqual(e["garmin_score"], 91)
        self.assertIn("（Garmin 91%）", e["line_text"])

    def test_demo_runs_carry_a_score_and_a_line_text(self):
        site = build.build(DEMO, "demo", log=QUIET)
        scored = [d["execution"] for d in site["details"].values() if d.get("execution")]
        self.assertTrue(scored)
        for e in scored:
            self.assertTrue(0 <= e["score"] <= 100)
            self.assertIn(f"{e['score']}%｜{e['grade']}", e["line_text"])


class AIReview(unittest.TestCase):
    """The in-app review: offline checks only (no API call)."""

    def setUp(self):
        self.site = build.build(DEMO, "demo", log=QUIET)
        self.aid = next(k for k, d in self.site["details"].items() if d.get("execution"))
        self.items = ai.evidence_items(self.site, self.aid)

    def review(self, text):
        return {"summary": "照課表完成。", "points": [{"text": text, "evidence": ["s0_hr", "s0_hr_high"]}], "next": []}

    def test_prompt_lists_only_computed_values(self):
        prompt = ai.prompt_text(self.site, self.aid)
        for e in self.items:
            self.assertIn(f"{e['id']}：", prompt)
        self.assertTrue(all(e["kind"] == "computed" for e in self.items))

    def test_saved_review_passes_build_verification(self):
        hr = next(e for e in self.items if e["id"] == "s0_hr")["shown"]
        insight = ai.insight_from_review(self.site, self.aid, self.review(f"平均心率 {hr}，低於上限 147。"), self.items, "test-model")
        with TempDemo() as d:
            d.write_insight(f"{insight['id']}.json", insight)
            site = d.build()
        saved = next(i for i in site["insights"] if i["id"] == insight["id"])
        self.assertEqual(saved["meta"]["kind"], "post_run")

    def test_number_not_from_build_is_rejected(self):
        with self.assertRaises(ai.AIError):
            ai.insight_from_review(self.site, self.aid, self.review("平均心率 150，低於上限 147。"), self.items, "test-model")

    def test_unknown_or_missing_evidence_is_rejected(self):
        bad = {"summary": "x", "points": [{"text": "心率穩定", "evidence": ["made_up"]}], "next": []}
        with self.assertRaises(ai.AIError):
            ai.insight_from_review(self.site, self.aid, bad, self.items, "m")
        bare = {"summary": "x", "points": [{"text": "心率穩定", "evidence": []}], "next": []}
        with self.assertRaises(ai.AIError):
            ai.insight_from_review(self.site, self.aid, bare, self.items, "m")


class AIPreRun(unittest.TestCase):
    """The plan page's pre-run briefing (offline: no API call)."""

    def snapshot(self, site):
        today = site["as_of"][:10]
        return next(w for w in site["workout_snapshots"] if w["detail"] and not w["rest"] and w["date"] >= today
                    and w["src"] == site["plan"]["src"])

    def answer(self, items, text):
        first = items[0]["id"]
        return {"summary": "今天的課表。", "points": [{"text": text, "evidence": [first]}], "next": []}

    def test_briefing_cites_the_snapshot_and_passes_the_build(self):
        with TempDemo() as d:
            site = d.build()
            snap = self.snapshot(site)
            _, items, outline = ai.evidence_items_pre(site, snap["id"], d.dir)
            self.assertTrue(any(e["id"] == "ws_name" for e in items))
            self.assertTrue(outline)
            self.assertIn("可以使用的數值", ai.prompt_text_pre(site, snap["id"], d.dir))
            now = dt.datetime.fromisoformat(site["as_of"])
            insight = ai.insight_from_pre(site, snap["id"], self.answer(items, f"課表名稱是 {items[0]['shown']}。"), items, "test-model", now)
            self.assertEqual(insight["kind"], "pre_run")
            d.write_insight(f"{insight['id']}.json", insight)
            built = d.build()
        saved = next(i for i in built["insights"] if i["id"] == insight["id"])
        self.assertEqual((saved["meta"]["kind"], saved["meta"]["subject"]["snapshot_id"]), ("pre_run", snap["id"]))

    def test_after_the_run_it_is_only_retrospective(self):
        site = build.build(DEMO, "demo", log=QUIET)
        paired = next(p for p in site["pairings"] if p.get("activity_id") and p.get("snapshot_id"))
        snap = next(w for w in site["workout_snapshots"] if w["id"] == paired["snapshot_id"])
        late = dt.datetime(2030, 1, 1, tzinfo=ai.TZ)
        self.assertEqual(ai.briefing_kind(site, snap, late), "retrospective")

    def test_a_number_not_in_the_snapshot_is_rejected(self):
        with TempDemo() as d:
            site = d.build()
            snap = self.snapshot(site)
            _, items, _ = ai.evidence_items_pre(site, snap["id"], d.dir)
            with self.assertRaises(ai.AIError):
                ai.insight_from_pre(site, snap["id"], self.answer(items, "總共要跑 987 分鐘。"), items, "m")

    def test_after_a_sync_only_the_missing_briefings_are_written(self):
        site = build.build(DEMO, "demo", log=QUIET)
        today = site["as_of"][:10]
        scored = [k for k, d in site["details"].items() if d.get("execution")]
        reviewed = {str(a["id"]) for a in site["activities"] if a.get("insight")}
        runs, snapshots = ai.todo(site, [int(k) for k in scored], today)
        self.assertEqual({str(r) for r in runs}, set(scored) - reviewed)
        by_id = {w["id"]: w for w in site["workout_snapshots"]}
        tomorrow = (dt.date.fromisoformat(today) + dt.timedelta(days=1)).isoformat()
        briefed = {(i["meta"].get("date"), i["meta"].get("garmin_uuid")) for i in site["insights"] if i["meta"]["subject"]["type"] == "workout_snapshot"}
        for sid in snapshots:
            w = by_id[sid]
            self.assertIn(w["date"], (today, tomorrow))
            self.assertFalse(w["rest"])
            self.assertNotIn((w["date"], w["garmin_uuid"]), briefed)
        self.assertEqual(ai.todo(site, [], "2031-01-01"), ([], []))

    def test_rest_days_have_nothing_to_explain(self):
        site = build.build(DEMO, "demo", log=QUIET)
        rest = next((w for w in site["workout_snapshots"] if w["rest"]), None)
        if rest:
            with self.assertRaises(ai.AIError):
                ai.evidence_items_pre(site, rest["id"], DEMO)


class SyncConverters(unittest.TestCase):
    """python-garminconnect replies → the shape build.py reads (synthetic replies, no network)."""

    def test_activity_list(self):
        raw = [{"activityId": 1, "activityName": "Tempo", "activityType": {"typeKey": "running"}, "eventType": {"typeKey": "training"},
                "startTimeLocal": "2026-10-08 18:01:59", "distance": 4719.6, "duration": 1417.6, "averageHR": 149.0, "maxHR": 165.0}]
        doc = sync.convert_activities(raw, "2026-10-08", "2026-10-08")
        a = doc["activities"][0]
        self.assertEqual((a["id"], a["type"], a["start_time"], a["avg_hr_bpm"]), (1, "running", "2026-10-08 18:01:59", 149.0))
        self.assertFalse(doc["has_more"])

    RAW_WEATHER = {"temp": 77, "apparentTemp": 77, "dewPoint": 70, "relativeHumidity": 79, "windSpeed": 11,
                   "windDirection": 110, "windDirectionCompassPoint": "ese", "windGust": None,
                   "weatherStationDTO": {"id": "RCSS", "name": "Sungshan / Taipei"}, "weatherTypeDTO": {"desc": "Mostly Cloudy"}}

    def test_weather_temperature_is_fahrenheit_wind_is_the_account_unit(self):
        # the 10/8 reply: 77 °F, wind 11 (a metric account gets km/h, as garmin_mcp documents)
        w = sync.convert_weather(self.RAW_WEATHER, 7, "metric")
        self.assertEqual((w["temperature"], w["dew_point"], w["wind_speed"], w["wind_direction_compass"]), (25.0, 21.1, 11, "ese"))
        self.assertEqual((w["station_id"], w["weather_description"]), ("RCSS", "Mostly Cloudy"))
        self.assertEqual(sync.convert_weather(self.RAW_WEATHER, 7, "statute_us")["wind_speed"], 18)  # mph → km/h

    def test_unknown_unit_system_leaves_wind_out(self):
        w = sync.convert_weather(self.RAW_WEATHER, 7, None)
        self.assertNotIn("wind_speed", w)
        self.assertEqual(w["temperature"], 25.0)

    def test_missing_values_are_left_out(self):
        self.assertEqual(sync.convert_weather({}, 7, "metric"), {"activity_id": 7, "temperature_unit": "C"})

    def test_activity_summary_keeps_garmins_execution_score(self):
        raw = {"activityId": 7, "activityName": "Tempo", "summaryDTO": {"directWorkoutComplianceScore": 19, "activityTrainingLoad": 80.5}}
        a = sync.convert_activity(raw)
        self.assertEqual((a["workout_compliance_score"], a["training_load"]), (19, 80.5))

    def test_coordinates_are_scrubbed_from_raw_replies(self):
        raw = [{"activityId": 7, "startLatitude": 25.0, "startLongitude": 121.5, "summaryDTO": {"endLatitude": 25.1, "distance": 4719.6}}]
        self.assertEqual(sync.scrub(raw), [{"activityId": 7, "summaryDTO": {"distance": 4719.6}}])

    def test_reconvert_rewrites_converted_files_from_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            raw = dict(self.RAW_WEATHER, latitude=25.07, longitude=121.55)
            sync._save_pair(folder, "get_activity_weather.7", raw, sync.convert_weather(raw, 7, None),
                            "get_activity_weather", {"activity_id": 7}, "2026-10-14T16:33+08:00")
            self.assertNotIn("wind_speed", json.loads((folder / "get_activity_weather.7.json").read_text()))
            self.assertEqual(sync.reconvert(folder, "metric"), ["get_activity_weather.7.json"])
            self.assertEqual(json.loads((folder / "get_activity_weather.7.json").read_text())["wind_speed"], 11)
            self.assertNotIn("latitude", (folder / "get_activity_weather.7.raw.json").read_text())
            manifest = json.loads((folder / "manifest.json").read_text())
            entry = next(e for e in manifest["files"] if e["file"] == "get_activity_weather.7.json")
            self.assertEqual(entry["sha256"], hashlib.sha256((folder / "get_activity_weather.7.json").read_bytes()).hexdigest())
            self.assertEqual(sync.reconvert(folder, "metric"), [])

    def test_position_fields_are_dropped(self):
        self.assertTrue(sync.is_private("lap", "start_position_lat"))
        self.assertTrue(sync.is_private("lap", "unknown_27"))
        self.assertFalse(sync.is_private("workout_step", "unknown_27"))
        self.assertFalse(sync.is_private("lap", "avg_heart_rate"))


def _pace_step(order, kind, seconds, fast=None, slow=None):
    step = {"type": "ExecutableStepDTO", "stepOrder": order, "stepType": {"stepTypeKey": kind},
            "endCondition": {"conditionTypeKey": "time"}, "endConditionValue": seconds, "targetType": {"workoutTargetTypeKey": "no.target"}}
    if fast:
        step.update(targetType={"workoutTargetTypeKey": "pace.zone"}, targetValueOne=fast, targetValueTwo=slow)
    return step


TEMPO_UUID = "aaaaaaaa-1111-2222-3333-444444444444"
RAW_TEMPO = {"workoutUuid": TEMPO_UUID, "workoutName": "Tempo", "sportType": {"sportTypeKey": "running"}, "workoutPhrase": "TEMPO",
             "description": "3x10:00@4:35/km", "estimatedDurationInSecs": 3360, "trainingEffectLabel": "TEMPO", "estimatedTrainingEffect": 3.5,
             "workoutSegments": [{"segmentOrder": 1, "sportType": {"sportTypeKey": "running"}, "workoutSteps": [
                 _pace_step(1, "warmup", 600.0, 3.25, 2.888),
                 {"type": "RepeatGroupDTO", "stepOrder": 4, "stepType": {"stepTypeKey": "repeat"}, "numberOfIterations": 3,
                  "endCondition": {"conditionTypeKey": "iterations"}, "endConditionValue": 3.0,
                  "workoutSteps": [_pace_step(2, "interval", 600.0, 3.805, 3.527), _pace_step(3, "recovery", 180.0)]},
                 _pace_step(5, "cooldown", 600.0)]}]}


def _coach_reply(workouts):
    return {"data": {"trainingPlanScalar": {"trainingPlanWorkoutScheduleDTOS": [
        {"planName": "Demo Plan", "trainingPlanId": 1, "trainingPlanClassification": "FBT_ADAPTIVE",
         "trainingPlanDetailsDTO": {"trainingType": "RUNNING"}, "workoutScheduleSummaries": workouts}] if workouts else []}}}


WEEK = [{"scheduleDate": "2026-10-07", "workoutUuid": TEMPO_UUID, "trainingPlanId": 1, "fbtAdaptivePlanId": 1, "workoutName": "Tempo",
         "workoutType": "running", "tpPlanName": "Demo Plan", "workoutPhrase": "TEMPO", "estimatedDurationInSecs": 3360},
        {"scheduleDate": "2026-10-08", "workoutUuid": "bbbbbbbb-1111-2222-3333-444444444444", "trainingPlanId": 1,
         "tpPlanName": "Demo Plan", "workoutPhrase": "FORCED_REST", "isRestDay": True}]


class FakeGarmin:
    """Read-only calls sync_coach makes, answered from fixtures; records every call."""

    def __init__(self, week):
        self.week, self.calls = week, []

    def query_garmin_graphql(self, query):
        self.calls.append(query["query"])
        return _coach_reply(self.week)

    def connectapi(self, url):
        self.calls.append(url)
        return RAW_TEMPO


class CoachSync(unittest.TestCase):
    """Garmin Coach window + workout detail → the JSON get_garmin_coach_workouts / get_workout_by_id returned."""

    def test_window_matches_the_mcp_shape(self):
        w = sync.convert_coach_window(_coach_reply(WEEK), "2026-10-07")
        self.assertEqual(w["plans"], [{"name": "Demo Plan", "training_plan_id": 1, "classification": "FBT_ADAPTIVE", "training_type": "RUNNING"}])
        self.assertEqual(w["workouts"][0], {"date": "2026-10-07", "workout_uuid": TEMPO_UUID, "training_plan_id": 1, "fbt_adaptive_plan_id": 1,
                                            "name": "Tempo", "sport": "running", "completed": False, "training_plan": "Demo Plan",
                                            "workout_type": "TEMPO", "estimated_duration_seconds": 3360})
        self.assertTrue(w["workouts"][1]["is_rest_day"])
        self.assertIsNone(sync.convert_coach_window(_coach_reply([]), "2026-10-14"))

    def test_workout_steps_read_like_the_mcp_snapshot(self):
        d = sync.convert_workout(RAW_TEMPO)
        steps = [st for seg in d["segments"] for st in build.normalize_steps(seg["steps"])]
        self.assertEqual([st["kind"] for st in steps], ["warmup", "repeat", "cooldown"])
        self.assertEqual((steps[1]["repeat"], [x["kind"] for x in steps[1]["steps"]]), (3, ["interval", "recovery"]))
        self.assertEqual(build.planned_seconds(steps), 600 + 3 * (600 + 180) + 600)
        self.assertEqual(steps[1]["steps"][0]["target"]["type"], "pace")

    def test_sync_saves_the_window_once_and_the_build_uses_it(self):
        with TempDemo() as d:
            folder = d.dir / "raw" / "2026-10-07-sync"
            folder.mkdir()
            garmin = FakeGarmin(WEEK)
            first = sync.sync_coach(garmin, d.dir, folder, dt.date(2026, 10, 7), "2026-10-07T07:35+08:00", "0735", log=QUIET)
            self.assertEqual((first["window"], first["first"], first["last"]), ("saved", "2026-10-07", "2026-10-08"))
            self.assertEqual(first["new_workouts"], 1)  # the rest day has no detail to fetch
            again = sync.sync_coach(garmin, d.dir, folder, dt.date(2026, 10, 7), "2026-10-07T07:36+08:00", "0736", log=QUIET)
            self.assertEqual((again["window"], again["new_workouts"]), ("unchanged", 0))
            self.assertEqual(sync.sync_coach(FakeGarmin([]), d.dir, folder, dt.date(2026, 10, 7), "2026-10-07T07:37+08:00", "0737",
                                             log=QUIET)["window"], "none")
            self.assertEqual(sum(1 for c in garmin.calls if c.startswith("workout-service")), 1)
            self.assertTrue(all(c.startswith(("query", "workout-service")) for c in garmin.calls))  # read-only calls only
            site = d.build()
        self.assertEqual(site["plan"]["captured_at"], "2026-10-07T07:35+08:00")
        tempo = next(s for s in site["workout_snapshots"] if s["garmin_uuid"] == TEMPO_UUID)
        self.assertEqual((tempo["detail_status"], tempo["detail"]["planned_total_s"]), ("ok", 3540.0))


class LineMessage(unittest.TestCase):
    def test_flex_message_carries_the_score_and_watch_text(self):
        site = build.build(DEMO, "demo", log=QUIET)
        aid, detail = next((k, d) for k, d in site["details"].items() if d.get("execution"))
        activity = next(a for a in site["activities"] if str(a["id"]) == aid)
        msg = notify_line.run_message(activity, detail["execution"], "http://example.test")
        self.assertEqual(msg["altText"], detail["execution"]["line_text"])
        self.assertIn(f"{detail['execution']['score']}%", json.dumps(msg, ensure_ascii=False))
        self.assertIn(f"#/activity/{aid}", json.dumps(msg))
        self.assertNotIn("footer", notify_line.run_message(activity, detail["execution"], None)["contents"])

    def test_no_empty_text_and_garmin_score_when_known(self):
        site = build.build(DEMO, "demo", log=QUIET)
        aid, detail = next((k, d) for k, d in site["details"].items() if d.get("execution"))
        activity = next(a for a in site["activities"] if str(a["id"]) == aid)
        execution = dict(detail["execution"], focus=None, garmin_score=19)
        texts = [c["text"] for c in notify_line.run_message(activity, execution)["contents"]["body"]["contents"] if c["type"] == "text"]
        self.assertTrue(all(t.strip() for t in texts))  # LINE rejects empty text components
        self.assertIn("Garmin 執行分數 19%", texts)


class WeekView(unittest.TestCase):
    """The home page week runs Monday to Sunday; every day says where its workout came from."""

    def test_monday_to_sunday_with_a_source_for_every_day(self):
        site = build.build(DEMO, "demo", log=QUIET)
        days = site["plan"]["days"]
        self.assertEqual(len(days), 7)
        self.assertEqual(dt.date.fromisoformat(days[0]["date"]).weekday(), 0)
        self.assertEqual(days[0]["date"], site["plan"]["week_of"])
        for d in days:
            self.assertEqual(sum(bool(d.get(k)) for k in ("snapshot_id", "executed", "missing")), 1, d)

    def test_workout_details_name_the_main_set_from_rules(self):
        site = build.build(DEMO, "demo", log=QUIET)
        labels = build.load_rules()["execution_score"]["main_labels"]
        with_detail = [w for w in site["workout_snapshots"] if w["detail"]]
        self.assertTrue(with_detail)
        for w in with_detail:
            self.assertEqual(w["detail"]["main_label"], labels.get(w["name"]))

    def test_a_past_day_shows_the_workout_the_watch_ran(self):
        analysis = {"workout": {"name": "Base", "description": None, "estimated_duration_s": 3720.0}}
        snaps = build.Snapshots(DEMO / "raw")
        snapshots = build.workout_snapshots(snaps)
        window_days = {w["date"] for w in snaps.doc(snaps.find("get_garmin_coach_workouts")[0]["ref"])["workouts"]}
        monday = dt.date.fromisoformat(min(window_days))
        monday -= dt.timedelta(days=monday.weekday())
        past = next(d for d in ((monday + dt.timedelta(days=i)).isoformat() for i in range(7)) if d not in window_days)
        run = {"id": 1, "date": past, "kind": "run"}
        plan = build.normalize_plan(snaps, snapshots, monday, [run], {"1": {"analysis": analysis}})
        day = next(d for d in plan["days"] if d["date"] == past)
        self.assertEqual(day["executed"]["name"], "Base")
        self.assertNotIn("snapshot_id", day)


class Highlights(unittest.TestCase):
    """「重點」 sentences on the trends and body pages: plain words, numbers from the computed data."""

    rules = build.load_rules()

    def test_trends_compare_this_year_and_recent_weeks(self):
        site = build.build(DEMO, "demo", log=QUIET)
        texts = [h["text"] for h in site["trends"]["highlights"]]
        self.assertTrue(texts[0].startswith("今年 1/1–"))
        self.assertIn("無法比較", texts[0])  # the demo has no data for last year
        self.assertTrue(any("HRV" in t and "不推論原因" in t for t in texts))

    def test_body_change_is_judged_against_same_day_noise(self):
        body = {"fields": {"weight_kg": "體重", "percent_body_fat": "體脂率", "skeletal_muscle_mass_kg": "骨骼肌量"},
                "max_same_day_spread": {"weight_kg": 0.1, "percent_body_fat": 0.7, "skeletal_muscle_mass_kg": 0.3},
                "latest": {"date": "2026-10-10", "weight_kg": 67.8, "percent_body_fat": 17.6, "skeletal_muscle_mass_kg": 31.4},
                "daily": [{"date": "2026-09-25", "weight_kg": 67.9, "percent_body_fat": 16.1, "skeletal_muscle_mass_kg": 31.4},
                          {"date": "2026-10-10", "weight_kg": 67.8, "percent_body_fat": 17.7, "skeletal_muscle_mass_kg": 31.4}]}
        texts = [h["text"] for h in build.body_highlights(body, dt.date(2026, 10, 15), self.rules)]
        change = texts[1]
        self.assertIn("體重 -0.1 kg（在同日重測的差距內", change)
        self.assertIn("體脂率 +1.6 個百分點（超過同日重測的差距 0.7）", change)
        self.assertIn("骨骼肌量 持平", change)
        self.assertEqual(texts[2], "距離上次量測 5 天。")
        stale = build.body_highlights(body, dt.date(2026, 12, 31), self.rules)
        self.assertEqual(stale[2]["tone"], "warn")


class KeysAndAutoSync(unittest.TestCase):
    """The sync page's key form and the automatic sync timer (no network)."""

    def test_saving_a_key_keeps_the_other_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env.local"
            env.write_text("export LINE_USER_ID=U123\nexport ANTHROPIC_API_KEY=old\n")
            environ = {}
            envfile.save(env, "ANTHROPIC_API_KEY", "sk-ant-new_key-1", environ)
            self.assertEqual(env.read_text(), "export LINE_USER_ID=U123\nexport ANTHROPIC_API_KEY=sk-ant-new_key-1\n")
            self.assertEqual(environ["ANTHROPIC_API_KEY"], "sk-ant-new_key-1")
            self.assertEqual(env.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(ValueError):
                envfile.save(env, "ANTHROPIC_API_KEY", "sk-ant-x; rm -rf ~", environ)

    def test_key_problems_name_what_is_wrong(self):
        self.assertEqual(ai.key_problems("sk-ant-api03-abc"), [])
        self.assertIn("含有引號", ai.key_problems("“sk-ant-api03-abc”")[0])
        self.assertTrue(any("空白" in p for p in ai.key_problems(" sk-ant-api03-abc")))
        self.assertTrue(any("sk-ant-" in p for p in ai.key_problems("abc123")))
        self.assertEqual(ai.check_key("")["problems"], ["沒有設定 ANTHROPIC_API_KEY"])

    def test_auto_sync_waits_after_a_sync_or_a_failed_attempt(self):
        now = dt.datetime(2026, 10, 15, 9, 0, tzinfo=ai.TZ)
        self.assertFalse(sync.auto_sync_due({}, now))
        on = {"auto_sync": {"enabled": True}}
        self.assertTrue(sync.auto_sync_due(on, now))
        recent = dict(on, last_sync={"fetched_at": "2026-10-15T08:50+08:00"})
        self.assertFalse(sync.auto_sync_due(recent, now))
        self.assertTrue(sync.auto_sync_due(recent, now + dt.timedelta(minutes=5)))
        failing = {"auto_sync": {"enabled": True, "last_attempt": "2026-10-15T08:55+08:00"}, "last_sync": {"fetched_at": "2026-10-15T07:00+08:00"}}
        self.assertFalse(sync.auto_sync_due(failing, now))  # retried every 15 minutes, not every check


RACE = {"id": 11, "itemType": "event", "date": "2026-12-20", "title": "Taipei Marathon", "isRace": True, "primaryEvent": True,
        "subscribed": True, "completionTarget": {"unitType": "distance", "unit": "kilometer", "value": 21.0975},
        "eventTimeLocal": {"startTimeHhMm": "06:30", "timeZoneId": "Asia/Taipei"}, "shareableEventUuid": "u-11"}


class FakeGarminExtras:
    """Calendar feeds, nightly HRV and yearly activity lists, recording every (read-only) call."""

    def __init__(self, no_hrv=()):
        self.calls, self.no_hrv = [], set(no_hrv)

    def get_scheduled_workouts(self, year, month):
        self.calls.append(f"calendar {year}-{month:02d}")
        items = [{"itemType": "workout", "date": f"{year}-{month:02d}-01", "title": "Base"}]
        if (year, month) == (2026, 12):
            items += [RACE, dict(RACE)]  # the same race twice: kept once
        return {"calendarItems": items}

    def connectapi(self, path):
        self.calls.append(path)
        return {"eventCustomization": {"customGoal": {"unitType": "time", "unit": "second", "value": 5550}}}

    def get_hrv_data(self, date):
        self.calls.append(f"hrv {date}")
        if date in self.no_hrv:
            return None
        return {"hrvSummary": {"lastNightAvg": 50.44, "weeklyAvg": 52, "status": "BALANCED"}}

    def get_activities_by_date(self, start, end):
        self.calls.append(f"list {start}")
        year = start[:4]
        return [{"activityId": int(year) * 10 + i, "activityName": f"Run {year}", "activityType": {"typeKey": "running"},
                 "startTimeLocal": f"{year}-03-0{i + 1} 07:00:00", "distance": 10000.0, "duration": 3000.0} for i in range(2)]


class RacesAndHrv(unittest.TestCase):
    """Races and nightly HRV from the web-page sync, in the JSON the MCP tools returned; not every 15 minutes."""

    def test_calendar_feed_becomes_the_race_list(self):
        g = FakeGarminExtras()
        months, details = sync.fetch_calendar(g, dt.date(2026, 11, 1), dt.date(2026, 12, 31))
        doc = sync.convert_calendar_events(months, details, "2026-11-01", "2026-12-31")
        self.assertEqual(doc["count"], 1)  # workouts in the same feed are not events; the repeat is dropped
        race = doc["events"][0]
        self.assertEqual((race["title"], race["distance_meters"], race["goal_time_seconds"], race["primary_event"]),
                         ("Taipei Marathon", 21097.5, 5550.0, True))
        self.assertEqual(g.calls.count("/calendar-service/event/11"), 1)
        self.assertEqual(sync.convert_calendar_events(months, {}, "2026-11-01", "2026-11-30")["count"], 0)

    def test_hrv_nights_without_a_value_are_left_out(self):
        doc = sync.convert_hrv({"2026-10-07": {"hrvSummary": {"lastNightAvg": 49.96, "status": "BALANCED"}}, "2026-10-08": None},
                               "2026-10-07", "2026-10-08")
        self.assertEqual(doc["trend"], [{"date": "2026-10-07", "last_night_avg_hrv_ms": 50.0, "status": "BALANCED"}])
        self.assertEqual((doc["days_with_data"], doc["period_avg_hrv_ms"]), (1, 50.0))

    def test_races_daily_hrv_every_six_hours_and_the_build_reads_both(self):
        tz = sync.TZ
        with TempDemo() as d:
            folder = d.dir / "raw" / "2026-10-08-sync"
            folder.mkdir()
            g = FakeGarminExtras()
            now = dt.datetime(2026, 10, 8, 8, 0, tzinfo=tz)
            races = sync.sync_races(g, d.dir, folder, now, sync.stamp(now), "0800", log=QUIET)
            hrv = sync.sync_hrv(g, d.dir, folder, now, sync.stamp(now), "0800", log=QUIET)
            self.assertEqual((races["status"], races["races"], hrv["status"]), ("saved", 1, "saved"))
            self.assertIn("hrv 2026-10-08", g.calls)
            self.assertLessEqual(sum(c.startswith("hrv") for c in g.calls), 3)  # only since the last capture, not 30 nights
            later = now + dt.timedelta(hours=1)
            self.assertEqual(sync.sync_races(g, d.dir, folder, later, sync.stamp(later), "0900", log=QUIET)["status"], "not_due")
            self.assertEqual(sync.sync_hrv(g, d.dir, folder, later, sync.stamp(later), "0900", log=QUIET)["status"], "not_due")
            self.assertTrue(all(c.startswith(("calendar", "/calendar-service/event", "hrv")) for c in g.calls))
            site = d.build(as_of="2026-10-08T09:00+08:00")
        race = next(r for r in site["races"] if r["title"] == "Taipei Marathon")
        self.assertEqual((race["goal_time_s"], race["even_splits"]["points"][-1]["elapsed_s"]), (5550.0, 5550))
        self.assertIn("2026-10-08", [n["date"] for n in site["hrv"]["days"]])

    def test_history_backfill_skips_years_already_saved(self):
        class Session:
            def __init__(self, client):
                self.client = client

            def resume(self):
                return self.client

        g = FakeGarminExtras(no_hrv={"2026-09-01"})  # before the demo's own HRV (9/8–10/7)
        noon = dt.datetime(2026, 10, 8, 12, 0, tzinfo=sync.TZ)
        with TempDemo() as d, mock.patch.object(sync, "now_local", return_value=noon):
            first = sync.backfill(Session(g), d.dir, years=2, hrv_nights=40, log=QUIET)
            self.assertEqual([y["year"] for y in first["years"]], [2026, 2025, 2024])
            self.assertEqual(first["activities"], 6)
            asked = sum(c.startswith("hrv") for c in g.calls)
            self.assertLessEqual(asked, 40)  # nights the demo already had are not asked again
            g.calls.clear()
            again = sync.backfill(Session(g), d.dir, years=2, hrv_nights=40, log=QUIET)
            self.assertEqual([y.get("status") for y in again["years"]], [None, "already_saved", "already_saved"])
            self.assertEqual([c for c in g.calls if c.startswith("list")], ["list 2026-01-01"])  # this year: always again
            self.assertEqual([c for c in g.calls if c.startswith("hrv")], ["hrv 2026-09-01"])  # only the night with no value
            site = d.build(as_of="2026-10-08T12:00+08:00")
        self.assertTrue({20240, 20250, 20260} <= {a["id"] for a in site["activities"]})


def _fit(**session):
    return {"messages": [{"type": "session", "fields": [{"name": k, "value": v} for k, v in session.items()]}]}


ZONE_SETTINGS = [
    {"sport": "DEFAULT", "trainingMethod": "HR_MAX", "maxHeartRateUsed": 190, "zone1Floor": 95, "zone2Floor": 114,
     "zone3Floor": 133, "zone4Floor": 152, "zone5Floor": 171},
    {"sport": "RUNNING", "trainingMethod": "LACTATE_THRESHOLD", "maxHeartRateUsed": 178, "restingHeartRateUsed": 48,
     "lactateThresholdHeartRateUsed": 157, "zone1Floor": 111, "zone2Floor": 123, "zone3Floor": 138, "zone4Floor": 151, "zone5Floor": 165},
]


class Glossary(unittest.TestCase):
    """The 名詞 page's numbers: running dynamics in Garmin's display units, and the runner's own zones."""

    def test_running_dynamics_in_the_units_garmin_shows(self):
        d = build.run_dynamics(_fit(avg_running_cadence=88, avg_fractional_cadence=0.296875, avg_step_length=936.3,
                                    avg_stance_time=256.0, avg_vertical_oscillation=81.1, avg_vertical_ratio=8.67,
                                    avg_power=269, avg_stance_time_balance=None, enhanced_avg_speed=2.77))
        self.assertEqual(d, {"cadence_spm": 176.6, "stride_m": 0.94, "gct_ms": 256.0, "gct_balance_pct": None,
                             "vo_cm": 8.1, "vr_pct": 8.7, "power_w": 269, "speed_mps": 2.77})
        self.assertAlmostEqual(d["cadence_spm"] * d["stride_m"] / 60, d["speed_mps"], delta=0.02)  # speed = cadence × stride
        self.assertIsNone(build.run_dynamics(_fit(avg_heart_rate=139, enhanced_avg_speed=2.77)))  # no strap: nothing, not zeros
        self.assertIsNone(build.run_dynamics({"messages": []}))

    def test_zones_from_the_running_profile_else_from_a_run(self):
        with TempDemo() as d:
            folder = d.dir / "raw" / "2026-10-08-sync"
            folder.mkdir()
            self.assertIsNone(d.build()["hr_zones"])  # the demo has neither
            sys.path.insert(0, str(ROOT / "scripts"))
            import add_snapshot
            path = folder / "get_activity_hr_in_timezones.1.json"
            path.write_text(json.dumps([{"zoneNumber": i + 1, "zoneLowBoundary": b} for i, b in enumerate((100, 120, 140, 150, 160))]))
            add_snapshot.add(path, "get_activity_hr_in_timezones", {"activity_id": 1}, "2026-10-08T07:00+08:00", "synthetic", "test", None)
            z = d.build()["hr_zones"]
            self.assertEqual((z["basis"], z["zones"][0], z["zones"][4]), ("activity", {"zone": 1, "low": 100, "high": 119}, {"zone": 5, "low": 160, "high": None}))
            path = folder / "get_heart_rate_zones.json"
            path.write_text(json.dumps(ZONE_SETTINGS))
            add_snapshot.add(path, "get_heart_rate_zones", {}, "2026-10-08T07:01+08:00", "synthetic", "test", None)
            z = d.build()["hr_zones"]
        self.assertEqual((z["basis"], z["sport"], z["method_label"], z["lthr"], z["max_hr"]), ("settings", "RUNNING", "%LTHR", 157, 178))
        self.assertEqual(z["zones"][1], {"zone": 2, "low": 123, "high": 137})
        self.assertEqual(z["zones"][4], {"zone": 5, "low": 165, "high": 178})

    def test_lab_thresholds_from_profile_json(self):
        with TempDemo() as d:
            self.assertIsNone(d.build()["profile"])  # optional: the demo has none
            (d.dir / "profile.json").write_text(json.dumps({"lab": {"vt1_bpm": 128, "vt2_bpm": 155, "max_hr_bpm": 175,
                                                                    "date": "2026-09-23", "source": "lab", "extra": "dropped"}}))
            lab = d.build()["profile"]["lab"]
            self.assertEqual((lab["vt1_bpm"], lab["vt2_bpm"], lab["max_hr_bpm"], "extra" in lab), (128, 155, 175, False))
            (d.dir / "profile.json").write_text(json.dumps({"lab": {"vt1_bpm": 128.5, "vt2_bpm": 999}}))
            self.assertIsNone(d.build()["profile"])  # not whole numbers / out of range: nothing shown
            (d.dir / "profile.json").write_text(json.dumps({"lab": {"vt1_bpm": 160, "vt2_bpm": 150}}))
            with self.assertRaises(build.BuildError):
                d.build()

    def test_zone_settings_once_a_day_and_read_only(self):
        class Client:
            calls = 0

            def get_heart_rate_zones(self):
                Client.calls += 1
                return ZONE_SETTINGS

        with TempDemo() as d:
            folder = d.dir / "raw" / "2026-10-08-sync"
            folder.mkdir()
            now = dt.datetime(2026, 10, 8, 8, 0, tzinfo=sync.TZ)
            first = sync.sync_hr_zones(Client(), d.dir, folder, now, sync.stamp(now), "0800", log=QUIET)
            later = now + dt.timedelta(hours=3)
            self.assertEqual(sync.sync_hr_zones(Client(), d.dir, folder, later, sync.stamp(later), "1100", log=QUIET)["status"], "not_due")
            tomorrow = now + dt.timedelta(days=1)
            again = sync.sync_hr_zones(Client(), d.dir, folder, tomorrow, sync.stamp(tomorrow), "0800", log=QUIET)
            site = d.build(as_of="2026-10-09T09:00+08:00")
        self.assertEqual((first["status"], again["status"], Client.calls), ("saved", "unchanged", 2))
        self.assertEqual(site["hr_zones"]["method"], "LACTATE_THRESHOLD")


class FreshRunsOnly(unittest.TestCase):
    """A first sync finds two weeks of "new" runs; only the ones that just finished get a LINE message."""

    def test_only_runs_from_the_last_day_are_notified(self):
        import datetime as dt
        import server
        site = {"activities": [
            {"id": 1, "start_local": "2026-10-15T06:10:00"},   # this morning
            {"id": 2, "start_local": "2026-10-14T07:00:00"},   # yesterday, 25 h ago
            {"id": 3, "start_local": "2026-10-04T19:40:00"},   # last week
            {"id": 4, "start_local": None},
        ]}
        now = dt.datetime(2026, 10, 15, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=8)))
        self.assertEqual(server.recent_runs(site, [1, 2, 3, 4, 99], now), [1])
        self.assertEqual(server.recent_runs(site, ["2"], now, hours=48), ["2"])


class ContainerMode(unittest.TestCase):
    """server.py on 0.0.0.0 (Azure Container Apps): only behind Azure's sign-in."""

    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server

    def test_local_is_open_public_needs_a_signed_in_user(self):
        ok = self.server.access_ok
        self.assertTrue(ok("/api/status", {}, public=False))
        self.assertFalse(ok("/api/status", {}, public=True))
        self.assertFalse(ok("/", {}, public=True))
        self.assertTrue(ok("/api/health", {}, public=True))
        self.assertTrue(ok("/webhook/line", {}, public=True))
        signed = {"X-MS-CLIENT-PRINCIPAL-NAME": "Runner@Example.com"}
        self.assertFalse(ok("/", signed, public=True))  # signed in, but no list: nobody gets in
        self.assertFalse(ok("/", signed, public=True, allowed=" , "))
        self.assertTrue(ok("/", signed, public=True, allowed="runner@example.com, coach@example.com"))
        self.assertFalse(ok("/", signed, public=True, allowed="someone@example.com"))
        self.assertTrue(ok("/", {"X-MS-CLIENT-PRINCIPAL-NAME": "J3rryHo"}, public=True, allowed="j3rryho"))
        self.assertFalse(ok("/", {"X-MS-CLIENT-PRINCIPAL-NAME": "j3rryho2"}, public=True, allowed="j3rryho"))

    def github(self, login=None, display=None, typ="urn:github:login"):
        claims = [{"typ": "urn:github:name", "val": display or ""}]
        if login is not None:
            claims.append({"typ": typ, "val": login})
        raw = base64.b64encode(json.dumps({"auth_typ": "github", "claims": claims}).encode()).decode().rstrip("=")
        headers = {"X-MS-CLIENT-PRINCIPAL-IDP": "github", "X-MS-CLIENT-PRINCIPAL": raw}
        if display:
            headers["X-MS-CLIENT-PRINCIPAL-NAME"] = display
        return headers

    def test_github_sign_in_is_matched_on_the_login_never_the_display_name(self):
        ok = self.server.access_ok
        self.assertEqual(self.server.signed_in(self.github("J3rryHo")), ("github", "j3rryho"))
        self.assertTrue(ok("/", self.github("J3rryHo"), public=True, allowed="j3rryho"))
        # someone else names themselves "j3rryho" on GitHub: the display name must not let them in
        self.assertFalse(ok("/", self.github("attacker", display="j3rryho"), public=True, allowed="j3rryho"))
        self.assertFalse(ok("/", self.github(None, display="j3rryho"), public=True, allowed="j3rryho"))
        self.assertEqual(self.server.signed_in({"X-MS-CLIENT-PRINCIPAL-IDP": "github", "X-MS-CLIENT-PRINCIPAL": "%%%"}), ("github", ""))
        # Microsoft sign-in keeps using the principal name (an email)
        aad = {"X-MS-CLIENT-PRINCIPAL-IDP": "aad", "X-MS-CLIENT-PRINCIPAL-NAME": "Runner@Example.com"}
        self.assertTrue(ok("/", aad, public=True, allowed="runner@example.com"))
        self.assertIn("沒有給出", self.server.denied_message("", "github"))

    def test_refusal_names_the_signed_in_account(self):
        self.assertIn("需要先登入", self.server.denied_message(""))
        self.assertIn("「Jerry Ho」", self.server.denied_message("Jerry Ho", "github"))
        page = self.server.denied_page("<b>x</b>", "github")
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", page)
        self.assertNotIn("<b>x</b>", page)
        self.assertIn("/.auth/logout", page)

    def test_connections_stay_open_for_gets_and_close_after_posts(self):
        import http.client
        httpd = self.server.Server(("127.0.0.1", 0), self.server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
            for _ in range(3):  # three requests on one connection, as Azure's proxy sends them
                conn.request("GET", "/api/health")
                r = conn.getresponse()
                self.assertEqual((r.status, r.version, json.loads(r.read())), (200, 11, {"ok": True}))
            conn.request("POST", "/api/sync", body=b'{"unread": true}')  # no X-Coach-Log: refused, body never read
            r = conn.getresponse()
            r.read()
            self.assertEqual((r.status, r.getheader("Connection")), (403, "close"))
            conn.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_public_paths_cannot_climb_out_of_an_open_path(self):
        ok, me = self.server.access_ok, {"X-MS-CLIENT-PRINCIPAL-NAME": "j3rryho"}
        for path in ("/webhook/line/../../data/real/site.json", "/api/health/%2e%2e/%2E%2E/index.html", "/./api/status"):
            self.assertFalse(ok(path, me, public=True, allowed="j3rryho"), path)
            self.assertTrue(ok(path, {}, public=False), path)  # local server: unchanged
        self.assertTrue(ok("/data/real/site.json", me, public=True, allowed="j3rryho"))

    def test_public_host_refuses_to_start_without_azure_sign_in(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("COACH_LOG_AUTH", None)
            self.assertEqual(self.server.main(["--host", "0.0.0.0", "--port", "0"]), 1)

    def test_public_host_refuses_to_start_without_an_allowed_list(self):
        with mock.patch.dict(os.environ, {"COACH_LOG_AUTH": "azure"}, clear=False):
            os.environ.pop("COACH_LOG_ALLOWED_USERS", None)
            self.assertEqual(self.server.main(["--host", "0.0.0.0", "--port", "0"]), 1)
            os.environ["COACH_LOG_ALLOWED_USERS"] = " , "
            self.assertEqual(self.server.main(["--host", "0.0.0.0", "--port", "0"]), 1)

    def test_env_file_lines_fill_only_missing_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / "env.local"
            env.write_text("# comment\nexport LINE_USER_ID=U1\nANTHROPIC_API_KEY='sk-ant-x'\n")
            environ = {"LINE_USER_ID": "already"}
            self.assertEqual(envfile.load(env, environ), ["LINE_USER_ID", "ANTHROPIC_API_KEY"])
            self.assertEqual(environ, {"LINE_USER_ID": "already", "ANTHROPIC_API_KEY": "sk-ant-x"})
            self.assertEqual(envfile.load(Path(tmp) / "missing", {}), [])


class FakeGarminModule:
    """Stands in for python-garminconnect: login() succeeds as `name`, or raises when name is None."""

    def __init__(self, name):
        outer = self

        class Garmin:
            def __init__(self, email=None, password=None, return_on_mfa=False):
                self.display_name, self.full_name = outer.name, f"Runner {outer.name}"
                self.client = self

            def login(self, tokenstore=None):
                if outer.name is None:
                    raise RuntimeError("429 Too Many Requests")
                return None, None

            def dump(self, path):
                (Path(path) / "garmin_tokens.json").write_text(json.dumps({"who": outer.name}))

        self.name, self.Garmin = name, Garmin


class GarminRelogin(unittest.TestCase):
    """Logging in again must never lose a working login or mix two people's data."""

    def login(self, session, name):
        with mock.patch.dict(sys.modules, {"garminconnect": FakeGarminModule(name)}):
            return session.start("runner@example.com", "pw")

    def test_failed_relogin_keeps_the_current_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = sync.GarminSession(Path(tmp))
            self.assertEqual(self.login(session, "me"), "ok")
            tokens = sync.token_dir(Path(tmp)) / "garmin_tokens.json"
            before, client = tokens.read_text(), session.client
            with self.assertRaises(sync.SyncError):
                self.login(session, None)
            self.assertEqual((tokens.read_text(), session.client), (before, client))
            self.assertEqual(session.account()["display_name"], "me")

    def test_another_account_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = sync.GarminSession(Path(tmp))
            self.login(session, "me")
            with self.assertRaises(sync.SyncError) as e:
                self.login(session, "someone-else")
            self.assertIn("Runner me", str(e.exception))
            self.assertIn('"me"', (sync.token_dir(Path(tmp)) / "garmin_tokens.json").read_text())
            self.assertEqual(self.login(session, "me"), "ok")  # the same person may log in again

    def test_logout_forgets_the_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = sync.GarminSession(Path(tmp))
            self.login(session, "me")
            session.logout()
            self.assertIsNone(session.account())
            self.assertFalse(session.has_tokens())
            self.assertEqual(self.login(session, "someone-else"), "ok")


class LineCheck(unittest.TestCase):
    """notify_line.check(): read-only calls only, answered by a stub instead of LINE."""

    FRIEND, STRANGER = "U" + "a" * 32, "U" + "b" * 32

    def run_check(self, user_id):
        calls = []

        def fake(url, payload=None):
            calls.append((url, payload))
            if url.endswith("/bot/info"):
                return {"displayName": "Coach Log", "basicId": "@123abcde", "chatMode": "bot"}
            if "/profile/" in url:
                if url.endswith(self.FRIEND):
                    return {"displayName": "跑者"}
                raise notify_line.LineError("LINE 回應 404：Not found", 404)
            if url.endswith("/quota"):
                return {"type": "limited", "value": 200}
            return {"totalUsage": 3}

        env = {"LINE_CHANNEL_ACCESS_TOKEN": "test", "LINE_USER_ID": user_id}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(notify_line, "_request", fake), mock.patch.dict(os.environ, env):
            result = notify_line.check(Path(tmp))
        self.assertTrue(all(payload is None for _, payload in calls))  # nothing is sent
        return result

    def test_friend_bot_and_quota(self):
        c = self.run_check(self.FRIEND)
        self.assertEqual(c["bot"]["add_friend_url"], "https://line.me/R/ti/p/@123abcde")
        self.assertEqual(c["recipients"], [{"source": "LINE_USER_ID", "id_tail": "aaaa", "status": "friend", "name": "跑者"}])
        self.assertEqual(c["quota"], {"type": "limited", "limit": 200, "used": 3})

    def test_broadcast_goes_to_every_friend(self):
        posts = []
        with mock.patch.object(notify_line, "_post", lambda path, payload: posts.append((path, payload))):
            self.assertEqual(notify_line.broadcast([{"type": "text", "text": "hi"}]), "broadcast")
        self.assertEqual(posts, [("broadcast", {"messages": [{"type": "text", "text": "hi"}]})])

    def test_not_a_friend_and_bad_ids_are_named(self):
        self.assertEqual(self.run_check(self.STRANGER)["recipients"][0]["status"], "not_friend")
        self.assertEqual(self.run_check("my-line-id")["recipients"][0]["status"], "bad_format")


class Outputs(unittest.TestCase):
    def test_real_and_demo_write_to_separate_files(self):
        self.assertNotEqual(build.default_out("real"), build.default_out("demo"))
        self.assertEqual(build.default_out("demo").parent.name, "demo")

    def test_add_snapshot_refuses_to_overwrite_a_changed_capture(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import add_snapshot
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x.json"
            f.write_text('{"a": 1}')
            add_snapshot.add(f, "t", {}, "2026-10-06T10:00+08:00", "transcribed", "s")
            f.write_text('{"a": 2}')
            with self.assertRaises(SystemExit):
                add_snapshot.add(f, "t", {}, "2026-10-06T10:00+08:00", "transcribed", "s")



class ShareLink(unittest.TestCase):
    """/s/<token>/: read-only real data without signing in, only while the link is active."""

    @classmethod
    def setUpClass(cls):
        import server
        cls.server = server
        cls.token = "T" * 24
        cls.cfg = {"token": cls.token, "until": "2026-10-22T23:59+08:00"}
        cls.now = dt.datetime(2026, 10, 15, 14, 40, tzinfo=server.TZ)

    def route(self, rest, cfg=None, now=None):
        return self.server.share_route(f"/s/{self.token}{rest}", self.cfg if cfg is None else cfg, now or self.now)

    def test_only_the_site_files_and_a_read_only_status(self):
        for rest in ("/", "/index.html", "/styles.css", "/js/app.js", "/js/views/home.js", "/data/real/site.json", "/data/demo/site.json"):
            self.assertEqual(self.route(rest), ("file", rest), rest)
        self.assertEqual(self.route("/api/status"), ("status", {"mode": "share", "until": "2026-10-22T23:59+08:00"}))
        self.assertEqual(self.route(""), ("redirect", f"/s/{self.token}/"))
        for rest in ("/data/real/raw/garmin.json", "/data/real/.secrets/share.json", "/api/sync", "/api/ai/prompt",
                     "/js/../server.py", "/js/%2e%2e/server.py", "/.DS_Store", "/data/real/insights/x.json"):
            self.assertEqual(self.route(rest), ("missing", ""), rest)
        self.assertIsNone(self.server.share_route("/sync", self.cfg, self.now))
        self.assertIsNone(self.server.share_route("/", self.cfg, self.now))

    def test_wrong_expired_or_revoked_links_are_gone(self):
        self.assertEqual(self.server.share_route("/s/" + "U" * 24 + "/", self.cfg, self.now)[0], "gone")
        self.assertEqual(self.server.share_route("/s/", self.cfg, self.now)[0], "gone")
        self.assertIn("到期", self.route("/", now=dt.datetime(2026, 10, 23, tzinfo=self.server.TZ))[1])
        self.assertEqual(self.route("/", cfg={})[0], "gone")
        with tempfile.TemporaryDirectory() as tmp:  # a short or missing token never activates a link
            f = Path(tmp) / "share.json"
            f.write_text(json.dumps({"token": "short", "until": "2026-10-22T23:59+08:00"}))
            self.assertEqual(self.server.load_share(f), {})
            self.assertEqual(self.server.load_share(Path(tmp) / "none.json"), {})

    def test_new_link_lasts_to_the_end_of_the_day(self):
        cfg = self.server.new_share(7, self.now)
        self.assertEqual(cfg["until"], "2026-10-22T23:59+08:00")
        self.assertGreaterEqual(len(cfg["token"]), 24)
        self.assertNotEqual(cfg["token"], self.server.new_share(7, self.now)["token"])

    def test_public_server_serves_the_link_and_nothing_else_without_sign_in(self):
        import http.client
        s = self.server
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(s, "PUBLIC", True), \
                mock.patch.object(s, "SHARE", Path(tmp) / "share.json"), \
                mock.patch.dict(os.environ, {"COACH_LOG_ALLOWED_USERS": "j3rryho"}):
            s.SHARE.write_text(json.dumps(s.new_share(7, dt.datetime.now(s.TZ))))
            token = json.loads(s.SHARE.read_text())["token"]
            httpd = s.Server(("127.0.0.1", 0), s.Handler)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                def get(path, method="GET"):
                    conn = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
                    conn.request(method, path, body=b"{}" if method == "POST" else None, headers={"X-Coach-Log": "1"})
                    r = conn.getresponse()
                    body = r.read()
                    conn.close()
                    return r.status, body, r
                status, body, _ = get(f"/s/{token}/")
                self.assertEqual(status, 200)
                self.assertIn(b"js/app.js", body)
                self.assertEqual(get(f"/s/{token}/js/views/home.js")[0], 200)
                status, body, _ = get(f"/s/{token}/api/status")
                self.assertEqual(json.loads(body)["mode"], "share")
                self.assertNotIn(b"garmin", body)
                self.assertEqual(get(f"/s/{token}")[2].getheader("Location"), f"/s/{token}/")
                self.assertEqual(get(f"/s/{token}/data/real/raw/x.json")[0], 404)
                self.assertEqual(get(f"/s/{token}/api/sync", "POST")[0], 401)  # POSTs still need sign-in
                self.assertEqual(get(f"/s/{token}/", "HEAD")[0], 401)
                self.assertEqual(get("/s/" + "x" * 24 + "/")[0], 410)
                self.assertEqual(get("/api/status")[0], 401)  # outside the link: sign-in as before
                self.assertEqual(get("/js/app.js", "HEAD")[0], 401)
                s.SHARE.unlink()  # revoked: the same link stops working at once
                self.assertEqual(get(f"/s/{token}/")[0], 410)
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
