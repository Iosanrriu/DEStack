from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest
from unittest.mock import patch

from controls import context_governance as governance
from controls.context_governance import Blocked, ModelWindow, Occupancy, Receipt, Run, coordinator_key
from controls.execution_observability import dispatch_block_event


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

    def authorization(self, billing_session, maximum, *, model=WINDOW.model):
        return {"kind": "authorization", "id": f"auth/{billing_session}", "revision": 0,
                "session": billing_session, "assignment": f"assignment/{billing_session}", "model": model,
                "max_usd": maximum, "bound_type": "isolated_provider_ceiling", "bound_evidence": "synthetic:ceiling"}

    def state(self, billing_session, revision=0, state="created", *, model=WINDOW.model):
        return {"kind": "state", "id": f"{billing_session}/state/{revision}", "revision": revision,
                "session": billing_session, "state": state, "model": model}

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

    def test_pinned_workers_share_commitments_and_keep_independent_context(self):
        clock = self.enterContext(patch.object(governance, "now_ms", return_value=1000))
        self.run = Run.create(self.path.with_name("mixed.db"), *self.plan[1:],
                              execution_budget=governance.ExecutionBudget(500, "0.10", 3, 50))
        self.ingest(self.inventory(0))
        small, small_handoff = self.run.open_session(self.key, "worker", lane="small")
        large, large_handoff = self.run.open_session(self.key, "worker", lane="large")
        self.assertNotEqual(small, large)
        self.assertIsNone(small_handoff)
        self.assertIsNone(large_handoff)

        narrow = replace(WINDOW, variant="fast", evidence="fixture:small-capacity")
        wide = ModelWindow("synthetic/wide", 2000, 2100, 100, "fixture:large-capacity", variant="deep")
        first = self.authorization("small", "0.04", model=narrow.model)
        self.assertTrue(self.run.reserve_session(self.key, small, first, window=narrow))
        self.assertFalse(self.run.reserve_session(self.key, small, first, window=narrow))
        inflated = replace(narrow, effective_input=1100)
        with self.assertRaises(Blocked):
            self.run.reserve_session(self.key, small, first, window=inflated)
        self.ingest(self.inventory(1, "small"), self.state("small", model=narrow.model))
        with self.assertRaises(Blocked):
            self.run.reserve_session(self.key, large, self.authorization("large", "0.07", model=wide.model),
                                     window=wide)
        self.run.reserve_session(self.key, large, self.authorization("large", "0.06", model=wide.model),
                                 window=wide)
        self.ingest(self.inventory(2, "small", "large"), self.state("large", model=wide.model))
        self.run = Run(self.run.database)
        deadlines = []

        def send(wire, attempt, *, deadline_ms):
            deadlines.append(deadline_ms)
            return self.send(wire, attempt)

        for attempt, window in (("model", replace(narrow, model=wide.model)),
                                ("variant", replace(narrow, variant=wide.variant)),
                                ("capacity", inflated), ("evidence", replace(narrow, evidence=wide.evidence))):
            with self.subTest(attempt=attempt), self.assertRaisesRegex(Blocked, "model window differs"):
                self.dispatch(small, attempt, 120, window=window, send=send)
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.run.latest_checkpoint(small))
        self.assertIsNone(self.run.latest_checkpoint(large))
        clock.return_value = 1010
        self.dispatch(small, "small-first", 120, window=narrow, send=send)
        clock.return_value = 1020
        self.dispatch(large, "large-first", 120, window=wide, send=send)
        checkpoint = self.run.latest_checkpoint(small)
        self.assertEqual(checkpoint["reason"], "proactive")
        self.assertEqual(checkpoint["allocation"]["hard"], 150)
        self.assertEqual(checkpoint["allocation"]["occupied"], 120)
        self.assertEqual(checkpoint["allocation"]["model"]["variant"], "fast")
        self.assertIsNone(self.run.latest_checkpoint(large))
        start = Barrier(2)

        def race(session, attempt, window):
            start.wait(timeout=5)
            try:
                self.dispatch(session, attempt, 120, window=window, send=send)
            except Blocked as error:
                return str(error)
            return "sent"

        with ThreadPoolExecutor(2) as pool:
            contenders = (pool.submit(race, small, "small-race", narrow),
                          pool.submit(race, large, "large-race", wide))
            self.assertCountEqual([result.result() for result in contenders],
                                  ["sent", "physical attempt budget exhausted"])
        self.assertEqual(self.sent[:2], ["small-first", "large-first"])
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(deadlines, [1050, 1050, 1050])
        status = self.run.budget_status()
        self.assertEqual(status["tokens"]["committed"], 360)
        self.assertEqual(status["attempts"], {"limit": 3, "committed": 3, "remaining": 0})
        self.assertEqual(status["elapsed"], {"limit_ms": 50, "deadline_ms": 1050})
        self.assertEqual(status["usd"]["committed"], "0.10")
        wide_allocation = self.run.checkpoint(self.key, large)["allocation"]
        self.assertEqual(wide_allocation["hard"], 300)
        self.assertEqual(wide_allocation["proactive"], 240)
        self.assertEqual(wide_allocation["model"]["evidence"], "fixture:large-capacity")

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

    def test_attempt_ceiling_counts_retry_and_survives_pickup(self):
        path = self.path.with_name("attempt-ceiling.db")
        self.run = Run.create(path, *self.plan[1:],
                              execution_budget=governance.ExecutionBudget(1000, "0.10", attempts=2))
        self.session, _ = self.run.open_session(self.key, "coordinator")
        self.ingest(self.inventory(0))
        self.reserve(self.session, "bill-a", "0.05")
        self.ingest(self.inventory(1, "bill-a"), self.state("bill-a"))
        self.dispatch(self.session, "original", send=lambda *_: Receipt("rejected"))
        self.dispatch(self.session, "retry", retry_of="original")
        replacement, _ = self.pickup()
        self.run = Run(path)
        self.reserve(replacement, "bill-b", "0.05")
        self.ingest(self.inventory(2, "bill-a", "bill-b"), self.state("bill-b"))
        with self.assertRaisesRegex(Blocked, "physical attempt budget exhausted"):
            self.dispatch(replacement, "over")
        self.assertEqual(self.sent, ["retry"])
        self.assertEqual(self.run.budget_status()["attempts"], {"limit": 2, "committed": 2, "remaining": 0})
        row = [row for row in self.run.audit() if row["kind"] == "dispatch_blocked"][-1]
        event = dispatch_block_event(row, run_id="fixture", evidence="fixture:attempt-ceiling")
        self.assertEqual(event["data"], {
            "decision": "blocked", "reason_code": "physical_attempt_budget_exhausted", "target_id": "over",
        })

    def test_elapsed_deadline_survives_pickup_restart_and_rollback(self):
        path = self.path.with_name("elapsed.db")
        clock = self.enterContext(patch.object(governance, "now_ms", return_value=1000, create=True))
        budget = governance.ExecutionBudget(1000, "0.10", duration_ms=50)
        self.run = Run.create(path, *self.plan[1:], execution_budget=budget)
        self.session, _ = self.run.open_session(self.key, "coordinator")
        self.ingest(self.inventory(0))
        self.reserve(self.session, "bill-a", "0.05")
        self.ingest(self.inventory(1, "bill-a"), self.state("bill-a"))
        deadlines = []

        def send(wire, attempt, *, deadline_ms):
            deadlines.append(deadline_ms)
            return self.send(wire, attempt)

        clock.return_value = 1049
        self.dispatch(self.session, "before", send=send)
        replacement, _ = self.pickup()
        clock.return_value = 1050
        self.run = Run.create(path, *self.plan[1:], execution_budget=budget)
        self.reserve(replacement, "bill-b", "0.05")
        self.ingest(self.inventory(2, "bill-a", "bill-b"), self.state("bill-b"))
        for attempt, now in (("at-deadline", 1050), ("rolled-back", 1049)):
            clock.return_value = now
            with self.assertRaisesRegex(Blocked, "execution deadline exhausted or clock unbounded"):
                self.dispatch(replacement, attempt, send=send)
        self.assertEqual(self.sent, ["before"])
        self.assertEqual(deadlines, [1050])
        self.assertEqual(self.run.budget_status()["elapsed"]["deadline_ms"], 1050)

    def test_observability_headroom_requires_both_attempt_and_elapsed_capacity(self):
        clock = self.enterContext(patch.object(governance, "now_ms", return_value=1000))
        for name, attempts, sample_at in (("last-slot", 1, 1049), ("expired", 2, 1050), ("healthy", 2, 1049)):
            with self.subTest(name=name):
                clock.return_value = 1000
                self.run = Run.create(self.path.with_name(name), *self.plan[1:], require_observability=True,
                                      execution_budget=governance.ExecutionBudget(1000, "0", attempts, 50))
                session, _ = self.run.open_session(self.key, "coordinator")
                self.ingest(self.inventory(0))
                self.reserve(session, "bill-a", "0")
                self.ingest(self.inventory(1, "bill-a"), self.state("bill-a"))
                seen = []

                def observe(headroom):
                    seen.append(headroom)
                    return governance.ObservationDecision(ready=True)

                self.run.dispatch(session, "first", "task", b"x", WINDOW,
                                  measure=lambda *_: Occupancy(1, 10, "exact", "fixture"),
                                  send=lambda *_, deadline_ms: Receipt("completed"),
                                  key=self.key, observe=observe)
                clock.return_value = sample_at
                self.run.observe_execution(self.key, observe)
                self.assertEqual(seen, [attempts > 1, name == "healthy"])
