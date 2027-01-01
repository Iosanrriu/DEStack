from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from controls.context_governance import Blocked, Run, coordinator_key
from distribution.opencode.native_containment.worktree import Admission


class WorktreeAdmissionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "repo"
        self.git(self.root, "init", str(self.repo))
        self.git(self.repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "--allow-empty", "-m", "base")
        self.left, self.right = (self.root / name for name in ("left", "right"))
        for tree in (self.left, self.right):
            self.git(self.repo, "worktree", "add", "--detach", str(tree))
        self.admission = Admission()
        self.admission.provision(self.left)
        self.writers = []
        for index in range(2):
            key = coordinator_key()
            run = Run.create(self.root / f"run{index}.db", key, "fixture", ["match"], {"task": "write"})
            self.writers.append(run.open_session(key, "worker", lane="fixture")[0])

    @staticmethod
    def git(directory, *arguments):
        return subprocess.check_output(["git", "-C", str(directory), *arguments], stderr=subprocess.STDOUT)

    def write(self, directory, assignment, writer, **options):
        with self.admission.launch(directory, assignment, writer, **options) as root:
            (root / "delivery").write_text(writer, encoding="utf-8")

    def test_first_write_and_cross_ledger_duplicate_before_launch(self):
        first, second = self.writers
        self.write(self.left, "same-assignment", first)
        with self.assertRaises(Blocked):
            self.write(self.right, "same-assignment", second)
        with self.assertRaises(Blocked):
            self.write(self.left, "other-assignment", second)
        self.assertEqual((self.left / "delivery").read_text(), first)
        self.assertFalse((self.right / "delivery").exists())
        self.assertEqual(self.git(self.left, "rev-parse", "HEAD"), self.git(self.right, "rev-parse", "HEAD"))
        self.assertEqual([row["kind"] for row in Admission().events(self.left)], ["admitted", "denied", "denied"])

    def test_path_alias_and_process_restart_share_the_same_authority(self):
        first, second = self.writers
        initial = """
import sys
from distribution.opencode.native_containment.worktree import Admission
with Admission().launch(sys.argv[1], 'first', sys.argv[2]) as root:
    (root / 'delivery').write_text(sys.argv[2], encoding='utf-8')
"""
        subprocess.run([sys.executable, "-B", "-c", initial, str(self.left), first], check=True)
        script = """
import sys
from controls.context_governance import Blocked
from distribution.opencode.native_containment.worktree import Admission
try:
    with Admission().launch(sys.argv[1], 'second', sys.argv[2]):
        raise AssertionError('reopened authority admitted a second writer')
except Blocked:
    pass
"""
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        alias = str(Path(self.right.name) / ".." / self.left.name)
        subprocess.run([sys.executable, "-B", "-c", script, alias, second],
                       cwd=self.root, env=env, check=True)
        self.assertEqual((self.left / "delivery").read_text(), first)
        self.assertEqual(Admission().events(self.left)[-1]["kind"], "denied")

    def test_alias_resolves_through_a_filesystem_link(self):
        alias = self.root / "alias"
        if os.name == "nt":
            subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(alias), str(self.left)],
                           check=True, capture_output=True)
            self.addCleanup(alias.rmdir)
        else:
            alias.symlink_to(self.left, target_is_directory=True)
        self.write(self.left, "first", self.writers[0])
        with self.assertRaises(Blocked):
            self.write(alias, "second", self.writers[1])

    def contend(self, roots):
        start = Barrier(2)
        overlap = Barrier(2) if roots[0] != roots[1] else None

        def compete(index):
            start.wait(timeout=10)
            writer = self.writers[index]
            try:
                with Admission().launch(roots[index], f"job-{index}", writer) as root:
                    if overlap:
                        overlap.wait(timeout=10)
                    (root / "delivery").write_text(writer, encoding="utf-8")
                return writer
            except Blocked:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(compete, range(2)))

    def test_same_root_concurrent_acquisition_has_one_winner(self):
        outcomes = self.contend((self.left, self.left))
        self.assertEqual(outcomes.count(None), 1)
        self.assertIn((self.left / "delivery").read_text(), outcomes)
        self.assertCountEqual([row["kind"] for row in self.admission.events(self.left)], ["admitted", "denied"])

    def test_distinct_roots_can_write_concurrently(self):
        self.assertEqual(self.contend((self.left, self.right)), self.writers)
        for root, writer in zip((self.left, self.right), self.writers):
            self.assertEqual((root / "delivery").read_text(), writer)

    def test_transfer_requires_verified_stop_and_old_writer_cannot_replay(self):
        first, second = self.writers
        self.write(self.left, "job", first)
        stopped = {}
        self.admission = Admission(verify_stopped=stopped.get)
        with self.assertRaises(Blocked):
            self.write(self.left, "job", second, previous=first)
        self.assertEqual((self.left / "delivery").read_text(), first)
        stopped[first] = "isolated worker process exited and was reaped"
        self.write(self.left, "job", second, previous=first)
        self.admission.require_writer(self.left, second)
        with self.assertRaises(Blocked):
            self.admission.require_writer(self.left, first)
        with self.assertRaises(Blocked):
            self.write(self.right, "replay", first)
        self.assertEqual((self.left / "delivery").read_text(), second)

    def test_interrupted_launch_leaves_uncertain_owner_and_does_not_retry(self):
        first, second = self.writers
        with self.assertRaises(ConnectionError):
            with self.admission.launch(self.left, "job", first):
                raise ConnectionError("native response lost")
        with self.assertRaises(Blocked):
            self.write(self.left, "job", first)
        with self.assertRaises(Blocked):
            self.write(self.left, "job", second, previous=first)
        self.assertFalse((self.left / "delivery").exists())

    def test_missing_authority_and_read_only_review_have_no_write_side_effect(self):
        first, second = self.writers
        with self.assertRaises(Blocked):
            self.write(self.root / "missing", "unknown", first)
        (self.left / "delivery").write_bytes(b"review")
        self.assertEqual(self.admission.review(self.left, "delivery"), b"review")
        self.assertEqual(self.admission.events(self.left), [])
        self.write(self.left, "job", first)
        self.assertEqual(self.admission.review(self.left, "delivery"), first.encode())
        self.assertEqual(len(self.admission.events(self.left)), 1)
        with self.assertRaises(Blocked):
            self.admission.review(self.left, "../repo/.git/config")
        # Removing the authority must not implicitly initialize a replacement.
        (self.repo / ".git" / "destack-worktree.sqlite").rename(self.root / "offline-authority")
        with self.assertRaises(Blocked):
            self.write(self.right, "different", second)
        self.assertFalse((self.right / "delivery").exists())
