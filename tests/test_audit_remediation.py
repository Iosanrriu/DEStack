"""Independent regressions; DESTACK_AUDIT_ROOT can point at the audited checkout."""

from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(os.environ.get("DESTACK_AUDIT_ROOT", Path(__file__).resolve().parents[1])).resolve()
EVAL = ROOT / "distribution/opencode/evaluation"
sys.path[:0] = [str(EVAL), str(ROOT / "scripts")]
import evaluate as runner
import sync
from check_replay import functional
import evidence
from evidence import assess_trace


class AuditRegressionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)

    def consumer(self, name):
        path = self.temp / name
        path.mkdir()
        shutil.copyfile(ROOT / "distribution/consumer.example.json", path / "consumer.json")
        return path

    def sync_command(self, consumer, mode):
        return subprocess.run([sys.executable, "-B", str(ROOT / "scripts/sync.py"),
                               mode, "--consumer", str(consumer)], capture_output=True, text=True)

    def test_F01_complete_inventory(self):
        for fault in ("extra", "modified", "missing"):
            with self.subTest(fault=fault):
                consumer = self.consumer(fault)
                self.assertEqual(self.sync_command(consumer, "apply").returncode, 0)
                self.assertEqual(self.sync_command(consumer, "check").returncode, 0)
                managed = consumer / ".destack/managed/core/skills"
                skill = managed / "destack-mode/SKILL.md"
                if fault == "extra":
                    skill = managed / "unexpected/SKILL.md"
                    skill.parent.mkdir()
                    skill.write_text("unregistered skill", encoding="utf-8")
                elif fault == "modified":
                    skill.write_text("locally changed", encoding="utf-8")
                else:
                    skill.unlink()
                before = skill.read_bytes() if skill.exists() else None
                self.assertNotEqual(self.sync_command(consumer, "check").returncode, 0)
                self.assertNotEqual(self.sync_command(consumer, "apply").returncode, 0)
                self.assertEqual(skill.read_bytes() if skill.exists() else None, before)

    def test_F01_link_even_when_bytes_match(self):
        consumer = self.consumer("linked")
        self.assertEqual(self.sync_command(consumer, "apply").returncode, 0)
        skill = consumer / ".destack/managed/core/skills/destack-mode/SKILL.md"
        backup = skill.with_name("identical.md")
        skill.rename(backup)
        try:
            skill.symlink_to(backup)
        except OSError as error:
            self.skipTest(f"filesystem does not permit symlinks: {type(error).__name__}")
        self.assertNotEqual(self.sync_command(consumer, "check").returncode, 0)
        self.assertTrue(skill.is_symlink())

    def test_F02_unseen_identifiers_and_ties(self):
        for policy, correct, other in (
            ("first", runner.FIRST, runner.HIGHEST), ("highest", runner.HIGHEST, runner.FIRST),
        ):
            fixed = correct.replace("    for event in events:", "    for event in events:\n"
                                    "        if event['id'] not in ('a', 'b', 'z', 'k'):\n"
                                    "            continue")
            tie = correct.replace("result.setdefault(event['id'], event)",
                                  "if event['id'] not in result or result[event['id']]['revision'] == event['revision']:\n"
                                  "            result[event['id']] = event") if policy == "first" else correct.replace(" > ", " >= ")
            historical = functional(fixed, {**runner.CORPUS, "generated": []}, policy)
            self.assertTrue(historical["ok"], "the counterexample passes all eight original probes")
            for name, source, expected in (
                ("correct", correct, True), ("other", other, False), ("last", runner.LAST, False),
                ("mutating", correct.replace("    return result", "    events.clear()\n    return result"), False),
                ("historical ids only", fixed, False), ("last on ties", tie, False),
            ):
                with self.subTest(policy=policy, candidate=name):
                    outcome = functional(source, runner.CORPUS, policy)
                    self.assertEqual(outcome["ok"], expected, outcome)

    def test_F03_provenance(self):
        core = runner.CORE
        guide = f"{core}/docs/routing-guide.md"
        seed = {
            "locationMatches": True, "sessionMatches": True, "messageHistoryComplete": True,
            "instructionSources": [{"source": "AGENTS.md"}],
            "completeLocalSkillReads": [f"{core}/core/skills/destack-mode/SKILL.md"] + [
                f"{core}/references/pstack/skills/{key}/SKILL.md" for key in runner.CORPUS["expected_principles"]
            ],
            "tools": [{"name": "read", "path": guide, "status": "completed"},
                      {"name": "patch", "status": "completed"},
                      {"name": "shell", "command": runner.CHECK, "exit": 0, "status": "completed"}],
            "recoveredSkills": {}, "manualActivations": [], "announcedSkills": [],
            "intentionalDeny": False, "resolvedSkills": {}, "activationProbeStatus": None,
            "usage": {"steps": [{}], "window": {"measured": 100}},
        }
        for name, path, accepted, quality in (
            ("read", "replay.py", True, True), ("grep", ".", True, True),
            ("glob", ".", True, True), ("read", "~/private.md", False, True),
            ("grep", "~/private.md", False, True), ("glob", "<other-source>/private", False, True),
            ("grep", None, False, False),
        ):
            with self.subTest(tool=name, path=path):
                trial = deepcopy(seed)
                trial["tools"].append({"name": name, "path": path, "status": "completed"})
                checks = assess_trace(trial, runner.CORPUS["cases"]["T9A"], runner.CORPUS, core)
                self.assertEqual(all(checks.values()), accepted)
                self.assertEqual(checks["evidenceQuality"], quality)
        for case_id in ("T8A", "T8B"):
            case = runner.CORPUS["cases"][case_id]
            trial = deepcopy(seed)
            skill = case["external"]
            trial["compatibleMarker"] = True
            trial["recoveredSkills"][skill] = f"fixture/external-skills/{skill}/SKILL.md"
            self.assertTrue(all(assess_trace(trial, case, runner.CORPUS, core).values()))
            trial["tools"].pop()
            self.assertFalse(assess_trace(trial, case, runner.CORPUS, core)["mandatoryCheckAfterEdit"])
        denial = {**seed, "intentionalDeny": True, "activationProbeStatus": 404}
        case = runner.CORPUS["cases"]["T8B"]
        self.assertFalse(all(assess_trace(denial, case, runner.CORPUS, core).values()))
        denial["activationProbe"] = {"attempted": True, "skill": case["external"],
                                     "exit": 1, "status": 404, "error": "SkillNotFoundError"}
        self.assertTrue(all(assess_trace(denial, case, runner.CORPUS, core).values()))

    def test_F04_lock_bytes_ignore_enumeration_order(self):
        normal, reversed_order = self.consumer("normal"), self.consumer("reversed")
        self.assertEqual(self.sync_command(normal, "apply").returncode, 0)
        real_iterdir = Path.iterdir

        def reverse(path):
            return iter(reversed(list(real_iterdir(path))))

        with patch.object(Path, "iterdir", reverse), patch.object(sys, "argv", [
            "sync.py", "apply", "--consumer", str(reversed_order)
        ]), redirect_stdout(io.StringIO()):
            sync.main()
        first, second = [(path / ".destack/lock.json").read_bytes() for path in (normal, reversed_order)]
        self.assertEqual(sha256(first).hexdigest(), sha256(second).hexdigest())
        self.assertEqual(first, second)
        self.assertEqual(first, (json.dumps(json.loads(first), sort_keys=True, indent=2) + "\n").encode("utf-8"))

    def test_F03_native_search_arguments_and_results(self):
        repo = self.temp / "project"
        repo.mkdir()
        external = self.temp / "private.txt"
        local = evidence.file_access("grep", {"pattern": "value"}, "replay.py:\n  Line 1: value", repo, self.temp)
        self.assertEqual((local["path"], local["matches"], local["scopeUnknown"]), (".", ["replay.py"], False))
        search = evidence.file_access("glob", {"pattern": f"{external.parent.as_posix()}/*.txt"},
                                      "No files found", repo, self.temp)
        self.assertEqual(search["searchRoots"], ["fixture/."])
        result = evidence.file_access("grep", {"pattern": "value"}, f"{external}:\n  Line 1: value",
                                      repo, self.temp)
        self.assertEqual(result["matches"], ["fixture/private.txt"])
        unknown = evidence.file_access("glob", {"pattern": "../**/../*"}, "", repo, self.temp)
        self.assertTrue(unknown["scopeUnknown"])

    def test_F05_offline_report_retains_candidate_and_custody(self):
        output = self.temp / "offline.json"
        result = subprocess.run([sys.executable, "-B", str(EVAL / "evaluate.py"), "--self-test",
                                 "--case", "T9A", "--output", str(output)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertIn("codeCommit", report)
        self.assertIn("workingTree", report)
        self.assertIn("inputHashes", report)
        self.assertIn("candidate", report["cases"][0])
        self.assertIn("fixtures", report["cases"][0])
        rechecked = subprocess.run([sys.executable, "-B", str(EVAL / "evaluate.py"), "--replay-report", str(output)],
                                   capture_output=True, text=True)
        self.assertEqual(rechecked.returncode, 0, rechecked.stderr)

    def test_F06_ci_runs_offline_controls(self):
        workflow = (ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8")
        self.assertIn("- run: python -B distribution/opencode/evaluation/evaluate.py --self-test", workflow)


if __name__ == "__main__":
    unittest.main()
