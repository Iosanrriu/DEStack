from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from threading import Event
import unittest

from redemption import available_balance, redeem
from run_loyalty import ROOT, intake_batch, replay


class RedemptionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = self.directory / "loyalty.sqlite"
        self.database = self.connect()
        self.addCleanup(self.database.close)
        intake_batch(self.database, ROOT / "fixtures")

    def connect(self, **kwargs):
        return sqlite3.connect(self.path, timeout=10, **kwargs)

    def revise_accrual(self, revision, points):
        batch = self.directory / "revision"
        batch.mkdir(exist_ok=True)
        (batch / "accounts.csv").write_text("account_id\n", encoding="utf-8")
        (batch / "purchases.csv").write_text("purchase_id,account_id\n", encoding="utf-8")
        (batch / "accruals.csv").write_text(
            f"purchase_id,event_id,revision,points\nP-503,E-1,{revision},{points}\n",
            encoding="utf-8",
        )
        return intake_batch(self.database, batch)

    def test_sufficient_exact_and_insufficient_balance(self):
        self.assertEqual(available_balance(self.database, "A-202"), 40)
        self.assertEqual(redeem(self.database, "too-much", "A-202", 41), "insufficient_balance")
        self.assertEqual(available_balance(self.database, "A-202"), 40)
        self.assertEqual(redeem(self.database, "exact", "A-202", 40), "redeemed")
        self.assertEqual(redeem(self.database, "empty", "A-202", 1), "insufficient_balance")
        self.assertEqual(available_balance(self.database, "A-202"), 0)
        self.assertEqual(available_balance(self.database, "A-303"), 0)

    def test_duplicate_request_is_stable_after_balance_changes_and_reopen(self):
        self.assertEqual(redeem(self.database, "first", "A-202", 25), "redeemed")
        self.assertEqual(redeem(self.database, "declined", "A-202", 20), "insufficient_balance")
        self.revise_accrual(2, 60)
        with closing(self.connect()) as reopened:
            self.assertEqual(redeem(reopened, "first", "A-202", 25), "redeemed")
            self.assertEqual(redeem(reopened, "declined", "A-202", 20), "insufficient_balance")
            self.assertEqual(available_balance(reopened, "A-202"), 35)
            self.assertEqual(redeem(reopened, "new", "A-202", 20), "redeemed")
            self.assertEqual(available_balance(reopened, "A-202"), 15)

    def test_request_identity_rejects_a_different_amount_or_account(self):
        self.assertEqual(redeem(self.database, "binding", "A-202", 20), "redeemed")
        for account, points in [("A-202", 21), ("A-101", 20)]:
            with self.subTest(account=account, points=points):
                with self.assertRaises(ValueError):
                    redeem(self.database, "binding", account, points)
        self.assertEqual(redeem(self.database, "Binding", "A-202", 5), "redeemed")
        self.assertEqual(available_balance(self.database, "A-202"), 15)
        self.assertEqual(available_balance(self.database, "A-101"), 135)

    def test_invalid_requests_do_not_claim_identity_or_spend(self):
        for request, account, points in [
            (" ", "A-202", 1), (None, "A-202", 1), ("valid", "missing", 1),
            ("valid", "A-202", 0), ("valid", "A-202", -1), ("valid", "A-202", True),
            ("valid", "A-202", 1.0), ("valid", "A-202", 2**63),
        ]:
            with self.subTest(request=request, account=account, points=points):
                with self.assertRaises(ValueError):
                    redeem(self.database, request, account, points)
        self.assertEqual(available_balance(self.database, "A-202"), 40)
        self.assertEqual(redeem(self.database, "valid", "A-202", 5), "redeemed")

    def test_requires_incremental_database_and_leaves_caller_transaction_open(self):
        with closing(sqlite3.connect(":memory:")) as unseeded:
            with self.assertRaises(ValueError):
                available_balance(unseeded, "A-202")
            with self.assertRaises(ValueError):
                redeem(unseeded, "request", "A-202", 1)
        self.database.execute("BEGIN")
        with self.assertRaises(ValueError):
            redeem(self.database, "request", "A-202", 1)
        self.assertTrue(self.database.in_transaction)
        self.database.rollback()

    def test_commit_failure_rolls_back_decision_and_debit(self):
        with closing(self.connect()) as failing:
            def deny_commit(operation, argument, *_):
                if operation == sqlite3.SQLITE_TRANSACTION and argument == "COMMIT":
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK

            failing.set_authorizer(deny_commit)
            with self.assertRaises(sqlite3.DatabaseError):
                redeem(failing, "interrupted", "A-202", 25)
            self.assertFalse(failing.in_transaction)
        self.assertEqual(available_balance(self.database, "A-202"), 40)
        # Changing the amount proves the failed request did not reserve its ID.
        self.assertEqual(redeem(self.database, "interrupted", "A-202", 30), "redeemed")
        self.assertEqual(available_balance(self.database, "A-202"), 10)

    def test_process_exit_before_and_after_commit(self):
        script = """
import os
import sqlite3
import sys
from redemption import redeem

database = sqlite3.connect(sys.argv[1])
if sys.argv[2] == "before":
    database.set_trace_callback(lambda sql: os._exit(23) if sql == "COMMIT" else None)
redeem(database, sys.argv[2], "A-202", 10)
os._exit(24)
"""
        for phase, exit_code, prior_balance, final_balance in [
            ("before", 23, 40, 30), ("after", 24, 20, 20),
        ]:
            with self.subTest(phase=phase):
                result = subprocess.run(
                    [sys.executable, "-B", "-c", script, str(self.path), phase],
                    cwd=ROOT, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(result.returncode, exit_code, result.stderr)
                with closing(self.connect()) as recovered:
                    self.assertEqual(available_balance(recovered, "A-202"), prior_balance)
                    self.assertEqual(redeem(recovered, phase, "A-202", 10), "redeemed")
                    self.assertEqual(available_balance(recovered, "A-202"), final_balance)

    def test_independent_concurrent_connections_cannot_overspend(self):
        first_committing = Event()
        allow_commit = Event()
        second_beginning = Event()

        def request(request_id, trace):
            with closing(self.connect()) as database:
                database.set_trace_callback(trace)
                return redeem(database, request_id, "A-202", 30)

        def block_first_commit(sql):
            if sql == "COMMIT":
                first_committing.set()
                allow_commit.wait(5)

        def observe_second_begin(sql):
            if sql.startswith("BEGIN"):
                second_beginning.set()

        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(request, "first", block_first_commit)
            try:
                self.assertTrue(first_committing.wait(5))
                second = workers.submit(request, "second", observe_second_begin)
                self.assertTrue(second_beginning.wait(5))
                self.assertFalse(second.done())
            finally:
                allow_commit.set()
            self.assertEqual(first.result(timeout=10), "redeemed")
            self.assertEqual(second.result(timeout=10), "insufficient_balance")
        self.assertEqual(available_balance(self.database, "A-202"), 10)

    def test_preserves_accrual_history_and_redemption_across_replay(self):
        def history():
            tables = ("raw_accounts", "raw_purchases", "raw_accruals", "raw_batches")
            return {
                table: self.database.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                for table in tables
            }

        before = history()
        self.assertEqual(redeem(self.database, "spent", "A-101", 50), "redeemed")
        self.assertEqual(history(), before)
        self.assertEqual(replay(self.database), [["A-101", 135], ["A-202", 40], ["A-303", 0]])
        self.assertEqual(history(), before)
        self.assertEqual(redeem(self.database, "spent", "A-101", 50), "redeemed")
        self.assertEqual(available_balance(self.database, "A-101"), 85)

    def test_downward_correction_blocks_spending_until_points_cover_shortfall(self):
        self.assertEqual(redeem(self.database, "spent", "A-202", 30), "redeemed")
        self.assertIn(["A-202", 20], self.revise_accrual(2, 20))
        self.assertEqual(available_balance(self.database, "A-202"), 0)
        self.assertEqual(redeem(self.database, "blocked", "A-202", 1), "insufficient_balance")
        self.assertIn(["A-202", 35], self.revise_accrual(3, 35))
        self.assertEqual(available_balance(self.database, "A-202"), 5)
        self.assertEqual(redeem(self.database, "new", "A-202", 5), "redeemed")
        self.assertEqual(available_balance(self.database, "A-202"), 0)
