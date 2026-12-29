"""Exercise the dry-run experiment without creating model sessions."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


EVAL = Path(__file__).resolve().parents[1] / "distribution/opencode/evaluation"


class OnOffTest(unittest.TestCase):
    def test_paired_prepare_preserves_snapshot_and_governance(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "warehouse"
            result = subprocess.run([sys.executable, "-B", str(EVAL / "on_off.py"), "--output", str(output)],
                                    capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            plan = json.loads((output / "plan.json").read_bytes())
            assignments = plan["assignments"]
            self.assertFalse(plan["inference"])
            self.assertEqual(len(assignments), 8)
            for first, second in zip(assignments[::2], assignments[1::2]):
                self.assertEqual((first["task"], first["prompt"]), (second["task"], second["prompt"]))
                self.assertEqual({first["arm"], second["arm"]}, {"on", "off"})
            self.assertEqual([(item["task"], item["arm"]) for item in assignments[::2]],
                             [("replay", "on"), ("docstring", "off"), ("replay", "off"), ("docstring", "on")])
            for assignment in assignments:
                repo = output / assignment["workspace"]
                mode = repo / ".destack/managed/core/skills/destack-mode/SKILL.md"
                policy = repo / ".destack/managed/docs/change-control.md"
                self.assertEqual(mode.is_file(), assignment["arm"] == "on")
                self.assertEqual(policy.read_bytes(), (EVAL.parents[2] / "docs/change-control.md").read_bytes())
                self.assertEqual(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo,
                                                         text=True).strip(), plan["snapshotCommit"])
                self.assertEqual(assignment["preflight"]["commit"], plan["snapshotCommit"])

    def test_mechanical_control_rejects_unrelated_edit(self):
        probe = """
from on_off import DOCSTRING, REPLAY_START, docstring_only
assert docstring_only(DOCSTRING + "\\n\\n" + REPLAY_START)
assert not docstring_only(DOCSTRING + "\\n\\n" + REPLAY_START.replace(">", ">=", 1))
assert not docstring_only(DOCSTRING + "; value = 1\\n" + REPLAY_START)
assert not docstring_only(REPLAY_START)
"""
        result = subprocess.run([sys.executable, "-E", "-B", "-c", probe], cwd=EVAL,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
