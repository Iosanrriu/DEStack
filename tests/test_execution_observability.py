import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "catalog/core/skills/execution-observability"
sys.path.insert(0, str(SKILL))


class MandatoryPolicy(unittest.TestCase):
    def test_trusted_violations_request_containment_on_the_same_sample(self):
        from detectors import Observation, Observer, Violation

        for violation in Violation:
            with self.subTest(violation=violation):
                observer = Observer()
                self.assertEqual(observer.observe(Observation(at=0)), ())
                findings = observer.observe(Observation(at=1, violations=(violation,)))
                self.assertEqual([(f.code, f.action, f.detected_at) for f in findings],
                                 [(violation.value, "contain", 1)])

    def test_provider_activity_requires_a_verified_terminal_boundary(self):
        from detectors import Observation, Observer

        observer = Observer()
        self.assertEqual(observer.observe(Observation(at=0, provider_activity=True)), ())
        self.assertEqual(observer.observe(Observation(at=1, terminal=True)), ())
        self.assertEqual(observer.observe(Observation(at=2)), ())
        findings = observer.observe(Observation(at=3, provider_activity=True))
        self.assertEqual([(f.code, f.action, f.detected_at) for f in findings],
                         [("post_terminal_provider", "contain", 3)])


class SoftPolicy(unittest.TestCase):
    def test_temporary_growth_resolves_without_intervention(self):
        from detectors import Metric, Observation, Observer, Policy

        observer = Observer(Policy(metrics={"context": Metric(max_increase=50)},
                                   window_seconds=10, window_samples=3))
        self.assertEqual(observer.observe(Observation(at=0, metrics={"context": 10})), ())
        findings = observer.observe(Observation(at=1, metrics={"context": 70}, headroom=True))
        self.assertEqual([(f.code, f.action) for f in findings], [("growth:context", "observe")])
        findings = observer.observe(Observation(at=2, metrics={"context": 90}, headroom=True))
        self.assertEqual([(f.code, f.action) for f in findings], [("growth:context", "resolved")])

    def test_persistent_deviations_expire_at_first_configured_bound(self):
        from detectors import Metric, Observation, Observer, Policy

        for times in ((0, 1, 2), (0, 10)):
            with self.subTest(times=times):
                observer = Observer(Policy(metrics={"latency_ms": Metric(above=500),
                                                    "rows_per_second": Metric(below=40)},
                                           window_seconds=10, window_samples=3))
                findings = [f for at in times for f in observer.observe(
                    Observation(at=at, metrics={"latency_ms": 600, "rows_per_second": 30},
                                headroom=True))]
                self.assertEqual([(f.code, f.action, f.first_at, f.detected_at)
                                  for f in findings if f.action == "review"],
                                 [("above:latency_ms", "review", 0, times[-1]),
                                  ("below:rows_per_second", "review", 0, times[-1])])
                self.assertEqual(observer.observe(
                    Observation(at=20, metrics={"latency_ms": 600, "rows_per_second": 30},
                                headroom=True)), ())

    def test_headroom_is_required_and_mandatory_takes_precedence(self):
        from detectors import Metric, Observation, Observer, Policy, Violation

        policy = Policy(metrics={"result_bytes": Metric(above=100)},
                        window_seconds=10, window_samples=3)
        observer = Observer(policy)
        self.assertEqual([f.action for f in observer.observe(
            Observation(at=0, metrics={"result_bytes": 101}))], ["review"])
        observer = Observer(policy)
        self.assertEqual([f.action for f in observer.observe(
            Observation(at=0, metrics={"result_bytes": 101}, headroom=True))], ["observe"])
        self.assertEqual([f.action for f in observer.observe(
            Observation(at=1, metrics={"result_bytes": 101}, headroom=False))], ["review"])
        observer = Observer(policy)
        observer.observe(Observation(at=0, metrics={"result_bytes": 101}, headroom=True))
        self.assertEqual([(f.code, f.action) for f in observer.observe(
            Observation(at=1, metrics={"result_bytes": 102}, headroom=True,
                        violations=(Violation.HARD_CONTEXT,)))],
            [("hard_context_budget", "contain")])


