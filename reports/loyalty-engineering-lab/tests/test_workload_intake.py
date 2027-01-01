from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from run_loyalty import intake_batch, replay
from workload_evaluation.generate import generate


CSV_NAMES = ("accounts.csv", "purchases.csv", "accruals.csv")

# Frozen from the documented award formula for 200 purchases distributed
# round-robin across 17 accounts. The eighteenth account has no purchases.
INITIAL_POINTS = (711, 688, 712, 736, 760, 658, 682, 706, 730, 707, 731,
                  676, 700, 620, 644, 664, 688, 0)
FINAL_POINTS = (711, 688, 712, 736, 760, 658, 682, 706, 730, 707, 731,
                676, 700, 621, 643, 665, 687, 0)


def account_rows(points):
    return [[f"A-{index:02d}", value] for index, value in enumerate(points)]


def csv_bytes(directory):
    return tuple((directory / name).read_bytes() for name in CSV_NAMES)


def archive(database):
    return database.execute("""
        SELECT delivery_number, accounts_csv, purchases_csv, accruals_csv
        FROM raw_batches ORDER BY delivery_number
    """).fetchall()


class WorkloadIntakeAcceptance(unittest.TestCase):
    def test_generated_initial_awards_corrections_and_redelivery_replay(self):
        with TemporaryDirectory() as workspace, closing(sqlite3.connect(":memory:")) as db:
            root = Path(workspace)
            generated = root / "generated"
            initial = root / "initial"
            corrections = root / "corrections"
            expected = account_rows(FINAL_POINTS)
            self.assertEqual(generate(generated, 1_000), expected)
            source = csv_bytes(generated)
            accounts, purchases, accruals = source
            header, *deliveries = accruals.splitlines(keepends=True)
            self.assertEqual(len(deliveries), 1_000)
            first_batch = (accounts, purchases, header + b"".join(deliveries[:600]))
            second_batch = (accounts.splitlines(keepends=True)[0],
                            purchases.splitlines(keepends=True)[0],
                            header + b"".join(deliveries[600:]))
            for directory, payloads in ((initial, first_batch), (corrections, second_batch)):
                directory.mkdir()
                for name, payload in zip(CSV_NAMES, payloads, strict=True):
                    (directory / name).write_bytes(payload)

            self.assertEqual(intake_batch(db, initial), account_rows(INITIAL_POINTS))
            self.assertEqual(intake_batch(db, corrections), expected)
            self.assertEqual(intake_batch(db, initial), expected)
            expected_archive = [(1, *first_batch), (2, *second_batch), (3, *first_batch)]
            self.assertEqual(archive(db), expected_archive)

            self.assertEqual(replay(db), expected)
            self.assertEqual(archive(db), expected_archive)
            self.assertEqual(db.execute("SELECT count(*) FROM raw_accruals").fetchone(), (1_600,))
            self.assertEqual(csv_bytes(generated), source)
            self.assertEqual(csv_bytes(initial), first_batch)
            self.assertEqual(csv_bytes(corrections), second_batch)
