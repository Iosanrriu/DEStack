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