class ProgressPolicy(unittest.TestCase):
    def test_same_operation_and_result_without_progress_is_a_candidate_loop(self):
        from detectors import Observation, Observer, Policy

        observer = Observer(Policy(repeat_attempts=3, criteria=frozenset({"partition"}),
                                   window_seconds=10, window_samples=2))
        controls = [
            (("merge", "empty"), frozenset()),
            (("merge", "updated"), frozenset()),
            (("merge", "updated"), frozenset()),
            (("merge", "updated"), frozenset({"partition"})),
            (("merge", "updated"), frozenset()),
            (("merge", "updated"), frozenset({"partition"})),
        ]
        for at, (operation, accepted) in enumerate(controls):
            self.assertEqual(observer.observe(Observation(
                at=at, operation=operation, accepted=accepted, headroom=True)), ())
        findings = observer.observe(Observation(
            at=6, operation=("merge", "updated"), accepted=frozenset(), headroom=True))
        self.assertEqual([(f.code, f.action, f.first_at) for f in findings],
                         [("repeated_operation", "observe", 6)])

    def test_stall_requires_observed_coverage_and_new_verified_work_resets_it(self):
        from detectors import Observation, Observer, Policy

        observer = Observer(Policy(stall_seconds=4, criteria=frozenset({"watermark"})))
        self.assertEqual([(f.code, f.action) for f in observer.observe(Observation(at=0))],
                         [("missing_progress", "inconclusive")])
        rows = [(5, frozenset()), (8, frozenset({"watermark"})),
                (11, frozenset({"watermark"}))]
        for at, accepted in rows:
            self.assertEqual(observer.observe(Observation(at=at, accepted=accepted)), ())
        findings = observer.observe(Observation(at=12, accepted=frozenset()))
        self.assertEqual([(f.code, f.action) for f in findings], [("stalled_progress", "review")])

    def test_consumption_is_judged_against_distinct_verified_criteria(self):
        from detectors import Observation, Observer, Policy

        observer = Observer(Policy(criteria=frozenset({"a", "b"}), startup_allowance=100,
                                   per_criterion_allowance=50))
        for at, spent, accepted in [(0, 0, []), (1, 100, []), (2, 150, ["a"])]:
            self.assertEqual(observer.observe(Observation(
                at=at, consumption=spent, accepted=frozenset(accepted))), ())
        findings = observer.observe(Observation(at=3, consumption=151,
                                               accepted=frozenset({"a", "unplanned"})))
        self.assertEqual([(f.code, f.action) for f in findings],
                         [("consumption_per_criterion", "review")])


class TelemetryPolicy(unittest.TestCase):
    def test_missing_metric_cannot_clear_an_open_window_or_be_counted_as_persistence(self):
        from detectors import Metric, Observation, Observer, Policy

        observer = Observer(Policy(metrics={"bytes": Metric(above=100)}, window_seconds=5,
                                   window_samples=10))
        observer.observe(Observation(at=0, metrics={"bytes": 101}, headroom=True))
        findings = observer.observe(Observation(at=5, headroom=True))
        self.assertEqual([(f.code, f.action) for f in findings],
                         [("missing_metric:bytes", "inconclusive"), ("above:bytes", "inconclusive")])
        self.assertEqual(observer.observe(Observation(at=6, headroom=True)), ())

    def test_unobserved_interval_cannot_prove_continuous_deviation(self):
        from detectors import Metric, Observation, Observer, Policy

        observer = Observer(Policy(metrics={"bytes": Metric(above=100)}, window_seconds=5,
                                   window_samples=10))
        observer.observe(Observation(at=0, metrics={"bytes": 101}, headroom=True))
        observer.observe(Observation(at=2, headroom=True))
        findings = observer.observe(Observation(at=5, metrics={"bytes": 102}, headroom=True))
        self.assertEqual([(f.code, f.action) for f in findings], [("above:bytes", "inconclusive")])

    def test_incomplete_operation_and_spend_do_not_prove_no_progress(self):
        from detectors import Observation, Observer, Policy

        observer = Observer(Policy(repeat_attempts=2, per_criterion_allowance=50))
        findings = observer.observe(Observation(at=0, operation=("merge", None)))
        self.assertEqual({(f.code, f.action) for f in findings},
                         {("missing_progress", "inconclusive"), ("missing_result", "inconclusive"),
                          ("missing_consumption", "inconclusive")})
        findings = observer.observe(Observation(at=1, operation=("merge", "ok"),
                                               accepted=frozenset(), consumption=100))
        self.assertEqual([(f.code, f.action) for f in findings],
                         [("incomplete_acceptance_history", "inconclusive")])

    def test_contradictory_clock_or_consumption_is_reported_without_erasing_last_good_value(self):
        from detectors import Observation, Observer, Policy

        observer = Observer(Policy(startup_allowance=100, per_criterion_allowance=0))
        observer.observe(Observation(at=10, consumption=20, accepted=frozenset()))
        for at, spent, code in [(9, 100, "clock_regressed"), (11, 19, "consumption_regressed")]:
            self.assertEqual([(f.code, f.action) for f in observer.observe(
                Observation(at=at, consumption=spent, accepted=frozenset()))], [(code, "inconclusive")])
        self.assertEqual(observer.observe(Observation(at=12, consumption=25, accepted=frozenset())), ())

    def test_end_of_capture_and_late_recovery_do_not_verify_resolution(self):
        from detectors import Metric, Observation, Observer, Policy

        policy = Policy(metrics={"bytes": Metric(above=100)}, window_seconds=5, window_samples=10)
        for terminal, at in [(True, 2), (False, 6)]:
            with self.subTest(terminal=terminal):
                observer = Observer(policy)
                observer.observe(Observation(at=0, metrics={"bytes": 101}, headroom=True))
                findings = observer.observe(Observation(at=at, metrics={"bytes": 80},
                                                       headroom=True, terminal=terminal))
                self.assertEqual([(f.code, f.action) for f in findings], [("above:bytes", "inconclusive")])
        observer = Observer(policy)
        observer.observe(Observation(at=0, metrics={"bytes": 101}, headroom=True))
        self.assertEqual([(f.code, f.action) for f in observer.finish()],
                         [("above:bytes", "inconclusive")])
        self.assertEqual(observer.finish(), ())
        self.assertEqual(observer.observe(Observation(at=1, provider_activity=True,
                                                     metrics={"bytes": 80})), ())

    def test_unbounded_or_incoherent_policy_is_rejected(self):
        from detectors import Metric, Observer, Policy

        for policy in (dict(window_seconds=0), dict(window_samples=-1), dict(repeat_attempts=1),
                       dict(stall_seconds=0), dict(per_criterion_allowance=-1),
                       dict(metrics={"latency": Metric(above=1, below=2)})):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                Observer(Policy(**policy))


