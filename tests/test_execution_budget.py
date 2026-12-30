from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest

from controls import context_governance as governance
from controls.context_governance import Blocked, ModelWindow, Occupancy, Receipt, Run, coordinator_key


WINDOW = ModelWindow("synthetic/byte", 1000, 1100, 100, "fixture window")


class ExecutionBudgetTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "run.db"
        self.key = coordinator_key()
        self.plan = (self.path, self.key, "Verify budget", ["No overspend"], {"verify": "Run check"})
        self.run = Run.create(*self.plan, execution_budget=governance.ExecutionBudget(220, "0.10"))
        self.session, _ = self.run.open_session(self.key, "coordinator")
        self.sent = []
        self.lock = Lock()
        self.ingest(self.inventory(0))

    def ingest(self, *observations):
        return self.run.ingest_accounting(self.key, observations)

    def inventory(self, revision, *sessions, complete=True):
        return {"kind": "inventory", "id": f"inventory/{revision}", "revision": revision,
                "sessions": list(sessions), "complete": complete}

    def authorization(self, billing_session, maximum):
        return {"kind": "authorization", "id": f"auth/{billing_session}", "revision": 0,
                "session": billing_session, "assignment": f"assignment/{billing_session}", "model": WINDOW.model,
                "max_usd": maximum, "bound_type": "isolated_provider_ceiling", "bound_evidence": "synthetic:ceiling"}

    def state(self, billing_session, revision=0, state="created"):
        return {"kind": "state", "id": f"{billing_session}/state/{revision}", "revision": revision,
                "session": billing_session, "state": state, "model": WINDOW.model}

    def reserve(self, session, billing_session, maximum):
        return self.run.reserve_session(self.key, session, self.authorization(billing_session, maximum))

    def dispatch(self, session, attempt, tokens=110, *, send=None, window=WINDOW, retry_of=None):
        return self.run.dispatch(session, attempt, "task", b"x" * (tokens - 10), window,
                                 measure=lambda wire, _: Occupancy(len(wire), 10, "exact", "fixture count"),
                                 send=send or self.send, retry_of=retry_of)

    def send(self, wire, attempt):
        with self.lock:
            self.sent.append(attempt)
        return Receipt("completed")

    def pickup(self):
        self.run.checkpoint(self.key, self.session)
        return self.run.open_session(self.key, "coordinator", replace=self.session)

    def test_pickup_keeps_token_and_unsettled_usd_exposure(self):
        self.assertTrue(self.reserve(self.session, "bill-a", "0.07"))
        self.ingest(self.inventory(1, "bill-a"), self.state("bill-a"))
        self.dispatch(self.session, "first", 120)
        replacement, checkpoint = self.pickup()
        self.assertEqual(checkpoint["execution_budget"]["tokens"]["remaining"], 100)
        self.assertEqual(checkpoint["execution_budget"]["usd"]["remaining"], "0.03")
        self.assertEqual(json.loads(self.run.handoff_text(checkpoint))["execution_budget"],
                         checkpoint["execution_budget"])
        self.run = Run(self.path)
        with self.assertRaises(Blocked):
            self.dispatch(replacement, "unreserved", 100)
        with self.assertRaises(Blocked):
            self.reserve(replacement, "bill-a", "0.07")
        with self.assertRaises(Blocked):
            self.reserve(replacement, "bill-b", "0.04")
        self.reserve(replacement, "bill-b", "0.03")
        self.ingest(self.inventory(2, "bill-a", "bill-b"), self.state("bill-b"))
        with self.assertRaises(Blocked):
            self.dispatch(replacement, "over", 101)
        self.dispatch(replacement, "equal", 100)
        self.assertEqual(self.sent, ["first", "equal"])
        self.assertEqual(self.run.budget_status()["tokens"]["committed"], 220)
        self.assertEqual(self.run.budget_status()["usd"]["remaining"], "0.00")

    def test_settlement_releases_usd_but_never_token_capacity(self):
        self.reserve(self.session, "bill-a", "0.10")
        self.ingest(self.inventory(1, "bill-a"), self.state("bill-a"))
        self.dispatch(self.session, "first")
        replacement, _ = self.pickup()
        charge = {"kind": "charge", "id": "charge-1", "revision": 0, "session": "bill-a", "charge": "charge-1",
                  "billed_usd": "0.02", "provider_reference": "fixture:charge"}
        close = {"kind": "billing_close", "id": "close-1", "revision": 0, "session": "bill-a",
                 "charges": ["charge-1"], "provider_reference": "fixture:close"}
        self.ingest(charge, close)
        with self.assertRaises(Blocked):
            self.reserve(replacement, "bill-b", "0.08")
        self.ingest(self.state("bill-a", 1, "succeeded"))
        self.reserve(replacement, "bill-b", "0.08")
        self.ingest(self.inventory(2, "bill-a", "bill-b"), self.state("bill-b"))
        self.assertEqual(self.run.budget_status()["tokens"]["remaining"], 110)
        self.assertEqual(self.run.budget_status()["usd"]["committed"], "0.10")
        late_charge = {**charge, "id": "charge-2", "charge": "charge-2", "billed_usd": "0.01"}
        self.assertFalse(self.ingest(late_charge)["accept_new"])
        with self.assertRaises(Blocked):
            self.dispatch(replacement, "unsettled-again")
        self.assertEqual(self.sent, ["first"])

    def test_ingestion_is_not_reservation_and_admission_checks_live_state(self):
        self.ingest(self.authorization("not-reserved", "0.04"), self.state("not-reserved"),
                    self.inventory(1, "not-reserved"))
        with self.assertRaises(Blocked):
            self.reserve(self.session, "not-reserved", "0.04")
        with self.assertRaises(Blocked):
            self.dispatch(self.session, "not-authorized")
        self.assertTrue(self.reserve(self.session, "bill-a", "0.05"))
        self.assertFalse(self.reserve(self.session, "bill-a", "0.05"))
        with self.assertRaises(Blocked):
            self.reserve(self.session, "bill-a", "0.04")
        with self.assertRaises(Blocked):
            self.dispatch(self.session, "pending-inventory")
        self.ingest(self.inventory(2, "not-reserved", "bill-a"), self.state("bill-a"))
        with self.assertRaises(Blocked):
            self.dispatch(self.session, "changed-route", window=ModelWindow("other", 1000, 1100, 100, "fixture"))
        self.dispatch(self.session, "authorized")
        self.ingest(self.inventory(3, "not-reserved", "bill-a", complete=False))
        with self.assertRaises(Blocked):
            self.dispatch(self.session, "incomplete-inventory")
        self.ingest(self.inventory(4, "not-reserved", "bill-a"), self.state("bill-a", 1, "succeeded"))
        with self.assertRaises(Blocked):
            self.dispatch(self.session, "terminal")
        self.assertEqual(self.sent, ["authorized"])

    def test_crash_uncertainty_and_retry_hold_capacity(self):
        self.reserve(self.session, "bill-a", "0.05")
        self.ingest(self.inventory(1, "bill-a"), self.state("bill-a"))

        def interrupt(wire, attempt):
            self.send(wire, attempt)
            raise RuntimeError("fixture send interrupted")

        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            self.dispatch(self.session, "uncertain", 110, send=interrupt)
        self.assertEqual(Run(self.path).budget_status()["tokens"]["remaining"], 110)
        with self.assertRaises(Blocked):
            self.pickup()
        self.run.reconcile_attempt(self.key, "uncertain", Receipt("unknown"))
        self.dispatch(self.session, "rejected", 110, send=lambda *_: Receipt("rejected"))
        with self.assertRaises(Blocked):
            self.dispatch(self.session, "retry", 110, retry_of="rejected")
        self.assertEqual(self.sent, ["uncertain"])
        self.assertEqual(self.run.budget_status()["tokens"]["committed"], 220)

    def test_concurrent_lanes_share_one_admission_limit(self):
        worker, _ = self.run.open_session(self.key, "worker", lane="verify")
        self.reserve(self.session, "bill-a", "0.05")
        self.ingest(self.inventory(1, "bill-a"), self.state("bill-a"))
        self.reserve(worker, "bill-b", "0.05")
        self.ingest(self.inventory(2, "bill-a", "bill-b"), self.state("bill-b"))
        start = Barrier(2)

        def race(session, attempt):
            start.wait(timeout=5)
            try:
                self.dispatch(session, attempt, 120)
            except Blocked:
                return "blocked"
            return "sent"

        with ThreadPoolExecutor(2) as pool:
            coordinator = pool.submit(race, self.session, "a")
            worker = pool.submit(race, worker, "b")
            self.assertCountEqual([coordinator.result(), worker.result()], ["blocked", "sent"])
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.run.budget_status()["tokens"]["remaining"], 100)

    def test_policy_cannot_be_removed_or_replaced_and_tool_results_remain_bounded(self):
        for budget in (None, governance.ExecutionBudget(221, "0.10")):
            with self.assertRaises(ValueError):
                Run.create(*self.plan, execution_budget=budget)
        raw = "🍂" * 5000
        result = self.run.tool_result(self.session, "tool-1", "read", {}, raw)
        self.assertLessEqual(len(result.encode()), 2048)
        self.assertEqual(self.run.tool_result(self.session, "tool-1", "read", {}, raw), result)

    def test_zero_usd_limit_uses_unsigned_interchange_decimal(self):
        path = self.path.with_name("zero.db")
        run = Run.create(path, *self.plan[1:], execution_budget=governance.ExecutionBudget(220, "-0.00"))
        run.ingest_accounting(self.key, [self.inventory(0)])
        self.assertEqual(run.budget_status()["usd"]["limit"], "0.00")
