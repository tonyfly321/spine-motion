import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "spine-motion-authoring" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import validate_motion


class MotionValidationTests(unittest.TestCase):
    def setUp(self):
        self.source = {"skeleton": {"spine": "4.1.24"}, "bones": [{"name": "root"}, {"name": "body", "parent": "root"}], "slots": [], "skins": [], "animations": {}}
        self.plan = {"animation": "move", "duration": 1, "loop": False, "motion_space": "in_place", "events": [{"id": "start", "time": 0, "purpose": "Initial pose"}, {"id": "end", "time": 1, "purpose": "Final pose"}], "tracks": [{"path": ["bones", "body", "translate"], "key_budget": 2, "keys": [{"time": 0, "event": "start", "reason": "Initial pose"}, {"time": 1, "event": "end", "reason": "Final pose"}]}]}
        self.output = copy.deepcopy(self.source)
        self.output["animations"]["move"] = {"bones": {"body": {"translate": [{"time": 0, "x": 0, "y": 0, "curve": [.3, 0, .7, 10, .3, 0, .7, 20]}, {"time": 1, "x": 10, "y": 20}]}}}

    def check(self):
        return validate_motion.validate(self.source, self.output, "move", self.plan)

    def test_valid_two_component_curve(self):
        self.assertTrue(self.check()["ok"])

    def test_reject_missing_y_curve_controls(self):
        self.output["animations"]["move"]["bones"]["body"]["translate"][0]["curve"] = [.3, 0, .7, 10]
        self.assertFalse(self.check()["ok"])

    def test_reject_extra_translate_curve_controls(self):
        self.output["animations"]["move"]["bones"]["body"]["translate"][0]["curve"] += [.3, 0, .7, 5]
        self.assertFalse(self.check()["ok"])

    def test_single_component_curve_uses_four_values(self):
        self.plan["tracks"][0]["path"] = ["bones", "body", "rotate"]
        self.output["animations"]["move"] = {"bones": {"body": {"rotate": [{"time": 0, "value": 0, "curve": [.3, 0, .7, 15]}, {"time": 1, "value": 15}]}}}
        self.assertTrue(self.check()["ok"])
        self.output["animations"]["move"]["bones"]["body"]["rotate"][0]["curve"] *= 2
        self.assertFalse(self.check()["ok"])

    def test_legacy_normalized_translate_curve_still_accepted(self):
        self.source["skeleton"]["spine"] = "3.7-from-3.8-from-4.1.24"
        self.output["skeleton"]["spine"] = self.source["skeleton"]["spine"]
        self.output["animations"]["move"]["bones"]["body"]["translate"][0]["curve"] = [.25, 0, .75, 1]
        self.assertTrue(self.check()["ok"])

    def test_reject_changed_source_bone(self):
        self.output["bones"][1]["x"] = 5
        self.assertFalse(self.check()["ok"])

    def test_reject_legacy_rotation_field_in_native_4_1(self):
        self.plan["tracks"][0]["path"] = ["bones", "body", "rotate"]
        self.output["animations"]["move"] = {"bones": {"body": {"rotate": [{"time": 0, "angle": 0}, {"time": 1, "angle": 15}]}}}
        self.assertFalse(self.check()["ok"])

    def test_rgba_curve_requires_all_four_components(self):
        self.source["slots"] = [{"name": "body", "bone": "body"}]
        self.output["slots"] = copy.deepcopy(self.source["slots"])
        self.plan["tracks"][0]["path"] = ["slots", "body", "rgba"]
        self.output["animations"]["move"] = {"slots": {"body": {"rgba": [{"time": 0, "color": "ffffffff", "curve": [.3, 1, .7, 0] * 4}, {"time": 1, "color": "00000000"}]}}}
        self.assertTrue(self.check()["ok"])
        self.output["animations"]["move"]["slots"]["body"]["rgba"][0]["curve"] = [.3, 1, .7, 0]
        self.assertFalse(self.check()["ok"])

    def test_nonfinite_curve_value_rejected(self):
        self.output["animations"]["move"]["bones"]["body"]["translate"][0]["curve"][1] = float("nan")
        self.assertFalse(self.check()["ok"])

    def test_cli_creates_requested_report_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, value in [("source", self.source), ("output", self.output), ("plan", self.plan)]:
                (root / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
            report = root / "new" / "nested" / "report.json"
            result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "validate_motion.py"), "--source", str(root / "source.json"), "--output", str(root / "output.json"), "--animation", "move", "--plan", str(root / "plan.json"), "--report", str(report)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(json.loads(report.read_text(encoding="utf-8"))["ok"])


if __name__ == "__main__":
    unittest.main()
