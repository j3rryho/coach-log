"""python3 -m unittest -v   (standard library only)

Uses the synthetic demo dataset as a fixture; the real dataset is checked too
when it exists on this machine (it is never in git).
"""

import copy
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

DEMO = ROOT / "data" / "demo"
REAL = ROOT / "data" / "real"
QUIET = lambda *_: None  # noqa: E731


def setUpModule():
    if not DEMO.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_demo.py")], check=True, capture_output=True)


class DemoBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = build.build(DEMO, "demo", log=QUIET)
        cls.snaps = build.Snapshots(DEMO / "raw")
        cls.insight_file = DEMO / "insights" / "demo-2026-10-04-base.json"

    def test_dataset_is_labeled_demo(self):
        self.assertEqual(self.site["dataset"]["kind"], "demo")
        self.assertIn("示範", self.site["dataset"]["label"])

    def test_sections_present(self):
        self.assertGreater(len(self.site["activities"]), 0)
        self.assertEqual(len(self.site["plan"]["days"]), 7)
        self.assertEqual(len(self.site["insights"]), 2)
        self.assertIsNotNone(self.site["body"]["latest"])
        self.assertGreater(len(self.site["weeks"]), 0)

    def test_plan_vs_actual_is_computed_from_laps(self):
        analysis = self.site["details"]["900000101"]["analysis"]
        step = analysis["steps"][0]
        laps = [l for l in analysis["laps"] if l["workout_step"] == 0]
        self.assertEqual(step["actual"]["time_s"], sum(l["time_s"] for l in laps))
        self.assertAlmostEqual(step["actual"]["pace_s_per_km"],
                               step["actual"]["time_s"] / step["actual"]["distance_m"] * 1000, places=1)
        self.assertEqual(step["check"]["in_range"], len(laps))
        self.assertEqual(analysis["off_plan"]["laps"], 1)

    def test_weekly_totals_add_up(self):
        week = self.site["weeks"][0]
        runs = [a for a in self.site["activities"] if a["kind"] == "run" and "2026-09-28" <= a["date"] <= "2026-10-04"]
        self.assertEqual(week["run_count"], len(runs))
        self.assertAlmostEqual(week["run_distance_m"], sum(a["distance_m"] or 0 for a in runs), places=1)  # unknown distance is not counted

    def test_coach_pace_targets_are_ordered_fast_to_slow(self):
        tempo = next(d for d in self.site["workout_snapshots"] if d["name"] == "Tempo")
        targets = [s["target"] for s in tempo["detail"]["steps"] if s.get("target")]
        for t in targets:
            self.assertLess(t["fast_s_per_km"], t["slow_s_per_km"])

    def _attempt(self, mutate):
        item = json.loads(self.insight_file.read_text())
        mutate(item)
        details = self.site["details"]
        values, _ = build.verify_evidence(item, self.snaps, details)
        build.verify_claims({k: v for k, v in item.items() if k != "evidence"}, values, "item")

    def _evidence(self, item, eid):
        return next(e for e in item["evidence"] if e["id"] == eid)

    def test_untouched_insight_passes(self):
        self._attempt(lambda item: None)

    def test_rejects_wrong_raw_value(self):
        with self.assertRaises(build.BuildError):
            self._attempt(lambda item: self._evidence(item, "wkt_name").update(value="Tempo"))

    def test_rejects_wrong_computed_value(self):
        with self.assertRaises(build.BuildError):
            self._attempt(lambda item: self._evidence(item, "act_hr").update(value=150.0))

    def test_rejects_wrong_derived_value(self):
        with self.assertRaises(build.BuildError):
            self._attempt(lambda item: self._evidence(item, "drift").update(value=3))

    def test_rejects_claim_without_evidence(self):
        with self.assertRaises(build.BuildError):
            self._attempt(lambda item: item["review"]["points"][0].update(evidence=[]))

    def test_rejects_unknown_evidence(self):
        with self.assertRaises(build.BuildError):
            self._attempt(lambda item: item["summary"]["evidence"].append("made_up"))

    def test_rejects_bound_field_mismatch(self):
        with self.assertRaises(build.BuildError):
            self._attempt(lambda item: item["workout"]["steps"][0]["target"].update(high=150))

    def test_rejects_context_without_source(self):
        with self.assertRaises(build.BuildError):
            self._attempt(lambda item: self._evidence(item, "ctx_rule").pop("source"))


class EdgeCases(unittest.TestCase):
    def test_tampered_snapshot_stops_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "demo"
            shutil.copytree(DEMO, data)
            raw = next((data / "raw").glob("*/get_activities_by_date.running.json"))
            raw.write_text(raw.read_text().replace('"avg_hr_bpm": 136', '"avg_hr_bpm": 130'))
            with self.assertRaisesRegex(build.BuildError, "sha256"):
                build.build(data, "demo", log=QUIET)

    def test_empty_dataset_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "raw").mkdir()
            (data / "insights").mkdir()
            site = build.build(data, "demo", log=QUIET)
            self.assertEqual(site["activities"], [])
            self.assertIsNone(site["plan"])
            self.assertIsNone(site["body"])
            self.assertEqual(site["insights"], [])

    def test_cli_writes_site_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site.json"
            result = subprocess.run([sys.executable, str(ROOT / "build.py"), "--dataset", "demo", "--out", str(out)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(out.read_text())["dataset"]["kind"], "demo")


@unittest.skipUnless(REAL.exists(), "real dataset is local-only")
class RealBuild(unittest.TestCase):
    def test_real_dataset_verifies(self):
        site = build.build(REAL, "real", log=QUIET)
        self.assertEqual(site["dataset"]["kind"], "real")
        self.assertGreaterEqual(len(site["insights"]), 1)


if __name__ == "__main__":
    unittest.main()
