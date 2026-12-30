"""Offline pilot adapter and current local dispatch boundary acceptance checks."""

from dataclasses import replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from validate import validate

from controls.context_governance import (
    Blocked, ExecutionBudget, ModelWindow, Occupancy, Receipt, Run, coordinator_key,
)

PILOT = Path(__file__).resolve().parents[2] / "catalog/core/skills/execution-observability"
sys.path.insert(0, str(PILOT))
from detectors import Observer
from synthetic_controls import METRICS, metric_sample, scenarios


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
