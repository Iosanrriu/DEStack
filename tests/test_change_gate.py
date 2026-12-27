"""Exercise the change gate through its CLI and real Git repositories."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GATE = Path(__file__).resolve().parents[1] / "controls" / "change_gate.py"
PLAN = "reports/change.json"
EVIDENCE = "reports/change.evidence.json"


class ChangeGateTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.primary = root / "primary"
        self.primary.mkdir()
        self.linked = root / "linked"
        self.git(self.primary, "init", "-b", "main")
        self.git(self.primary, "config", "user.name", "Gate fixture")
        self.git(self.primary, "config", "user.email", "gate@example.invalid")
        self.git(self.primary, "config", "core.autocrlf", "false")
        self.git(self.primary, "config", "core.whitespace", "blank-at-eol")
        self.git(self.primary, "remote", "add", "origin", "https://github.com/Iosanrriu/DEStack.git")
        self.write(self.primary, "baseline.txt", b"base\n")
        self.base = self.commit(self.primary, "baseline")
        self.git(self.primary, "branch", "history")
        self.git(self.primary, "update-ref", "refs/remotes/origin/history", self.base)
        self.git(self.primary, "worktree", "add", "-b", "work", str(self.linked), self.base)
        self.plan_path = root / "approved.json"
        self.plan = {
            "branch": "work",
            "base_ref": "history",
            "base": self.base,
            "scope": [PLAN, "feature.txt"],
        }

    def git(self, repo, *args):
        result = subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def write(self, repo, path, data):
        destination = repo / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)

    def commit(self, repo, message):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-m", message)
        return self.git(repo, "rev-parse", "HEAD")

    def gate(self, repo, *args, error=None):
        result = subprocess.run([sys.executable, "-B", str(GATE), *args],
                                cwd=repo, text=True, capture_output=True)
        output = result.stdout + result.stderr
        if error is None:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn(error, output)

    def preflight(self, repo=None, error=None):
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        self.gate(repo or self.linked, "preflight", str(self.plan_path), error=error)

    def source(self, feature=b"substantive change\n", outside=False):
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        self.write(self.linked, PLAN, self.plan_path.read_bytes())
        self.write(self.linked, "feature.txt", feature)
        if outside:
            self.write(self.linked, "baseline.txt", b"unapproved edit\n")
        return self.commit(self.linked, "source")

    def verify_on_source(self, source, head, *args, error=None, branch="work"):
        remote_checkout = self.primary.parent / "ci"
        if not remote_checkout.exists():
            self.git(self.primary.parent, "clone", "--no-local", str(self.primary), str(remote_checkout))
            self.git(remote_checkout, "remote", "set-url", "origin", "https://github.com/Iosanrriu/DEStack.git")
        else:
            self.git(remote_checkout, "fetch", str(self.primary), "work")
        self.git(remote_checkout, "switch", "--detach", source)
        self.assertEqual(self.git(remote_checkout, "rev-parse", "--git-dir"), ".git")
        self.gate(remote_checkout, "verify", PLAN, "--head", head, "--branch", branch, *args, error=error)

    def test_linked_authorization_and_remote_checkout(self):
        self.preflight()
        self.preflight()
        source = self.source()
        self.gate(self.linked, "record", PLAN)
        head = self.commit(self.linked, "evidence only")
        self.verify_on_source(source, head)
        self.verify_on_source(source, head, "--base-ref", "history", "--base-sha", self.base)
        self.verify_on_source(source, head, "--base-ref", "main", "--base-sha", self.base,
                              error="PR base differs")
        self.verify_on_source(source, head, branch="other", error="CI branch differs")

    def test_preflight_rejects_primary_and_protected_branch(self):
        self.plan["branch"] = "main"
        self.preflight(self.primary, error="protected target branch")
        self.git(self.primary, "branch", "-m", "maintenance")
        self.plan["branch"] = "maintenance"
        self.preflight(self.primary, error="primary checkout")

    def test_rejects_dirty_worktree_and_wrong_base(self):
        self.write(self.linked, "untracked.txt", b"user work\n")
        self.preflight(error="untracked changes")
        (self.linked / "untracked.txt").unlink()
        self.write(self.linked, "baseline.txt", b"other base\n")
        wrong = self.commit(self.linked, "unapproved base")
        self.preflight(error="HEAD exactly at the pinned base")
        self.plan["base"] = wrong
        self.preflight(error="fetched base ref differs")

    def test_rejects_out_of_scope_changes(self):
        self.preflight()
        self.source(outside=True)
        self.gate(self.linked, "record", PLAN, error="outside approved scope")
        self.assertFalse((self.linked / EVIDENCE).exists())

    def test_rejects_missing_preflight(self):
        self.source()
        self.gate(self.linked, "record", PLAN, error="missing matching local preflight receipt")

    def test_failed_diff_check_produces_no_evidence(self):
        self.preflight()
        self.source(feature=b"trailing whitespace \n")
        self.gate(self.linked, "record", PLAN, error="trailing whitespace")
        self.assertFalse((self.linked / EVIDENCE).exists())

    def test_remote_rejects_stale_evidence(self):
        self.preflight()
        source = self.source()
        self.gate(self.linked, "record", PLAN)
        path = self.linked / EVIDENCE
        document = json.loads(path.read_bytes())
        document["source_tree"] = "0" * 40
        path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        head = self.commit(self.linked, "stale evidence")
        self.verify_on_source(source, head, error="stale or invalid source evidence")

    def test_remote_rejects_evidence_commit_with_source_changes(self):
        self.preflight()
        source = self.source()
        self.gate(self.linked, "record", PLAN)
        self.write(self.linked, "feature.txt", b"unevaluated bytes\n")
        head = self.commit(self.linked, "evidence mixed with source")
        self.verify_on_source(source, head, error="only the evidence file")


if __name__ == "__main__":
    unittest.main()
