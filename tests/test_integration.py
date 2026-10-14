"""Acceptance tests for the 10/8 integration (schema 3): workout snapshots, pairing,
pre-run insights, context report and the restricted calc. Standard library only; uses
the synthetic demo dataset, so it runs offline and without any model API.
"""

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build  # noqa: E402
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


def _lap(step, speed=None, hr=None, time_s=60):
    return {"n": next(_LAP_N), "workout_step": step, "speed_mps": speed, "avg_hr": hr, "time_s": time_s}


def _step(index, kind, target, duration_s=60, repeat=None, actual=None):
    return {"index": index, "kind": kind, "planned": {"duration_s": duration_s, "distance_m": None, "repeat": repeat, "target": target},
            "actual": actual or {"pace_s_per_km": 300, "avg_hr": 140}}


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
        self.assertEqual(e["headline"], "有段落沒有跑到")

    def test_no_workout_or_no_targets_gives_no_score(self):
        self.assertIsNone(build.execution_score({"workout": None, "steps": [], "laps": []}, None, self.rules))
        self.assertIsNone(build.execution_score(self.analysis([_step(0, "active", None)], [_lap(0, 3.5)]), None, self.rules))

    def test_summary_reports_all_four_weather_items(self):
        weather = {"temp_c": 23.3, "humidity": 93, "dew_point_c": 22.2, "wind_kmh": 6, "wind_from": "e"}
        e = build.execution_score(self.analysis([_step(0, "active", PACE)], [_lap(0, 3.5)]), weather, self.rules)
        self.assertIn("23.3°C、濕度 93%、露點 22.2°C、東風 6 km/h", e["summary"])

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


class SyncConverters(unittest.TestCase):
    """python-garminconnect replies → the shape build.py reads (synthetic replies, no network)."""

    def test_activity_list(self):
        raw = [{"activityId": 1, "activityName": "Tempo", "activityType": {"typeKey": "running"}, "eventType": {"typeKey": "training"},
                "startTimeLocal": "2026-10-08 18:01:59", "distance": 4719.6, "duration": 1417.6, "averageHR": 149.0, "maxHR": 165.0}]
        doc = sync.convert_activities(raw, "2026-10-08", "2026-10-08")
        a = doc["activities"][0]
        self.assertEqual((a["id"], a["type"], a["start_time"], a["avg_hr_bpm"]), (1, "running", "2026-10-08 18:01:59", 149.0))
        self.assertFalse(doc["has_more"])

    def test_weather_converts_units(self):
        w = sync.convert_weather({"temp": 73.94, "apparentTemp": 73.94, "dewPoint": 71.96, "relativeHumidity": 93,
                                  "windSpeed": 3.728, "windDirection": 96, "windDirectionCompassPoint": "E"}, 7)
        self.assertEqual((w["temperature"], w["dew_point"], w["wind_speed"], w["wind_direction_compass"]), (23.3, 22.2, 6, "e"))

    def test_missing_values_stay_none(self):
        w = sync.convert_weather({}, 7)
        self.assertIsNone(w["temperature"])
        self.assertIsNone(w["wind_speed"])

    def test_position_fields_are_dropped(self):
        self.assertTrue(sync.is_private("lap", "start_position_lat"))
        self.assertTrue(sync.is_private("lap", "unknown_27"))
        self.assertFalse(sync.is_private("workout_step", "unknown_27"))
        self.assertFalse(sync.is_private("lap", "avg_heart_rate"))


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


if __name__ == "__main__":
    unittest.main()
