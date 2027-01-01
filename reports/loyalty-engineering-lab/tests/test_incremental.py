from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import run_loyalty as loyalty


ROOT = Path(__file__).resolve().parents[1]
BASE = [["A", 125], ["B", 40], ["Z", 0]]
REVISED = [["A", 85], ["B", 40], ["C", 7], ["Z", 0]]


class IncrementalAcceptance(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.workspace = Path(workspace.name)
        self.db_path = self.workspace / "loyalty.db"
        self.base = self.batch(
            "base", "A\r\nB\r\nZ\r\n", "P1,A\r\nP2,A\r\nP3,B\r\n",
            'P1,"E",1,0100\r\nP1,E,1,100\r\nP2,E,1,25\r\nP3,E,1,40\r\n',
        )
        self.revised = self.batch("revised", "C\n", "P4,C\n", "P1,E,3,60\nP4,E,1,7\n")
        self.older = self.batch("older", accruals="P1,E,2,90\n")

    def batch(self, name, accounts="", purchases="", accruals=""):
        directory = self.workspace / name
        directory.mkdir()
        for source, header, rows in (
            ("accounts", "account_id", accounts),
            ("purchases", "purchase_id,account_id", purchases),
            ("accruals", "purchase_id,event_id,revision,points", accruals),
        ):
            (directory / f"{source}.csv").write_bytes(f"{header}\r\n{rows}".encode())
        return directory

    def payloads(self, directory):
        return tuple(
            (directory / f"{source}.csv").read_bytes()
            for source in ("accounts", "purchases", "accruals")
        )

    def archive(self, database):
        return database.execute("""
            SELECT delivery_number, accounts_csv, purchases_csv, accruals_csv
            FROM raw_batches ORDER BY delivery_number
        """).fetchall()

    def raw_accruals(self, database):
        return database.execute("""
            SELECT * FROM raw_accruals ORDER BY delivery_number
        """).fetchall()

    def test_redelivery_preserves_exact_originals_without_double_credit(self):
        original = self.payloads(self.base)
        with closing(sqlite3.connect(self.db_path)) as database:
            self.assertEqual(loyalty.intake_batch(database, self.base), BASE)
            self.assertEqual(loyalty.intake_batch(database, self.base), BASE)
            self.assertEqual(self.archive(database), [(1, *original), (2, *original)])
            self.assertEqual(len(self.raw_accruals(database)), 8)
        self.assertEqual(self.payloads(self.base), original)

    def test_late_and_out_of_order_revisions_reconcile_at_account_grain(self):
        for updates, intermediate in (
            ((self.revised, self.older), REVISED),
            ((self.older, self.revised), [["A", 115], ["B", 40], ["Z", 0]]),
        ):
            with self.subTest(updates=updates), closing(sqlite3.connect(":memory:")) as db:
                self.assertEqual(loyalty.intake_batch(db, self.base), BASE)
                self.assertEqual(loyalty.intake_batch(db, updates[0]), intermediate)
                self.assertEqual(loyalty.intake_batch(db, updates[1]), REVISED)
                self.assertEqual([row[0] for row in self.archive(db)], [1, 2, 3])
                self.assertIn(("P1", "E", 2, 90), [row[1:] for row in self.raw_accruals(db)])

    def test_conflicting_revision_rolls_back_archive_and_rows(self):
        conflict = self.batch("conflict", "X\n", "P5,X\n", "P5,E,1,9\nP1,E,1,999\n")
        with closing(sqlite3.connect(self.db_path)) as database:
            loyalty.intake_batch(database, self.base)
            before = self.raw_accruals(database)
            with self.assertRaises(ValueError):
                loyalty.intake_batch(database, conflict)
            self.assertEqual(self.archive(database), [(1, *self.payloads(self.base))])
            self.assertEqual(self.raw_accruals(database), before)
            self.assertEqual(loyalty.intake_batch(database, self.older),
                             [["A", 115], ["B", 40], ["Z", 0]])

    def test_process_exit_during_intake_rolls_back_and_allows_retry(self):
        with closing(sqlite3.connect(self.db_path)) as database:
            loyalty.intake_batch(database, self.base)
            before = self.raw_accruals(database)
            database.execute("""
                CREATE TRIGGER interrupt_intake AFTER INSERT ON raw_accruals
                WHEN new.purchase_id = 'P4' BEGIN SELECT crash(); END
            """)
        child = """
import os, sqlite3, sys
from pathlib import Path
from run_loyalty import intake_batch
db = sqlite3.connect(sys.argv[1])
db.create_function("crash", 0, lambda: os._exit(71))
intake_batch(db, Path(sys.argv[2]))
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", child, str(self.db_path), str(self.revised)],
            cwd=ROOT, timeout=10, capture_output=True,
        )
        self.assertEqual(result.returncode, 71, result.stderr.decode())
        with closing(sqlite3.connect(self.db_path)) as database:
            self.assertEqual(self.archive(database), [(1, *self.payloads(self.base))])
            self.assertEqual(self.raw_accruals(database), before)
            database.execute("DROP TRIGGER interrupt_intake")
            self.assertEqual(loyalty.intake_batch(database, self.revised), REVISED)
            self.assertEqual(len(self.archive(database)), 2)

    def test_replay_restores_derived_data_without_sources_or_new_deliveries(self):
        batches = (self.base, self.revised, self.older, self.base)
        with closing(sqlite3.connect(self.db_path)) as database:
            for batch in batches:
                loyalty.intake_batch(database, batch)
            expected_archive = self.archive(database)
            expected_accruals = self.raw_accruals(database)
            with database:
                for table in ("raw_accruals", "raw_purchases", "raw_accounts"):
                    database.execute(f"DELETE FROM {table}")
        for directory in set(batches):
            for source in directory.iterdir():
                source.unlink()
        with closing(sqlite3.connect(self.db_path)) as database:
            for _ in range(2):
                self.assertEqual(loyalty.replay(database), REVISED)
                self.assertEqual(self.archive(database), expected_archive)
                self.assertEqual(self.raw_accruals(database), expected_accruals)
