import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from controls.context_governance import Blocked, ExecutionBudget, ModelWindow, Occupancy, Receipt, Run, coordinator_key


class ExecutionBudgetTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "run.sqlite"
        self.clock = self.enterContext(patch("controls.context_governance.now_ms", return_value=1000))
        self.key = coordinator_key()
        self.window = ModelWindow("fixture", 1000, 1200, 200, "fixture model")
        self.sends = []

    def create(self, budget):
        return Run.create(self.path, self.key, "Evaluate", ["Fixture worked"], {"A": "Check A"}, budget=budget)

    def dispatch(self, run, session, attempt, *, prompt=20, exposure=None, usage=None, spend=None, outcome="completed",
                 sender=None, retry_of=None):
        def send(wire, attempt, **kwargs):
            self.sends.append((wire, attempt, kwargs))
            return Receipt(outcome, usage, spend)

        return run.dispatch(session, attempt, "task", b"final", self.window,
                            measure=lambda *_: Occupancy(prompt, 5, "upper_bound", "fixture", exposure),
                            send=sender or send, retry_of=retry_of)

    def test_prompt_usage_and_unknown_commitment_survive_rotation_and_restart(self):
        run = self.create(ExecutionBudget(prompt_tokens=40))
        old, _ = run.open_session(self.key, "coordinator")
        self.dispatch(run, old, "observed", prompt=25, usage={
            "input": 5, "cache_read": 4, "cache_write": 1, "output": 2, "reasoning": 0})
        run.checkpoint(self.key, old)
        run = Run(self.path)
        new, _ = run.open_session(self.key, "coordinator", replace=old)
        self.dispatch(run, new, "unknown", prompt=30)
        with self.assertRaises(Blocked):
            self.dispatch(run, new, "over", prompt=1)
        ledger = run.execution_accounting()
        self.assertEqual(ledger["prompt_tokens"], {"known": 10, "unknown_attempts": 1, "committed": 40})
        self.assertEqual([send[1] for send in self.sends], ["observed", "unknown"])

    def test_in_flight_reserves_across_lanes_and_retry_is_a_new_attempt(self):
        run = self.create(ExecutionBudget(attempts=2, prompt_tokens=30))
        first, _ = run.open_session(self.key, "coordinator")
        second, _ = run.open_session(self.key, "worker", lane="second")

        def rejecting_sender(*_):
            with self.assertRaises(Blocked):
                self.dispatch(Run(self.path), second, "competing", prompt=21)
            return Receipt("rejected")

        self.dispatch(run, first, "original", prompt=10, sender=rejecting_sender)
        self.dispatch(run, first, "retry", prompt=10, retry_of="original")
        with self.assertRaises(Blocked):
            self.dispatch(run, second, "over", prompt=0)
        self.assertEqual(run.execution_accounting()["attempts"], 2)

    def test_spend_bound_and_missing_spend(self):
        run = self.create(ExecutionBudget(spend_microusd=9))
        session, _ = run.open_session(self.key, "coordinator")
        with self.assertRaises(Blocked):
            self.dispatch(run, session, "unpriced")
        self.dispatch(run, session, "priced", exposure=8, spend=2)
        self.dispatch(run, session, "unknown", exposure=7)
        with self.assertRaises(Blocked):
            self.dispatch(run, session, "over", exposure=1)
        self.assertEqual(run.execution_accounting()["spend_microusd"],
                         {"known": 2, "unknown_attempts": 1, "committed": 9})

    def test_receipt_exceeding_bound_seals_the_run(self):
        run = self.create(ExecutionBudget(spend_microusd=100))
        session, _ = run.open_session(self.key, "coordinator")
        self.dispatch(run, session, "invalid-bound", exposure=8, spend=9)
        with self.assertRaises(Blocked):
            self.dispatch(Run(self.path), session, "over", exposure=1)
        self.assertEqual(run.execution_accounting()["spend_microusd"]["known"], 9)

    def test_deadline_reaches_the_sender_and_does_not_reset_on_pickup(self):
        budget = ExecutionBudget(duration_ms=50)
        run = self.create(budget)
        session, _ = run.open_session(self.key, "coordinator")
        self.clock.return_value = 1049
        self.dispatch(run, session, "on-time")
        self.assertEqual(self.sends[0][2], {"deadline_ms": 1050})
        run.checkpoint(self.key, session)
        self.clock.return_value = 1050
        run = self.create(budget)
        pickup, _ = run.open_session(self.key, "coordinator", replace=session)
        with self.assertRaises(Blocked):
            self.dispatch(run, pickup, "too-late")
        self.clock.return_value = 1049
        with self.assertRaises(Blocked):
            self.dispatch(run, pickup, "clock-rolled-back")
        with self.assertRaises(ValueError):
            self.create(ExecutionBudget(duration_ms=100))

    def test_lost_sender_does_not_release_committed_exposure(self):
        run = self.create(ExecutionBudget(attempts=2, spend_microusd=4))
        session, _ = run.open_session(self.key, "coordinator")
        other, _ = run.open_session(self.key, "worker", lane="other")

        def lost(*_):
            raise ConnectionError

        with self.assertRaises(ConnectionError):
            self.dispatch(run, session, "lost", exposure=4, sender=lost)
        run = Run(self.path)
        with self.assertRaises(Blocked):
            self.dispatch(run, other, "pending", exposure=1)
        run.reconcile_attempt(self.key, "lost", Receipt("unknown"))
        run.reconcile_attempt(self.key, "lost", Receipt("unknown"))
        with self.assertRaises(Blocked):
            self.dispatch(run, other, "unsettled", exposure=1)
        self.assertEqual(run.execution_accounting()["attempts"], 1)
