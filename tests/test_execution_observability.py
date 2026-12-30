import sys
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
