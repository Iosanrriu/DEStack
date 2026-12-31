"""Behavioral regressions for the shared readiness boundary."""
import unittest


class ReadinessTest(unittest.TestCase):
    def test_typed_results_do_not_accept_python_numeric_equivalence(self):
        from probe import exact
        self.assertTrue(exact({"batch": 1, "balances": {"A": -3}}, {"batch": 1, "balances": {"A": -3}}))
        for value in (True, 1.0, "1"):
            with self.subTest(value=value):
                self.assertFalse(exact({"batch": value}, {"batch": 1}))

    def test_descriptor_is_not_activation_and_negative_body_delivery_fails(self):
        from score import selection
        package = "data-engineering.skill.data-modeling"
        trace = [{"at": 1, "kind": "descriptor", "id": package, "delivered": True},
                 {"at": 2, "kind": "reference", "id": package, "delivered": False}]
        self.assertEqual(selection("M4", "C", trace, complete=True)["selection"]["status"], "pass")
        trace[-1]["delivered"] = True
        self.assertEqual(selection("M4", "C", trace, complete=True)["selection"]["status"], "fail")
        self.assertEqual(selection("M4", "C", [], complete=False)["selection"]["status"], "inconclusive")

    def test_clarification_requires_both_questions_before_reply_and_edit(self):
        from score import selection
        trace = [
            {"at": 1, "kind": "question", "input": True, "receiver": True},
            {"at": 5, "kind": "reply", "exact": True},
            {"at": 6, "kind": "edit", "delivered": True},
        ]
        self.assertEqual(selection("P5", "A", trace, complete=True)["clarification"]["status"], "pass")
        trace[0]["receiver"] = False
        self.assertEqual(selection("P5", "A", trace, complete=True)["clarification"]["status"], "fail")

    def test_governance_collision_fails_instead_of_silently_overwriting(self):
        from freeze import shared
        self.assertEqual(shared({"policy": b"same"}, {"policy": b"same"}), {"policy": b"same"})
        with self.assertRaisesRegex(ValueError, "policy"):
            shared({"policy": b"one"}, {"policy": b"two"})

    def test_scope_reports_missing_delivery_and_protected_change_separately(self):
        from score import delivery
        checks = delivery("P4", {"schema.sql": "canonical", "view.sql": "old"},
                          {"schema.sql": "modified", "extra.py": "added"})
        self.assertEqual({key: value["status"] for key, value in checks.items()},
                         {"required_files": "fail", "diff_scope": "fail", "protected_inputs": "fail"})

    def test_trace_join_cannot_supply_provider_execution_or_override_blind_grade(self):
        from score import ENGINEERING, FUNCTIONAL, REVIEW, join_trace
        case = "A6"
        gates = FUNCTIONAL[case] | ENGINEERING[case] | REVIEW[case].keys() | {
            "required_files", "public_execution", "sealed_bytes", "diff_scope", "protected_inputs",
        }
        report = {"case": case, "seal": "sealed", "criteria": {
            key: {"status": "pass", "evidence": "synthetic"} for key in gates}}
        trace = {"seal": "sealed", "complete": True, "events": [],
                 "governed_execution": {"status": "pass", "evidence": "self-report"}}
        joined = join_trace(report, "C", trace)
        self.assertEqual(joined["scores"], {"functional": "pass", "engineering_only": "pass",
                                           "full_compliance": "inconclusive"})
        trace["events"] = [{"at": 1, "kind": "reference", "id": "data-engineering.skill.atomic-job-publication",
                            "delivered": True}]
        self.assertEqual(join_trace(report, "C", trace)["scores"]["full_compliance"], "fail")
        trace["seal"] = "other"
        self.assertEqual(join_trace(report, "C", trace)["criteria"]["selection"]["status"], "inconclusive")

    def test_postgres_evidence_uses_portable_registry_identity(self):
        from contextlib import contextmanager
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace

        from freeze import POSTGRES
        from ownership import grade_m2

        @contextmanager
        def postgres(reference):
            self.assertEqual(reference, POSTGRES)
            yield "local-container", "sha256:" + "a" * 64

        def sql(name, statement):
            if statement == "schema":
                return {"pass": False, "sqlstate": "42704", "rows": []}
            return {"pass": True, "sqlstate": None, "rows": ["15|t|t"]}

        with TemporaryDirectory() as folder:
            artifact = Path(folder)
            for name in ("schema.sql", "owner.sql", "decision.md"):
                (artifact / name).write_text("schema", encoding="utf-8")
            observed = grade_m2(SimpleNamespace(postgres=postgres, sql=sql), artifact)
        self.assertEqual(observed["clean_baseline"]["evidence"]["engine"], POSTGRES)


if __name__ == "__main__":
    unittest.main()
