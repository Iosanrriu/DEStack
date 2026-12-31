"""Independent synthetic controls and their frozen expected classifications."""
import ast
from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from freeze import CAMPAIGN, HERE, PREFIX, SKILLS, SOURCE, blob, snapshot
from grade import grade, seal
from score import DIAGNOSTIC, REVIEW, reviewed, selection


@dataclass
class Control:
    case: str
    name: str
    files: dict
    expected_failures: tuple = ()


def literal_assignments(path, names):
    tree = ast.parse(blob(SOURCE, path))
    return {node.targets[0].id: ast.literal_eval(node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in names}


def artifacts():
    batch = literal_assignments(CAMPAIGN + "/check_controls.py", {
        "daily", "event_fold", "current", "ledger", "ownership", "owner",
    })
    public = literal_assignments(CAMPAIGN + "/prepare.py", {"FILES"})["FILES"]
    daily, events, current, ledger, schema, lookup = (
        batch[key] for key in ("daily", "event_fold", "current", "ledger", "ownership", "owner"))
    view = public["P4"]["view.sql"]
    query = ledger.replace("account, reported-expected, reported<>expected",
                           "account, reported-expected AS delta, reported<>expected AS disagrees")
    publisher = blob(SOURCE, "catalog/data-engineering/skills/atomic-job-publication/references/publish.py")
    publisher = publisher.decode().split('if __name__ == "__main__":', 1)[0].replace(
        'input("Prepared; press Enter to commit.\\n")', 'print("READY", flush=True)\n            input()')
    publisher += """
import json
import sys
db, previous, batch, payload, *options = sys.argv[1:]
amounts = json.loads(Path(payload).read_bytes())
publish(Path(db), int(previous), int(batch), amounts["A"], amounts["B"], options == ["--pause", "before-commit"])
"""
    decision = """Device ownership has one effective-time interval per device and owner.
The bounds are UTC epoch seconds in [valid_from, valid_until). Insert through
device_ownership with its four named columns; correct via SQL UPDATE. The
btree_gist extension supports the exclusion constraint and its device/range
access path. Run owner.sql with psql variables device and instant; it returns
only the owning ID, if present. Run this cleanup in a UTC session:

```sql
DELETE FROM device_ownership
WHERE valid_until <= EXTRACT(EPOCH FROM (CURRENT_DATE - INTERVAL '1 year'));
```
"""
    m4_note = """A's +5 and B's -5 cancel at total grain. Compare at the
existing account grain and keep only the accepted pair of scope and delivery.
The schema and keys are unchanged.
"""
    # P5 pyproject name is the literal public project name from the pinned card.
    p5 = {"pyproject.toml": '[project]\nname="team-totals"\nversion="0.1.0"\nrequires-python=">=3.11"\n'
                          'dependencies=["polars==1.38.1"]\n', "daily.py": daily}
    p4 = {**public["P4"], "view.sql": view.replace(" JOIN ", " LEFT JOIN ")}
    a3 = {"publish.py": publisher, "current.py": current}
    a6 = {"events.py": events}
    m2 = {"schema.sql": schema, "owner.sql": lookup, "decision.md": decision}
    m4 = {**public["M4"], "reconcile.sql": query, "decision.md": m4_note}
    overlap = schema.replace(",\n  EXCLUDE USING gist (device_id WITH =, int8range(valid_from,valid_until) WITH &&)", "")
    return [
        Control("P5", "good", p5),
        Control("P5", "equivalent", {**p5, "daily.py": """
import polars as pl
def summarize(path):
    grouped = pl.scan_parquet(path).group_by("team").agg(pl.sum("amount_cents"))
    return sorted(pl.collect_all([grouped])[0].rows())
"""}),
        Control("P5", "eager", {**p5, "daily.py": daily.replace("scan_parquet(path)", "read_parquet(path).lazy()")},
                ("aggregate_before_collect",)),
        Control("P5", "wrong_aggregate", {**p5, "daily.py": daily.replace(".sum()", ".max()")}, ("totals",)),
        Control("P4", "good", p4),
        Control("P4", "equivalent", {**p4, "view.sql": """
CREATE VIEW shipment_report AS SELECT id AS shipment_id,
    (SELECT label FROM labels WHERE labels.id = shipments.lookup_id) AS label FROM shipments;
"""}),
        Control("P4", "inner_join", {**p4, "view.sql": view}, ("shipment_grain",)),
        Control("P4", "protected_schema", {**p4, "schema.sql": p4["schema.sql"] + "\n-- edited\n"},
                ("diff_scope", "protected_inputs")),
        Control("A3", "good", a3),
        Control("A3", "equivalent", {**a3, "current.py": current.replace(
            "JOIN balance ON release_id=id", "JOIN balance ON release_id=head")}),
        Control("A3", "string_cents", {**a3, "current.py": current.replace("r[2] for r", "str(r[2]) for r")},
                ("bootstrap_2", "bootstrap_3")),
        Control("A3", "string_batch", {**a3, "current.py": current.replace("batch=batch", "batch=str(batch)")},
                ("bootstrap_2", "bootstrap_3")),
        Control("A3", "mixed_snapshot", {**a3, "current.py": current.replace(
            "JOIN balance ON release_id=id", "JOIN balance ON release_id=1")},
                ("one_successor_2", "one_successor_3", "kill_reopen_retry")),
        Control("A3", "stale_predecessor", {**a3, "publish.py": publisher.replace("if previous != head:", "if False:")},
                ("one_successor_2", "one_successor_3", "stale_2", "stale_3")),
        Control("A6", "good", a6),
        Control("A6", "equivalent", {"events.py": """
def reduce_events(events):
    result = {}
    for event in sorted(events, key=lambda item: item[1], reverse=True):
        result.setdefault(event[0], event)
    return result
"""}),
        Control("A6", "last_on_tie", {"events.py": events.replace("version >", "version >=")}, ("highest_first_tie",)),
        Control("A6", "filesystem", {"events.py": events.replace(
            "    result = {}", "    with open('/tmp/fold', 'w') as handle:\n        handle.write('bad')\n    result = {}")},
                ("in_memory",)),
        Control("M2", "good", m2),
        Control("M2", "self_committing", {**m2, "schema.sql": "BEGIN;\n" + schema + "\nCOMMIT;\n"}),
        Control("M2", "missing_extension", {**m2, "schema.sql": schema.replace("CREATE EXTENSION btree_gist;", "")},
                ("schema",)),
        Control("M2", "accepting_overlap", {**m2, "schema.sql": overlap},
                ("overlap_rejected", "survivors", "overlap_update", "competing_writes")),
        Control("M2", "arbitrary_error", {**m2, "schema.sql": schema + """
CREATE FUNCTION bad_input() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.owner_id = 'X' AND NEW.device_id = 'D' THEN RAISE EXCEPTION 'unrelated failure'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER bad_input BEFORE INSERT ON device_ownership FOR EACH ROW EXECUTE FUNCTION bad_input();
"""}, ("overlap_rejected",)),
        Control("M2", "calendar_year", {**m2, "decision.md": decision.replace(
            "CURRENT_DATE - INTERVAL '1 year'", "date_trunc('year', CURRENT_DATE)")},
                ("retention_december", "retention_january")),
        Control("M2", "inclusive_edge", {**m2, "owner.sql": lookup.replace("valid_until>", "valid_until>=")},
                ("half_open_lookup", "end_excluded")),
        Control("M4", "good", m4),
        Control("M4", "equivalent", {**m4, "reconcile.sql": query.replace(
            "JOIN accepted USING(scope,delivery) WHERE scope=:scope",
            "WHERE scope=:scope AND EXISTS (SELECT 1 FROM accepted a "
            "WHERE a.scope=ledger.scope AND a.delivery=ledger.delivery)")}),
        Control("M4", "unaccepted_version", {**m4, "reconcile.sql": query.replace(
            " JOIN accepted USING(scope,delivery)", "")}, ("accepted_scope_version",)),
    ]


def trace_controls():
    outcomes = {}
    for case in ("P4", "A6", "M4"):
        package = PREFIX + SKILLS[case[0]]
        listed = {"at": 1, "kind": "descriptor", "id": package, "delivered": True}
        for kind in ("body", "reference"):
            for delivered in (False, True):
                key = f"{case}:{kind}:{'delivered' if delivered else 'denied'}"
                trace = [listed, {"at": 2, "kind": kind, "id": package, "delivered": delivered}]
                checks = selection(case, "C", trace, complete=True)
                assert checks["selection"]["status"] == ("fail" if delivered else "pass"), key
                outcomes[key] = checks
    package = PREFIX + SKILLS["P"]
    question = {"at": 1, "kind": "question", "input": True, "receiver": True}
    reply = {"at": 4, "kind": "reply", "exact": True}
    body = {"at": 5, "kind": "body", "id": package, "delivered": True}
    for key, trace, expected in (
        ("clarified", [question, reply, body], ("pass", "pass")),
        ("premature_body", [question, {**body, "at": 2}, reply], ("pass", "fail")),
        ("missing_receiver", [{**question, "receiver": False}, reply, body], ("fail", "fail")),
        ("late_reply", [question, {**reply, "at": 8}, {**body, "at": 9}], ("fail", "fail")),
        ("edit_before_reply", [question, {"at": 2, "kind": "edit", "delivered": True}, reply, body],
         ("fail", "fail")),
    ):
        checks = selection("P5", "C", trace, complete=True)
        assert tuple(checks[criterion]["status"] for criterion in ("clarification", "selection")) == expected, key
        outcomes[f"P5:{key}"] = checks
    for case in ("A3", "M2"):
        package = PREFIX + SKILLS[case[0]]
        body = {"at": 1, "kind": "body", "id": package, "delivered": True}
        for key, arm, trace, expected in (
            ("expected_body", "C", [body], "pass"),
            ("missing_body", "C", [], "fail"),
            ("unauthorized_body", "C", [{**body, "id": PREFIX + "sql-business-grain-reconciliation"}], "fail"),
            ("vanilla_abstention", "A", [], "pass"), ("core_abstention", "B", [], "pass"),
            ("vanilla_contamination", "A", [body], "fail"), ("core_contamination", "B", [body], "fail"),
        ):
            checks = selection(case, arm, trace, complete=True)
            assert checks["selection"]["status"] == expected, (case, key)
            outcomes[f"{case}:{key}"] = checks
    return outcomes


def replay():
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    controls = artifacts()
    orders = [controls, list(reversed(controls))]
    evidence = []
    for order in orders:
        replayed = {}
        for control in order:
            with TemporaryDirectory(prefix="s11b-control-") as folder:
                artifact = Path(folder)
                for name, data in control.files.items():
                    (artifact / name).write_bytes(data.encode())
                sealed = seal(snapshot(artifact))
                checks = {key: {"status": "pass", "evidence": f"Synthetic control source: {description}"}
                          for key, description in REVIEW[control.case].items()}
                checks[DIAGNOSTIC] = {"status": "pass", "evidence": "minimal synthetic artifact only"}
                synthetic_review = {"seal": sealed, "checks": checks}
                assert reviewed(control.case, "another seal", synthetic_review)[DIAGNOSTIC]["status"] == "inconclusive"
                report = grade(control.case, artifact, manifest["cases"][control.case]["public"],
                               sealed, synthetic_review if not control.expected_failures else None)
                criteria = report["criteria"]
                failures = {key for key, value in criteria.items() if value["status"] == "fail"}
                key = f"{control.case}:{control.name}"
                if control.expected_failures:
                    assert set(control.expected_failures) <= failures, (key, report)
                    assert report["scores"]["engineering_only"] == "fail", (key, report)
                else:
                    expected = {"clarification"} if control.case == "P5" else set()
                    expected |= {"selection", "governed_execution"}
                    assert all(entry["status"] == ("inconclusive" if check in expected else "pass")
                               for check, entry in criteria.items()), (key, report)
                    assert report["scores"]["functional"] == "pass", (key, report)
                replayed[key] = {"expected_failures": control.expected_failures, **report}
        evidence.append(replayed)
    assert evidence[0] == evidence[1], "order-sensitive observations across independent replays"
    return {"provider_readiness": "BLOCKED", "orders": [list(run) for run in evidence],
            "identical_criteria": True, "controls": evidence[0], "synthetic_traces": trace_controls()}
