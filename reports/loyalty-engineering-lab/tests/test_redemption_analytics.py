"""Shared-database contract for redemption and gross-accrual analytics."""

from pathlib import Path
import sqlite3
import unittest

from redemption import available_balance, redeem
from run_loyalty import intake_batch, replay


ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "analytical_models"
EXPECTED_MODELS = {
    "account_accrual_totals": [
        ("A-101", 2, 135), ("A-202", 1, 40), ("A-303", 0, 0),
    ],
    "eligible_purchase_amounts": [
        ("P-501", 7500, 7000), ("P-502", 6500, 6500), ("P-503", 4050, 4050),
    ],
    "purchases_by_partner_category": [
        ("CAFE", "EXTRAS", 1, 500), ("CAFE", "FOOD", 2, 13500),
        ("SHOP", "GOODS", 1, 4050),
    ],
    "transaction_points_reconciliation": [
        ("P-501", "A-101", 7500, 7500, 7000, 70, 70, 0, 0, 0, 0, 0, 0),
        ("P-502", "A-101", 6500, 6500, 6500, 65, 65, 0, 0, 0, 0, 0, 0),
        ("P-503", "A-202", 4050, 4050, 4050, 40, 40, 0, 0, 0, 0, 0, 0),
    ],
}


class RedemptionAnalyticsIntegration(unittest.TestCase):
    def test_redeem_and_replay_preserve_gross_analytics_and_source_history(self):
        database = sqlite3.connect(":memory:")
        self.addCleanup(database.close)
        gross = [["A-101", 135], ["A-202", 40], ["A-303", 0]]
        self.assertEqual(intake_batch(database, ROOT / "fixtures"), gross)
        database.executescript(
            (MODELS / "synthetic_transactions.sql").read_text(encoding="utf-8")
        )
        history_queries = (
            "SELECT * FROM raw_accruals ORDER BY delivery_number",
            "SELECT * FROM raw_batches ORDER BY delivery_number",
        )
        history = [database.execute(query).fetchall() for query in history_queries]
        self.assertEqual([len(rows) for rows in history], [6, 1])
        self.assert_snapshot(database, "before redemption", 135, history_queries, history)

        self.assertEqual(redeem(database, "order-123", "A-101", 25), "redeemed")
        self.assert_snapshot(database, "after redemption", 110, history_queries, history)

        self.assertEqual(replay(database), gross)
        self.assertEqual(redeem(database, "order-123", "A-101", 25), "redeemed")
        self.assert_snapshot(database, "after replay", 110, history_queries, history)

    def assert_snapshot(self, database, phase, available, history_queries, history):
        with self.subTest(phase=phase):
            self.assertEqual(available_balance(database, "A-101"), available)
            self.assertEqual(available_balance(database, "A-202"), 40)
            self.assertEqual(available_balance(database, "A-303"), 0)
            self.assertEqual(
                [database.execute(query).fetchall() for query in history_queries], history
            )
            database.execute("PRAGMA query_only = ON")
            try:
                for name, expected in EXPECTED_MODELS.items():
                    with self.subTest(model=name):
                        query = (MODELS / f"{name}.sql").read_text(encoding="utf-8")
                        self.assertEqual(database.execute(query).fetchall(), expected)
            finally:
                database.execute("PRAGMA query_only = OFF")
