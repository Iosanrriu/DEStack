from contextlib import closing
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from accounting import connect, ingest, reports, reserve


MODEL = "openrouter/deepseek/deepseek-v4.1-flash-1214#none"
LIMIT = Decimal("4")


def event(kind, revision=1, session="s1", **fields):
    return {"id": f"{kind}/{session}/{revision}", "kind": kind,
            "revision": revision, "session": session, **fields}


def authorization(session="s1", cost="1"):
    return event("authorization", session=session, assignment=f"trial-{session}",
                 model=MODEL, max_usd=cost, bound_type="isolated_provider_ceiling",
                 bound_evidence="synthetic verified provider ceiling")


def counter(revision, *, cost, tokens, session="s1"):
    return event("usage", revision, session, native_usd=cost,
                 tokens={"input": tokens, "output": 2, "reasoning": 1, "cache_read": 0, "cache_write": 0})


class AccountingTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "ledger.db"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def ingest(self, *events):
        return ingest(self.db, events, LIMIT)

    def inventory(self, revision, *sessions, complete=True):
        return {"kind": "inventory", "id": f"inventory/{revision}", "revision": revision,
                "sessions": list(sessions), "complete": complete}

    def test_delayed_native_totals_and_provider_retries_reconcile_without_double_counting(self):
        first = counter(1, cost="0.1", tokens=10)
        latest = counter(2, cost="0.22", tokens=22)
        attempt1 = event("charge", charge="request-1", provider_reference="synthetic bill 1", billed_usd="0.08")
        attempt2 = event("charge", 2, charge="request-2", provider_reference="synthetic bill 2", billed_usd="0.14")
        self.ingest(authorization(), self.inventory(1, "s1"),
                    event("state", model=MODEL, state="succeeded"), first,
                    latest, latest, first, attempt1, attempt2, attempt1)
        partial = reports(self.db, LIMIT)
        self.assertEqual(partial["billing"], "provisional")
        self.assertEqual(partial["native_usd"], "0.22")
        self.assertEqual(partial["reserved_upper_usd"], "1")
        self.assertEqual(partial["sessions"]["s1"]["tokens"]["input"], 22)
        self.ingest(event("billing_close", 2, charges=["request-1", "request-2"],
                          provider_reference="synthetic settled provider inventory"))
        report = reports(self.db, LIMIT)
        self.assertEqual(report["billing"], "verified")
        self.assertEqual(report["provider_confirmed_usd"], "0.22")
        self.assertEqual(report["sessions"]["s1"]["charge_ids"], ["request-1", "request-2"])
        self.assertEqual(report["remaining_budget_usd"], "3.78")
        # A new provider charge after the close restores the conservative reservation.
        self.ingest(event("charge", 3, charge="request-3", provider_reference="late retry", billed_usd="0.01"))
        self.assertEqual(reports(self.db, LIMIT)["reserved_upper_usd"], "1")
        self.assertEqual(reports(self.db, LIMIT)["billing"], "provisional")

    def test_interruption_rolls_back_and_restart_reimports_exactly_once(self):
        head = self.inventory(1, complete=False)

        def damaged_stream():
            yield head
            raise RuntimeError("collector interrupted")

        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            ingest(self.db, damaged_stream(), LIMIT)
        self.assertEqual(reports(self.db, LIMIT)["observations"], 0)
        with closing(connect(self.path)) as resumed:
            ingest(resumed, [head, head, self.inventory(2)], LIMIT)
            self.assertEqual(reports(resumed, LIMIT)["observations"], 2)
            self.assertTrue(reports(resumed, LIMIT)["accept_new"])

    def test_inventory_and_budget_fail_closed_on_unaccounted_auxiliary_session(self):
        self.ingest(authorization(), self.inventory(1, "s1", "s2"),
                    event("state", model=MODEL, state="running"),
                    event("state", session="s2", state="interrupted", model=MODEL, parent="s1"),
                    counter(1, session="s2", cost="0.12", tokens=30), self.inventory(2, "s1"))
        report = reports(self.db, LIMIT)
        self.assertEqual(report["unauthorized"], ["s2"])
        self.assertEqual(report["auxiliary"], ["s2"])
        self.assertEqual(report["native_usd"], "0.12")
        self.assertFalse(report["accept_new"])
        with self.assertRaisesRegex(ValueError, "cannot be bounded"):
            reserve(self.db, authorization("s3"), LIMIT)

    def test_transactional_reservation_precedes_dispatch_and_blocks_on_unknown_coverage(self):
        self.ingest(self.inventory(1))
        self.assertIn("reserved", reserve(self.db, authorization(cost="3"), LIMIT))
        self.assertIn("already reserved", reserve(self.db, authorization(cost="3"), LIMIT))
        with self.assertRaises(ValueError):
            reserve(self.db, authorization("s2"), LIMIT)
        self.ingest(self.inventory(2, "s1"), event("state", state="running", model=MODEL))
        with self.assertRaises(ValueError):
            reserve(self.db, authorization("s2", "1.00001"), LIMIT)
        self.assertIn("reserved", reserve(self.db, authorization("s2", "1"), LIMIT))

    def test_conflicting_event_or_revision_cannot_silently_replace_evidence(self):
        old = counter(1, cost="0.1", tokens=3)
        self.ingest(old)
        with self.assertRaisesRegex(ValueError, "conflicting contents"):
            self.ingest(dict(old, native_usd="0.2"))
        with self.assertRaisesRegex(ValueError, "conflicting revision"):
            self.ingest(counter(2, cost="0.3", tokens=4), dict(old, id="new-event", native_usd="0.2"))
        with closing(connect(self.path)) as resumed:
            report = reports(resumed, LIMIT)
        self.assertEqual(report["observations"], 1)
        self.assertEqual(report["native_usd"], "0.1")

    def test_unverified_bound_or_nonfinite_usage_is_rejected(self):
        for bound in ("Infinity", "NaN", "-0.5"):
            with self.assertRaises(ValueError):
                self.ingest(counter(1, cost=bound, tokens=3))
        with self.assertRaisesRegex(ValueError, "enforceable ceiling"):
            self.ingest(dict(authorization(), bound_type="estimate"))


if __name__ == "__main__":
    unittest.main()
