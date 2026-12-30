"""Offline pilot adapter and current local dispatch boundary acceptance checks."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from validate import validate

from controls.context_governance import (
    Blocked, ExecutionBudget, ModelWindow, Occupancy, Receipt, Run, coordinator_key,
)

PILOT = Path(__file__).resolve().parents[2] / "catalog/core/skills/execution-observability"
sys.path.insert(0, str(PILOT))
from detectors import Observer
from synthetic_controls import METRICS, metric_sample, scenarios


class ProtectedDispatchTests(unittest.TestCase):
    def create_run(self, directory, *, tokens=1000):
        key = coordinator_key()
        run = Run.create(Path(directory) / "protected.db", key, "Offline protected dispatch",
                         ["Permit productive work"], {"task": "verify output"},
                         execution_budget=ExecutionBudget(tokens, "0.20"),
                         require_observability=True)
        run.ingest_accounting(key, [
            {"kind": "inventory", "id": "inventory/0", "revision": 0,
             "sessions": [], "complete": True},
        ])
        return run, key

    model = ModelWindow("synthetic/byte", 1000, 1100, 100, "fixture window")

    def reserve(self, run, key, session, revision, billing_sessions):
        billing = billing_sessions[-1]
        self.assertTrue(run.reserve_session(key, session, {
            "kind": "authorization", "id": f"auth/{billing}", "revision": 0,
            "session": billing, "assignment": f"fixture/{billing}", "model": self.model.model,
            "max_usd": "0.05", "bound_type": "isolated_provider_ceiling",
            "bound_evidence": "fixture:ceiling",
        }))
        run.ingest_accounting(key, [
            {"kind": "inventory", "id": f"inventory/{revision}", "revision": revision,
             "sessions": billing_sessions, "complete": True},
            {"kind": "state", "id": f"state/{billing}", "revision": 0, "session": billing,
             "state": "created", "model": self.model.model},
        ])

    def dispatch(self, run, session, attempt, sent, *, tokens=30, **options):
        def send(wire, identity):
            sent.append(identity)
            return Receipt("completed")

        return run.dispatch(
            session, attempt, "task", b"fixture", self.model, send=send,
            measure=lambda *_: Occupancy(tokens - 10, 10, "exact", "fixture counter"),
            **options,
        )

    def assessment(self, observer, sample, findings, *, clock=None):
        from controls.execution_observability import assess_step

        def assess(headroom):
            observed, decision = assess_step(
                observer, sample, clock=clock or (lambda: sample.at), trusted_headroom=headroom,
            )
            findings.extend(observed)
            return decision

        return assess

    def test_dispatcher_replays_every_labeled_scenario_with_same_step_receipts(self):
        from controls.execution_observability import dispatch_block_event

        receipts = []
        cases = list(scenarios())
        self.assertEqual(len(cases), 11)
        for name, policy, samples, expected in cases:
            with self.subTest(scenario=name), TemporaryDirectory() as tmp:
                run, key = self.create_run(tmp)
                session, _ = run.open_session(key, "coordinator")
                self.reserve(run, key, session, 1, ["root"])
                observer = Observer(policy)
                findings, sent = [], []
                terminal = False
                for index, sample in enumerate(samples):
                    assess = self.assessment(observer, sample, findings)
                    labels = [action for _, action, at in expected if at == sample.at]
                    if sample.terminal:
                        run.finish_session(key, session)
                        terminal = True
                    if terminal:
                        receipt = run.observe_execution(key, assess)
                    else:
                        receipt = None
                        attempt = f"sample-{index}"
                        if "contain" in labels or "inconclusive" in labels:
                            with self.assertRaises(Blocked):
                                self.dispatch(run, session, attempt, sent, key=key, observe=assess)
                            self.assertNotIn(attempt, sent)
                        else:
                            self.assertEqual(self.dispatch(run, session, attempt, sent,
                                                           key=key, observe=assess).outcome, "completed")
                    if "contain" not in labels:
                        self.assertIsNone(receipt)
                        continue
                    persisted, = [row for row in run.audit() if row["kind"] == "execution_contained"]
                    if terminal:
                        self.assertEqual(receipt, persisted)
                    with self.assertRaises(Blocked):
                        self.dispatch(run, session, "after-block", sent, key=key, observe=assess)
                    self.assertNotIn("after-block", sent)
                    receipts.append(dispatch_block_event(
                        persisted, run_id=name, evidence=f"fixture:decision/{persisted['sequence']}",
                    ))
                findings.extend(observer.finish())
                self.assertEqual([(f.code, f.action, f.detected_at) for f in findings], expected)
        self.assertEqual(validate(map(json.dumps, receipts)), 3)
        self.assertEqual({event["data"]["reason_code"] for event in receipts},
                         {"hard_context_budget", "unauthorized_session", "post_terminal_provider"})

    def test_same_step_mandatory_block_survives_pickup_restart_and_concurrent_lanes(self):
        from detectors import Violation

        with TemporaryDirectory() as tmp:
            run, key = self.create_run(tmp, tokens=100)
            original, _ = run.open_session(key, "coordinator")
            worker, _ = run.open_session(key, "worker", lane="verify")
            self.reserve(run, key, original, 1, ["original"])
            self.reserve(run, key, worker, 2, ["original", "worker"])
            observer, findings, sent = Observer(METRICS), [], []
            normal = self.assessment(observer, metric_sample(0), findings)
            self.dispatch(run, original, "productive", sent, key=key, observe=normal)
            run.checkpoint(key, original)
            pickup, handoff = run.open_session(key, "coordinator", replace=original)
            self.assertEqual(handoff["execution_budget"]["tokens"]["remaining"], 70)
            self.reserve(run, key, pickup, 3, ["original", "worker", "pickup"])
            self.dispatch(run, pickup, "productive-pickup", sent, key=key, observe=normal)
            self.assertEqual(run.budget_status()["usd"]["remaining"], "0.05")
            with self.assertRaises(Blocked):
                self.dispatch(run, worker, "over-budget", sent, tokens=41, key=key, observe=normal)
            self.assertEqual(run.budget_status()["tokens"]["remaining"], 40)

            mandatory = self.assessment(
                observer, metric_sample(1, violations=(Violation.BYPASS,)), findings,
            )
            with self.assertRaises(Blocked):
                self.dispatch(run, pickup, "mandatory", sent, key=key, observe=mandatory)
            receipt, = [event for event in run.audit() if event["kind"] == "execution_contained"]
            self.assertEqual(receipt["detail"]["reasons"], ["mandatory_control_bypass"])
            resumed = Run(run.database)
            self.assertEqual(resumed.observe_execution(key, normal), receipt)
            self.assertEqual(len([e for e in resumed.audit() if e["kind"] == receipt["kind"]]), 1)
            start = Barrier(2)

            def try_lane(session):
                start.wait(timeout=5)
                with self.assertRaises(Blocked):
                    self.dispatch(resumed, session, session, sent, key=key, observe=normal)

            with ThreadPoolExecutor(2) as pool:
                futures = [pool.submit(try_lane, session) for session in (pickup, worker)]
                for future in futures:
                    future.result(timeout=10)
            with self.assertRaises(Blocked):
                resumed.open_session(key, "coordinator", replace=pickup)
            self.assertEqual(sent, ["productive", "productive-pickup"])
            self.assertEqual(resumed.budget_status()["tokens"]["committed"], 60)

    def test_missing_capabilities_and_repeated_telemetry_gaps_do_not_send(self):
        with TemporaryDirectory() as tmp:
            run, key = self.create_run(tmp)
            session, _ = run.open_session(key, "coordinator")
            self.reserve(run, key, session, 1, ["root"])
            observer, findings, sent = Observer(METRICS), [], []
            normal = self.assessment(observer, metric_sample(2), findings)
            with self.assertRaises(Blocked):
                self.dispatch(run, session, "no-observer", sent, key=key)
            with self.assertRaises(PermissionError):
                self.dispatch(run, session, "unauthorized", sent, observe=normal)
            with self.assertRaises(Blocked):
                self.dispatch(run, session, "no-verdict", sent, key=key, observe=lambda _: None)
            with self.assertRaises(Blocked):
                self.dispatch(run, session, "no-clock", sent, key=key, observe=self.assessment(
                    observer, metric_sample(0), findings, clock=lambda: None,
                ))
            for time in (0, 1):
                incomplete = replace(metric_sample(time), metrics={})
                with self.assertRaises(Blocked):
                    self.dispatch(run, session, f"missing-{time}", sent, key=key,
                                  observe=self.assessment(observer, incomplete, findings))
            self.assertEqual(sent, [])
            self.dispatch(run, session, "recovered", sent, key=key, observe=normal)
            self.assertEqual(sent, ["recovered"])

    def test_soft_window_cannot_outlive_cumulative_headroom(self):
        with TemporaryDirectory() as tmp:
            run, key = self.create_run(tmp, tokens=30)
            session, _ = run.open_session(key, "coordinator")
            self.reserve(run, key, session, 1, ["root"])
            observer, findings, sent = Observer(METRICS), [], []
            first = self.assessment(observer, metric_sample(0, latency_ms=180), findings)
            run.observe_execution(key, first)
            later = self.assessment(observer, metric_sample(1, latency_ms=180), findings)
            self.dispatch(run, session, "last", sent, key=key, observe=later)
            self.assertEqual(sent, ["last"])
            self.assertEqual([(f.action, f.detected_at) for f in findings],
                             [("observe", 0), ("review", 1)])

    def test_mandatory_signal_still_seals_run_when_budget_would_already_deny_attempt(self):
        from detectors import Violation

        with TemporaryDirectory() as tmp:
            run, key = self.create_run(tmp, tokens=30)
            session, _ = run.open_session(key, "coordinator")
            self.reserve(run, key, session, 1, ["root"])
            observer, findings, sent = Observer(METRICS), [], []
            mandatory = self.assessment(
                observer, metric_sample(0, violations=(Violation.EXECUTION_BUDGET,)), findings,
            )
            with self.assertRaises(Blocked):
                self.dispatch(run, session, "too-large", sent, tokens=31, key=key, observe=mandatory)
            receipt, = [row for row in run.audit() if row["kind"] == "execution_contained"]
            self.assertEqual(receipt["detail"], {
                "reasons": ["execution_budget_exhausted"], "attempt": "too-large",
            })
            with self.assertRaises(Blocked):
                self.dispatch(run, session, "would-fit", sent, key=key, observe=self.assessment(
                    observer, metric_sample(1), findings,
                ))
            self.assertEqual(sent, [])
            self.assertEqual(run.budget_status()["tokens"]["committed"], 0)

    def test_missing_transport_cannot_commit_a_protected_admission(self):
        with TemporaryDirectory() as tmp:
            run, key = self.create_run(tmp)
            session, _ = run.open_session(key, "coordinator")
            self.reserve(run, key, session, 1, ["root"])
            assess = self.assessment(Observer(METRICS), metric_sample(0), [])
            with self.assertRaises(Blocked):
                run.dispatch(session, "no-transport", "task", b"fixture", self.model,
                             key=key, observe=assess, send=None,
                             measure=lambda *_: Occupancy(20, 10, "exact", "fixture counter"))
            self.assertEqual(run.budget_status()["tokens"]["committed"], 0)


class ObservabilityIntegrationTests(unittest.TestCase):
    def test_all_11_labeled_controls_use_trusted_sample_time(self):
        from controls.execution_observability import observe_step

        cases = list(scenarios())
        self.assertEqual(len(cases), 11)
        self.assertEqual(sum(len(expected) for _, _, _, expected in cases), 17)
        for name, policy, samples, expected in cases:
            with self.subTest(scenario=name):
                observer = Observer(policy)
                findings = []
                for sample in samples:
                    # The source timestamp must not drive the observation window.
                    findings.extend(observe_step(
                        observer, replace(sample, at=999), clock=lambda: sample.at,
                        trusted_headroom=True,
                    ))
                findings.extend(observer.finish())
                self.assertEqual([(f.code, f.action, f.detected_at) for f in findings], expected)

    def test_missing_trusted_time_or_headroom_cannot_open_soft_window(self):
        from controls.execution_observability import observe_step

        observer = Observer(METRICS)
        sample = metric_sample(99, latency_ms=180)
        with self.assertRaises(ValueError):
            observe_step(observer, sample, clock=lambda: None, trusted_headroom=True)
        findings = observe_step(observer, sample, clock=lambda: 0, trusted_headroom=None)
        self.assertEqual([(f.action, f.detected_at) for f in findings], [("review", 0)])
        self.assertEqual(observer.finish(), ())

    def test_dispatch_exports_durable_v1_block_without_fabricating_a_receipt(self):
        from controls.execution_observability import dispatch_block_event

        with TemporaryDirectory() as tmp:
            key = coordinator_key()
            run = Run.create(Path(tmp) / "run.db", key, "Offline dispatch check",
                             ["Keep productive work"], {"task": "verify output"},
                             execution_budget=ExecutionBudget(1000, "0.20"))
            session, _ = run.open_session(key, "coordinator")
            model = ModelWindow("synthetic/byte", 1000, 1100, 100, "fixture window")
            run.ingest_accounting(key, [
                {"kind": "inventory", "id": "inventory/0", "revision": 0,
                 "sessions": [], "complete": True},
            ])
            self.assertTrue(run.reserve_session(key, session, {
                "kind": "authorization", "id": "auth/0", "revision": 0,
                "session": "bill/0", "assignment": "fixture", "model": model.model,
                "max_usd": "0.10", "bound_type": "isolated_provider_ceiling",
                "bound_evidence": "fixture:ceiling",
            }))
            run.ingest_accounting(key, [
                {"kind": "inventory", "id": "inventory/1", "revision": 1,
                 "sessions": ["bill/0"], "complete": True},
                {"kind": "state", "id": "state/0", "revision": 0, "session": "bill/0",
                 "state": "created", "model": model.model},
            ])
            sent = []

            def send(wire, attempt):
                sent.append(attempt)
                return Receipt("completed")

            def dispatch(attempt, prompt):
                return run.dispatch(
                    session, attempt, "task", b"fixture", model, send=send,
                    measure=lambda *_: Occupancy(prompt, 10, "exact", "fixture counter"),
                )

            self.assertEqual(dispatch("productive", 20).outcome, "completed")
            with self.assertRaises(Blocked):
                dispatch("hard-limit", 1001)
            audit = run.audit()
            blocked, = [row for row in audit if row["kind"] == "dispatch_blocked"]
            self.assertEqual(run.latest_checkpoint(session)["reason"], "hard_limit")
            with self.assertRaises(Blocked):
                dispatch("after-block", 20)
            self.assertEqual(sent, ["productive"])

            evidence = f"fixture:decision/{blocked['sequence']}"
            event = dispatch_block_event(blocked, run_id="fixture", evidence=evidence)
            reopened = Run(run.database)
            copy, = reopened.audit(after=blocked["sequence"] - 1)[:1]
            self.assertEqual(dispatch_block_event(copy, run_id="fixture", evidence=evidence), event)
            self.assertEqual(validate([json.dumps(event), json.dumps(event)]), 1)
            self.assertEqual(event["kind"], "governance_decision")
            self.assertEqual(event["session_id"], session)
            self.assertEqual(event["evidence"], [evidence])
            self.assertIsNone(event["occurred_at"])
            self.assertIsNone(event["observed_at"])
            self.assertEqual(event["data"], {
                "decision": "blocked", "reason_code": "context_or_model_limit",
                "target_id": "hard-limit",
            })
            with self.assertRaises(ValueError):
                dispatch_block_event(audit[0], run_id="fixture", evidence=evidence)
