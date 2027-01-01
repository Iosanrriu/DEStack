import csv
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from run_loyalty import reconcile


ROOT = Path(__file__).resolve().parents[1]
EXPECTED = [
    ["A-101", 135],
    ["A-202", 40],
    ["A-303", 0],
]


class LoyaltyAcceptance(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.fixtures = Path(workspace.name) / "fixtures"
        shutil.copytree(ROOT / "fixtures", self.fixtures)
        self.accruals = self.fixtures / "accruals.csv"

    def totals(self):
        with sqlite3.connect(":memory:") as database:
            return reconcile(database, self.fixtures)

    def replace_accruals(self, transform):
        header, *rows = self.accruals.read_text(encoding="utf-8").splitlines()
        self.accruals.write_text(
            "\n".join([header, *transform(rows)]) + "\n", encoding="utf-8"
        )

    def test_report_reconciles_points_at_account_grain(self):
        self.assertEqual(self.totals(), EXPECTED)

    def test_redeliveries_do_not_change_totals(self):
        self.replace_accruals(lambda rows: list(dict.fromkeys(rows)))
        self.assertEqual(self.totals(), EXPECTED)
        self.replace_accruals(lambda rows: [*rows, *rows])
        self.assertEqual(self.totals(), EXPECTED)

    def test_correction_replaces_points_instead_of_adding_them(self):
        self.replace_accruals(lambda rows: rows[:4])
        self.assertEqual(self.totals(), [["A-101", 165], *EXPECTED[1:]])
        self.replace_accruals(lambda rows: [*rows, "P-501,E-1,2,70", rows[0]])
        self.assertEqual(self.totals(), EXPECTED)

    def test_replay_is_deterministic_even_in_reverse_delivery_order(self):
        with sqlite3.connect(":memory:") as database:
            self.assertEqual(reconcile(database, self.fixtures), EXPECTED)
            self.replace_accruals(reversed)
            self.assertEqual(reconcile(database, self.fixtures), EXPECTED)
            self.assertEqual(database.execute("SELECT count(*) FROM raw_accruals").fetchone(), (6,))

    def test_source_files_and_all_raw_deliveries_are_preserved(self):
        originals = {path: path.read_bytes() for path in self.fixtures.glob("*.csv")}
        with sqlite3.connect(":memory:") as database:
            reconcile(database, self.fixtures)
            for name, query in {
                "accounts": "SELECT account_id FROM raw_accounts ORDER BY rowid",
                "purchases": "SELECT purchase_id, account_id FROM raw_purchases ORDER BY rowid",
                "accruals": """
                    SELECT purchase_id, event_id, revision, points
                    FROM raw_accruals ORDER BY delivery_number
                """,
            }.items():
                with self.subTest(source=name):
                    rows = database.execute(query)
                    with (self.fixtures / f"{name}.csv").open(encoding="utf-8", newline="") as source:
                        expected = list(csv.reader(source))[1:]
                    self.assertEqual([list(map(str, row)) for row in rows], expected)
        self.assertEqual({path: path.read_bytes() for path in originals}, originals)

    def test_conflicting_payload_for_same_revision_fails_atomically(self):
        with sqlite3.connect(":memory:") as database:
            reconcile(database, self.fixtures)
            self.replace_accruals(lambda rows: [*rows, "P-501,E-1,2,999"])
            with self.assertRaises(ValueError):
                reconcile(database, self.fixtures)
            deliveries = database.execute("SELECT count(*) FROM raw_accruals").fetchone()
            self.assertEqual(deliveries, (6,))

    def test_cli_reproduces_report_from_outside_the_repository(self):
        command = [sys.executable, "-B", str(ROOT / "run_loyalty.py"), str(self.fixtures)]
        first = subprocess.check_output(command, cwd=self.fixtures.parent)
        second = subprocess.check_output(command, cwd=self.fixtures.parent)
        self.assertEqual(first, second)
        self.assertEqual(json.loads(first), EXPECTED)
