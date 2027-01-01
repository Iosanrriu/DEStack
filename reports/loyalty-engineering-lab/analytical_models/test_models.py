import sqlite3
import unittest
from pathlib import Path

from run_loyalty import reconcile


MODELS = Path(__file__).resolve().parent
FIXTURES = MODELS.parent / "fixtures"


class AnalyticalModelAcceptance(unittest.TestCase):
    def setUp(self):
        self.database = sqlite3.connect(":memory:")
        self.addCleanup(self.database.close)
        self.intake_points = reconcile(self.database, FIXTURES)
        self.database.executescript(
            (MODELS / "synthetic_transactions.sql").read_text(encoding="utf-8")
        )
        self.database.execute("PRAGMA query_only = ON")

    def query(self, name):
        path = MODELS / f"{name}.sql"
        self.assertTrue(path.is_file(), f"Missing public SQL model: {path.name}")
        return self.database.execute(path.read_text(encoding="utf-8")).fetchall()

    def change_fixture(self, script):
        self.database.execute("PRAGMA query_only = OFF")
        try:
            self.database.executescript(script)
        finally:
            self.database.execute("PRAGMA query_only = ON")

    def test_purchases_by_partner_and_category_count_each_purchase_once(self):
        self.assertEqual(
            self.query("purchases_by_partner_category"),
            [
                ("CAFE", "EXTRAS", 1, 500),
                ("CAFE", "FOOD", 2, 13500),
                ("SHOP", "GOODS", 1, 4050),
            ],
        )

    def test_account_accruals_replace_revisions_deduplicate_and_include_idle(self):
        rows = self.query("account_accrual_totals")
        self.assertEqual(rows, [("A-101", 2, 135), ("A-202", 1, 40), ("A-303", 0, 0)])
        self.assertEqual(dict(self.intake_points), {account: points for account, _, points in rows})

    def test_eligible_amounts_exclude_ineligible_lines_and_keep_gross_amounts(self):
        self.assertEqual(
            self.query("eligible_purchase_amounts"),
            [("P-501", 7500, 7000), ("P-502", 6500, 6500), ("P-503", 4050, 4050)],
        )

    def test_clean_transactions_reconcile_and_round_once_per_purchase(self):
        self.assertEqual(
            self.query("transaction_points_reconciliation"),
            [
                ("P-501", "A-101", 7500, 7500, 7000, 70, 70, 0, 0, 0, 0, 0, 0),
                ("P-502", "A-101", 6500, 6500, 6500, 65, 65, 0, 0, 0, 0, 0, 0),
                ("P-503", "A-202", 4050, 4050, 4050, 40, 40, 0, 0, 0, 0, 0, 0),
            ],
        )

    def test_negative_fanout_and_deduplication_at_wrong_grain(self):
        # Three lines x two current events would multiply both measures in a direct join.
        # Same-valued lines and events are legitimate; same-version deliveries are not additive.
        self.change_fixture(
            """
            INSERT INTO raw_accruals (purchase_id, event_id, revision, points) VALUES
                ('P-501', 'E-2', 1, 70), ('P-501', 'E-2', 1, 70),
                ('P-501', 'E-1', 1, 100);
            """
        )
        self.assertEqual(
            self.query("transaction_points_reconciliation")[0],
            ("P-501", "A-101", 7500, 7500, 7000, 70, 140, 0, 0, 0, 0, 0, 1),
        )
        self.assertEqual(self.query("account_accrual_totals")[0], ("A-101", 3, 205))

    def test_negative_duplicate_transaction_and_line_keys_are_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.change_fixture("INSERT INTO synthetic_transactions VALUES ('P-501', 'OTHER', 0);")
        with self.assertRaises(sqlite3.IntegrityError):
            self.change_fixture(
                "INSERT INTO synthetic_transaction_lines VALUES ('P-501', 1, 'OTHER', 0, 1);"
            )
        self.assertEqual(self.query("eligible_purchase_amounts")[0], ("P-501", 7500, 7000))

    def test_negative_missing_references_are_visible_and_unknown_amounts_stay_null(self):
        self.change_fixture(
            """
            DELETE FROM synthetic_transactions WHERE purchase_id = 'P-501';
            DELETE FROM synthetic_transaction_lines WHERE purchase_id = 'P-502';
            INSERT INTO synthetic_transaction_lines VALUES ('ORPHAN', 1, 'FOOD', 99, 1);
            INSERT INTO synthetic_transactions VALUES ('HEADER-ONLY', 'CAFE', 100);
            """
        )
        self.assertEqual(
            self.query("transaction_points_reconciliation"),
            [
                ("HEADER-ONLY", None, 100, None, None, None, 0, 1, 0, 0, 1, None, None),
                ("ORPHAN", None, None, 99, 99, 0, 0, 1, 0, 1, 0, None, 0),
                ("P-501", "A-101", None, 7500, 7000, 70, 70, 0, 0, 1, 0, None, 0),
                ("P-502", "A-101", 6500, None, None, None, 65, 0, 0, 0, 1, None, None),
                ("P-503", "A-202", 4050, 4050, 4050, 40, 40, 0, 0, 0, 0, 0, 0),
            ],
        )
        self.assertEqual(self.query("eligible_purchase_amounts")[1], ("P-502", None, None))
        self.assertEqual(self.query("purchases_by_partner_category"), [("SHOP", "GOODS", 1, 4050)])

    def test_negative_monetary_and_points_discrepancies_flag_independently(self):
        self.change_fixture(
            """
            UPDATE synthetic_transactions SET recorded_amount_cents = 7501
            WHERE purchase_id = 'P-501';
            INSERT INTO raw_accruals (purchase_id, event_id, revision, points)
            VALUES ('P-502', 'E-1', 2, 64);
            """
        )
        self.assertEqual(
            self.query("transaction_points_reconciliation")[:2],
            [
                ("P-501", "A-101", 7501, 7500, 7000, 70, 70, 0, 0, 0, 0, 1, 0),
                ("P-502", "A-101", 6500, 6500, 6500, 65, 64, 0, 0, 0, 0, 0, 1),
            ],
        )

    def test_known_ineligible_purchase_with_no_accrual_has_zero_expected_and_actual(self):
        self.change_fixture(
            """
            INSERT INTO raw_purchases VALUES ('P-504', 'A-303');
            INSERT INTO synthetic_transactions VALUES ('P-504', 'SHOP', 200);
            INSERT INTO synthetic_transaction_lines VALUES ('P-504', 1, 'GOODS', 200, 0);
            """
        )
        self.assertEqual(self.query("eligible_purchase_amounts")[-1], ("P-504", 200, 0))
        self.assertEqual(
            self.query("transaction_points_reconciliation")[-1],
            ("P-504", "A-303", 200, 200, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        )
