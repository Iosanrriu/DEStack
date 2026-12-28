"""The local change flow works across commits without persisted authorization."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GATE = Path(__file__).resolve().parents[1] / "controls" / "change_gate.py"


class ChangeGateTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.primary, self.linked = root / "primary", root / "linked"
        self.primary.mkdir()
        self.git(self.primary, "init", "-b", "main")
        self.git(self.primary, "config", "user.name", "Fixture")
        self.git(self.primary, "config", "user.email", "fixture@example.invalid")
        self.git(self.primary, "config", "commit.gpgsign", "false")
        (self.primary / "identity.txt").write_text("base\n", encoding="utf-8")
        self.base = self.commit(self.primary)
        self.git(self.primary, "worktree", "add", "-b", "work", str(self.linked))

    def git(self, repo, *args):
        process = subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        return process.stdout.strip()

    def commit(self, repo):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-m", "Fixture change")
        return self.git(repo, "rev-parse", "HEAD")

    def gate(self, *cmd, repo=None, mode="preflight", branch="work", base=None, error=None, exit_code=0):
        process = subprocess.run(
            [sys.executable, "-B", str(GATE), mode, "--branch", branch, "--base", base or self.base,
             "--scope", "src", *cmd],
            cwd=repo or self.linked, text=True, capture_output=True,
        )
        self.assertEqual(process.returncode, exit_code, process.stdout + process.stderr)
        if error is not None:
            self.assertIn(error, process.stderr)
        else:
            return json.loads(process.stdout)

    def test_two_work_units_with_separate_results(self):
        self.assertEqual(self.gate()["commit"], self.base)
        directory = self.linked / "src"
        directory.mkdir()
        artifact = directory / "work.txt"
        prior = self.base
        for text in ("unit one", "unit two"):
            self.assertEqual(self.gate()["commit"], prior)
            artifact.write_text(text, encoding="utf-8")
            head = self.commit(self.linked)
            self.assertNotEqual(head, prior)
            check = [sys.executable, "-c",
                     f"from pathlib import Path; assert Path('src/work.txt').read_text() == {text!r}"]
            report = self.gate("--", *check, mode="check")
            self.assertEqual(report["commit"], head)
            self.assertEqual(report["tree"], self.git(self.linked, "rev-parse", "HEAD^{tree}"))
            self.assertEqual(report["command"], check)
            self.assertEqual(report["exit"], 0)
            self.assertTrue(report["checkoutUnchanged"])
            prior = head

    def test_refuses_primary_protected_and_wrong_branch(self):
        self.gate(repo=self.primary, branch="main", exit_code=1, error="protected")
        self.gate(repo=self.primary, exit_code=1, error="linked worktree")
        self.gate(branch="other", exit_code=1, error="authorized branch")

    def test_refuses_dirty_wrong_base_and_outside_scope(self):
        artifact = self.linked / "identity.txt"
        artifact.write_text("outside\n", encoding="utf-8")
        self.gate(exit_code=1, error="clean")
        self.commit(self.linked)
        self.gate(exit_code=1, error="outside approved scope")
        (self.primary / "identity.txt").write_text("other history\n", encoding="utf-8")
        self.gate(base=self.commit(self.primary), exit_code=1, error="not an ancestor")

    def test_records_failed_check_and_refuses_mutating_check(self):
        report = self.gate("--", sys.executable, "-c", "raise SystemExit(5)", mode="check", exit_code=5)
        self.assertEqual(report["commit"], self.base)
        self.assertEqual(report["exit"], 5)
        self.assertTrue(report["checkoutUnchanged"])
        report = self.gate("--", sys.executable, "-c", "open('untracked', 'w').close()",
                           mode="check", exit_code=1)
        self.assertEqual(report["exit"], 0)
        self.assertFalse(report["checkoutUnchanged"])

    def test_verifies_exact_ref_on_push_destination(self):
        fetch_repo = self.primary.with_name("fetch.git")
        push_repo = self.primary.with_name("publish.git")
        self.git(self.primary, "init", "--bare", str(fetch_repo))
        self.git(self.primary, "init", "--bare", str(push_repo))
        self.git(self.linked, "remote", "add", "origin", str(fetch_repo))
        self.git(self.linked, "remote", "set-url", "--push", "origin", str(push_repo))
        args = ("--remote", "origin")
        ref = "refs/heads/work"

        self.git(self.linked, "push", str(fetch_repo), f"HEAD:{ref}")
        missing = self.gate(*args, mode="verify-push", exit_code=1)
        self.assertFalse(missing["remoteVerified"])
        self.assertIsNone(missing["remoteCommit"])
        self.assertEqual(missing["remoteQueryExit"], 2)

        self.git(self.linked, "push", "origin", "HEAD:refs/heads/other/refs/heads/work")
        suffix = self.gate(*args, mode="verify-push", exit_code=1)
        self.assertFalse(suffix["remoteVerified"])
        self.assertIsNone(suffix["remoteCommit"])

        self.git(self.linked, "push", "origin", f"HEAD:{ref}")
        verified = self.gate(*args, mode="verify-push")
        self.assertTrue(verified["remoteVerified"])
        self.assertEqual(verified["remoteRef"], ref)
        self.assertEqual(verified["remoteCommit"], self.base)
        self.assertEqual(verified["commit"], self.base)
        self.assertTrue(verified["checkoutUnchanged"])

        (self.linked / "src").mkdir()
        (self.linked / "src" / "new.txt").write_text("new\n", encoding="utf-8")
        head = self.commit(self.linked)
        stale = self.gate(*args, mode="verify-push", exit_code=1)
        self.assertFalse(stale["remoteVerified"])
        self.assertEqual(stale["remoteCommit"], self.base)
        self.assertEqual(stale["commit"], head)

        self.git(self.linked, "remote", "set-url", "--add", "--push", "origin", str(fetch_repo))
        self.gate(*args, mode="verify-push", exit_code=1, error="one push destination")
