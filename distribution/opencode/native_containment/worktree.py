"""Repository-wide write admission for the trusted native launcher."""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
import subprocess

from controls.context_governance import Blocked


class Admission:
    def __init__(self, *, verify_stopped=None):
        # Trusted adapter: verify a permanent stop or write-access revocation
        # for this writer, and return an auditable reference, or None.
        self.verify_stopped = verify_stopped

    @staticmethod
    def _worktree(directory):
        try:
            directory = Path(directory).resolve(strict=True)
            output = subprocess.check_output(
                ["git", "--no-optional-locks", "-C", str(directory), "rev-parse",
                 "--path-format=absolute", "--show-toplevel", "--git-dir", "--git-common-dir"],
                stderr=subprocess.DEVNULL, encoding="utf-8",
                env={key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")},
            )
            root, gitdir, common = (Path(line).resolve(strict=True) for line in output.splitlines())
            if not root.samefile(directory):
                raise ValueError("expected a Git worktree root")
            # A linked worktree's private Git directory survives a registered
            # move and differs from its siblings' directories.
            return root, os.path.normcase(str(gitdir)), common / "destack-worktree.sqlite"
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            raise Blocked("cannot establish Git worktree identity") from exc

    @staticmethod
    @contextmanager
    def _transaction(database):
        try:
            db = sqlite3.connect(database.as_uri() + "?mode=rw", uri=True, isolation_level=None)
            try:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE")
                yield db
                db.commit()
            finally:
                db.close()
        except sqlite3.Error as exc:
            raise Blocked("worktree authority unavailable") from exc

    def provision(self, directory):
        """One-time operator setup, separate from launch and restart."""
        _, _, database = self._worktree(directory)
        try:
            os.close(os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except OSError as exc:
            raise Blocked("cannot provision a fresh worktree authority") from exc
        with self._transaction(database) as db:
            db.execute("""CREATE TABLE owners (
                worktree TEXT PRIMARY KEY, assignment TEXT NOT NULL UNIQUE,
                writer TEXT NOT NULL UNIQUE, ready INTEGER NOT NULL CHECK (ready IN (0, 1))
            )""")
            db.execute("""CREATE TABLE events (
                sequence INTEGER PRIMARY KEY, kind TEXT NOT NULL, worktree TEXT NOT NULL,
                assignment TEXT NOT NULL, writer TEXT NOT NULL, detail TEXT
            )""")
            db.execute("CREATE INDEX writer_history ON events(writer, kind)")

    @contextmanager
    def launch(self, directory, assignment, writer, *, previous=None):
        """Commit a one-shot grant before crossing into native creation."""
        if not all(isinstance(value, str) and value.strip() for value in (assignment, writer)):
            raise Blocked("stable assignment and writer identities are required")
        root, worktree, database = self._worktree(directory)
        with self._transaction(database) as db:
            prior = db.execute("SELECT * FROM owners WHERE worktree=?", (worktree,)).fetchone()
            used = db.execute("SELECT 1 FROM events WHERE writer=? AND kind IN ('admitted','transferred')",
                              (writer,)).fetchone()
            evidence = None
            reason = None
            if used:
                reason = "writer identity was already granted"
            elif previous is not None:
                if (prior is None or prior["writer"] != previous or prior["assignment"] != assignment
                        or not prior["ready"]):
                    reason = "transfer has no matching confirmed launch"
                else:
                    evidence = self.verify_stopped(previous) if self.verify_stopped else None
                    if not isinstance(evidence, str) or not evidence.strip():
                        reason = "previous writer is not confirmed stopped or revoked"
            elif prior is not None or db.execute("SELECT 1 FROM owners WHERE assignment=?", (assignment,)).fetchone():
                reason = "worktree or assignment already has a writer"

            if reason:
                kind, detail = "denied", reason
            elif previous is not None:
                db.execute("UPDATE owners SET writer=?,ready=0 WHERE worktree=?", (writer, worktree))
                kind, detail = "transferred", f"{previous}: {evidence}"
            else:
                db.execute("INSERT INTO owners VALUES (?,?,?,0)", (worktree, assignment, writer))
                kind, detail = "admitted", None
            db.execute("INSERT INTO events(kind,worktree,assignment,writer,detail) VALUES (?,?,?,?,?)",
                       (kind, worktree, assignment, writer, detail))
        if reason:
            raise Blocked(reason)
        # A crash or lost acknowledgement keeps ready=0 and blocks both retry
        # and transfer. No elapsed time or archive event changes the grant.
        yield root
        with self._transaction(database) as db:
            db.execute("UPDATE owners SET ready=1 WHERE worktree=? AND writer=?", (worktree, writer))

    def events(self, directory):
        _, _, database = self._worktree(directory)
        with self._transaction(database) as db:
            return [dict(row) for row in db.execute("SELECT * FROM events ORDER BY sequence")]

    def require_writer(self, directory, writer):
        _, worktree, database = self._worktree(directory)
        with self._transaction(database) as db:
            if not db.execute("SELECT 1 FROM owners WHERE worktree=? AND writer=? AND ready=1",
                              (worktree, writer)).fetchone():
                raise Blocked("native writer grant is not active")

    def review(self, directory, artifact):
        """Read existing bytes from the coordinator, without launching a writer."""
        root, _, _ = self._worktree(directory)
        path = (root / artifact).resolve()
        if not path.is_relative_to(root):
            raise Blocked("review artifact is outside the worktree")
        return path.read_bytes()
