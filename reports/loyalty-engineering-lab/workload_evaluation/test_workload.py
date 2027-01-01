"""Behavior checks for the synthetic workload and independent evaluator."""

from collections import Counter
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from run_loyalty import reconcile


class GeneratorTests(unittest.TestCase):
    def test_bounded_fixtures_and_oracle_are_reproducible(self):
        from workload_evaluation.generate import generate

        with TemporaryDirectory() as temp:
            for size, first_account, total in [(1_000, 711, 11_813), (10_000, 7_493, 127_052)]:
                with self.subTest(size=size):
                    left = Path(temp) / f"{size}-a"
                    right = Path(temp) / f"{size}-b"
                    expected = generate(left, size)
                    self.assertEqual(generate(right, size), expected)
                    for path in left.iterdir():
                        self.assertEqual(path.read_bytes(), (right / path.name).read_bytes())
                    with (left / "accruals.csv").open(newline="", encoding="utf-8") as source:
                        rows = list(csv.reader(source))[1:]
                    self.assertEqual(len(rows), size)
                    multiplicities = Counter(map(tuple, rows))
                    self.assertEqual(Counter(multiplicities.values()), {1: size // 5, 2: size * 2 // 5})
                    self.assertEqual(len({tuple(row[:2]) for row in rows}), size * 2 // 5)
                    self.assertTrue(all(row[2] == "1" for row in rows[:size * 3 // 5]))
                    self.assertTrue(all(row[2] == "2" for row in rows[size * 3 // 5:]))
                    corrections = {
                        (purchase, event): int(points)
                        for purchase, event, revision, points in rows if revision == "2"
                    }
                    deltas = {
                        corrections[purchase, event] - int(points)
                        for purchase, event, revision, points in rows if revision == "1" and event == "E-1"
                    }
                    self.assertEqual(deltas, {-1, 1})
                    self.assertNotEqual(rows, sorted(rows))
                    self.assertEqual(len(expected), 18)
                    self.assertEqual(expected[0], ["A-00", first_account])
                    self.assertEqual(expected[-1], ["A-17", 0])
                    self.assertEqual(sum(points for _, points in expected), total)

    def test_other_sizes_are_rejected_before_writing(self):
        from workload_evaluation.generate import generate

        with TemporaryDirectory() as temp:
            destination = Path(temp) / "fixtures"
            with self.assertRaises(ValueError):
                generate(destination, 1_001)
            self.assertFalse(destination.exists())


class EvaluationTests(unittest.TestCase):
    def test_real_candidate_passes_all_three_phases(self):
        from workload_evaluation.evaluate import evaluate

        result = evaluate(1_000)
        self.assertEqual(result["deliveries"], 1_000)
        self.assertEqual(
            list(result["reconcile_ms"]), ["initial", "same_order_replay", "reverse_order_replay"]
        )
        self.assertTrue(all(value > 0 for value in result["reconcile_ms"].values()))
        self.assertEqual(result["verified"], ["exact_totals", "replay", "source_bytes", "raw_rows"])

    def test_detects_equal_grand_total_but_wrong_account_balances(self):
        from workload_evaluation.evaluate import evaluate

        def swap_balances(database, source):
            rows = reconcile(database, source)
            rows[0][1], rows[-1][1] = rows[-1][1], rows[0][1]
            return rows

        with self.assertRaisesRegex(AssertionError, "account totals"):
            evaluate(1_000, candidate=swap_balances)

    def test_detects_lost_raw_delivery_only_on_replay(self):
        from workload_evaluation.evaluate import evaluate

        calls = []

        def drop_delivery(database, source):
            rows = reconcile(database, source)
            calls.append(source)
            if len(calls) == 2:
                with database:
                    database.execute("DELETE FROM raw_accruals WHERE delivery_number = 1")
            return rows

        with self.assertRaisesRegex(AssertionError, "same_order_replay.*raw accruals"):
            evaluate(1_000, candidate=drop_delivery)
        self.assertEqual(len(calls), 2)

    def test_detects_source_byte_mutation_only_on_reordered_replay(self):
        from workload_evaluation.evaluate import evaluate

        calls = []

        def alter_source(database, source):
            rows = reconcile(database, source)
            calls.append(source)
            if len(calls) == 3:
                with (source / "accounts.csv").open("ab") as handle:
                    handle.write(b"\n")
            return rows

        with self.assertRaisesRegex(AssertionError, "reverse_order_replay.*source bytes"):
            evaluate(1_000, candidate=alter_source)
        self.assertEqual(len(calls), 3)