class HistoricalReplay(unittest.TestCase):
    def test_historical_adapter_distinguishes_schedule_start_and_rejection(self):
        from opencode_history import replay

        idle = "2026-12-29T17:00:00+00:00"
        last = "2026-12-29T16:00:00+00:00"
        sessions = {"target_session_id": "coordinator", "sessions": [
            {"id": "coordinator", "outcome": "succeeded", "time": {"idle": idle},
             "last_inference": last, "primary_scope": "coordinator"},
            {"id": "unplanned", "primary_scope": "arena18_auxiliary"},
        ]}
        events = [
            {"type": kind, "session_id": "coordinator", "started": at, "tokens": None}
            for kind, at in [("cache_warming_scheduled", "2026-12-29T18:00:00+00:00"),
                             ("cache_warming_started", idle),
                             ("cache_warming_started", "2026-12-29T18:00:01+00:00"),
                             ("cache_warming_failed", "2026-12-29T18:00:02+00:00")]
        ]
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "sessions.json").write_text(json.dumps(sessions), encoding="utf-8")
            (root / "inference_events.jsonl").write_text(
                "\n".join(map(json.dumps, events)), encoding="utf-8")
            result = replay(root)
        self.assertEqual(result["event_count"], 4)
        self.assertEqual(result["post_terminal_warming_rows"], {"started": 1, "failed": 1})
        self.assertEqual(result["unexpected_session_findings"], 1)
        self.assertEqual(result["provider_billing"], "unverified")

    @unittest.skipUnless(os.environ.get("DESTACK_CONSUMPTION_AUDIT"), "private export unavailable")
    def test_frozen_export_matches_independent_counts_and_productive_negative_control(self):
        from opencode_history import replay

        result = replay(Path(os.environ["DESTACK_CONSUMPTION_AUDIT"]))
        self.assertEqual(result["event_count"], 2337)
        self.assertEqual(result["post_terminal_warming_rows"], {"started": 476, "failed": 70})
        self.assertEqual(result["unexpected_session_findings"], 3)
        coordinator = result["coordinator"]
        self.assertEqual(coordinator["inference_steps"], 250)
        self.assertEqual(coordinator["steps_without_prompt"], 3)
        self.assertEqual(coordinator["first_simulated_hard_step"], 53)
        self.assertEqual(coordinator["last_measured_prompt_tokens"], 401500)
        self.assertEqual(coordinator["last_tool_context_estimate_tokens"], 264398)
        self.assertEqual(coordinator["verified_milestone_steps"], [166, 219])
        self.assertEqual(coordinator["tool_operations"], 328)
        self.assertEqual(coordinator["exact_repeat_links"], 15)
        self.assertEqual(coordinator["unresolved_repeat_links"], 0)
        self.assertEqual(coordinator["retry_findings"], {})


class SyntheticEvaluation(unittest.TestCase):
    def test_labeled_workloads_have_no_misses_or_unnecessary_interventions(self):
        from synthetic_controls import evaluate

        report = evaluate()
        self.assertEqual(len(report["cases"]), 11)
        self.assertEqual(report["false_positive_findings"], 0)
        self.assertEqual(report["missed_findings"], 0)
        self.assertEqual(report["unnecessary_interventions"], 0)
        self.assertEqual(report["max_containment_latency_seconds"], 0)
        self.assertEqual(report["max_review_latency_seconds"], 5)

    def test_scoring_notices_a_late_response_and_an_unnecessary_intervention(self):
        from synthetic_controls import compare

        expected = [("hard_context_budget", "contain", 2)]
        observed = [("hard_context_budget", "contain", 3), ("stalled_progress", "review", 4)]
        self.assertEqual(compare(expected, observed),
                         {"false_positive_findings": 1, "missed_findings": 0,
                          "unnecessary_interventions": 1, "timing_errors": 1})
