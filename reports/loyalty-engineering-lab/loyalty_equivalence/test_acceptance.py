import copy
from decimal import Decimal
import json
import unittest

from loyalty_equivalence.__main__ import encode_bytes, unique_object
from loyalty_equivalence.comparison import compare
from loyalty_equivalence.sqlite_reference import read_sqlite


class EquivalenceAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = read_sqlite()

    def test_sqlite_reference_and_json_roundtrip(self):
        self.assertEqual(compare(self.reference), [])
        wire = json.dumps(self.reference, default=encode_bytes)
        self.assertEqual(compare(json.loads(wire, object_pairs_hook=unique_object)), [])

    def test_database_driver_types_and_row_order(self):
        observed = copy.deepcopy(self.reference)
        stage = observed["seed"]
        stage["archive"] = [(1, *(memoryview(value) for value in stage["archive"][0][1:]))]
        stage["account_accrual_totals"] = [
            (account, Decimal(count), Decimal(points))
            for account, count, points in reversed(stage["account_accrual_totals"])
        ]
        stage["lines"] = [(*row[:-1], bool(row[-1])) for row in stage["lines"]]
        self.assertEqual(compare(observed), [])

    def test_comparison_does_not_coerce_invalid_types_or_drop_duplicate_keys(self):
        observed = copy.deepcopy(self.reference)
        observed["seed"]["gross"] = [("A-101", 135.0)]
        observed["seed"]["available"] = [("A-101", "135")]
        observed["seed"]["account_accrual_totals"] = [("A-101", True, 135)]
        observed["seed"]["eligible_purchase_amounts"] = [("P-501", Decimal("7500.01"), 7000)]
        observed["seed"]["purchases"].append(("P-501", "A-101"))
        errors = compare(observed)
        for detail in ("135.0 (float)", "'135' (str)", "True (bool)", "7500.01", "duplicate key ('P-501',)"):
            with self.subTest(detail=detail):
                self.assertTrue(any(detail in error for error in errors), errors)

    def test_rejects_incomplete_readback(self):
        observed = copy.deepcopy(self.reference)
        del observed["replay"]
        del observed["seed"]["archive"]
        with self.assertRaisesRegex(ValueError, "duplicate JSON member"):
            json.loads('{"seed": {}, "seed": {}}', object_pairs_hook=unique_object)
        self.assertEqual(compare(observed), ["seed/archive: missing stage", "replay: missing checkpoint"])

    def test_normalized_points_cannot_mask_changed_source_bytes(self):
        observed = copy.deepcopy(self.reference)
        archive = observed["higher"]["archive"]
        ordinal, accounts, purchases, accruals = archive[-1]
        changed = accruals.replace(b'"E-1",4,080\r\n', b"E-1,4,80\n")
        self.assertNotEqual(changed, accruals)
        archive[-1] = (ordinal, accounts, purchases, changed)
        errors = compare(observed)
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(all(error.startswith("higher/archive:") for error in errors), errors)

    def test_correct_grand_total_with_wrong_accounts_is_rejected(self):
        observed = read_sqlite("offset-balances")
        baseline = self.reference["redeemed"]["available"]
        broken = observed["redeemed"]["available"]
        self.assertEqual(sum(points for _, points in baseline), 240)
        self.assertEqual(sum(points for _, points in broken), 240)
        errors = compare(observed)
        self.assertEqual(len(errors), 4, errors)
        self.assertTrue(all(error.startswith("redeemed/available:") for error in errors), errors)

    def test_join_fanout_with_unique_output_keys_is_rejected(self):
        observed = read_sqlite("join-fanout")
        broken = observed["higher"]["account_accrual_totals"]
        self.assertEqual(len(broken), len({account for account, _, _ in broken}))
        self.assertIn(("A-101", 7, 545), broken)
        errors = compare(observed)
        self.assertEqual(len(errors), 4, errors)
        self.assertTrue(all(error.startswith("higher/account_accrual_totals:") for error in errors), errors)
