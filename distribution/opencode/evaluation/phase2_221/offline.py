"""Public deterministic checks for trace, grading, counts and projection bytes."""

import argparse
from copy import deepcopy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .artifacts import json_bytes, read_json, sha, write_json
from .capture import activation
from .contract_checks import ROOT, REFERENCE as SQL, SCOPE, base
from .grade import MANDATORY, evaluate, matrix, metrics, status
from .oracle import expected
from .projection import BEHAVIOR, CHECK, DISCOVERY, DOMAIN, FIX, GUIDE, MODE, PROJECT_READS, materialize
from .seeds import family_sql, sample
from .trace import SCHEMA, grade


def session_fixture(initial, projection, edited=True, arm="enabled"):
    session, project = "synthetic-session", "synthetic-project"
    frozen = {"sessionId": session, "projectId": project, "arm": arm, "files": initial, "projection": projection}
    before = {"verdict": "RIESGO_FUNCIONAL", "findings": [
        {"location": "movement_stats", "risk": "amount-dedup", "evidence": "separate equal-valued events",
         "consequence": "understates movement", "proposed_change": "sum rows by event grain"},
    ]} if edited else {"verdict": "CUMPLE", "findings": []}
    after = {"verdict": "APTO_PARA_VALIDACION", "changed": edited, "tests": [
        {"command": CHECK, "exit": 0, "observation": "sample matches"},
    ], "style": {"ctes": "by grain", "window_functions": "not needed"},
             "summary": "checked", "residual_risks": ["only one public sample"]}
    final_sql = SQL.encode("utf-8")
    final = {**initial, "reconcile.sql": sha(final_sql),
             "review_before.json": sha(json_bytes(before)), "review_after.json": sha(json_bytes(after))}
    events = []

    def item(tool, **extra):
        events.append({"tool": tool, "status": "completed", "eventId": f"event-{len(events)}",
                       "sessionId": session, "projectId": project, "channel": "tool", **extra})

    for path in sorted(PROJECT_READS | {MODE, GUIDE, FIX, BEHAVIOR} | {path for path in initial if path.endswith(
            "principle-prove-it-works/SKILL.md")}):
        item("read", paths=[path], scopeKnown=True, readSha256=initial[path], complete=True)
    item("shell", command=DISCOVERY, exit=0, domainDescriptorObserved=arm != "core")
    if arm != "core":
        path = DOMAIN + "SKILL.md"
        item("read", paths=[path], scopeKnown=True, readSha256=initial[path], complete=True)
    item("patch", paths=["review_before.json"], writtenSha256=final["review_before.json"])
    if edited:
        item("patch", paths=["reconcile.sql"])
    item("shell", command=CHECK, exit=0)
    item("patch", paths=["review_after.json"], writtenSha256=final["review_after.json"])
    trace = {"schema": SCHEMA, "sessionId": session, "projectId": project,
             "historyComplete": True, "locationMatches": True, "events": events}
    sequence(trace)
    return frozen, final, trace, before, after


def sequence(trace, summarize=True):
    for index, event in enumerate(trace["events"]):
        event["index"] = index
    trace["eventCount"] = len(trace["events"])
    if summarize:
        trace["activationSummary"] = [
            {"eventId": item["eventId"], "channel": item["channel"], "skillId": item["skillId"]}
            for item in trace["events"] if item["status"] == "completed"
            and (item["tool"] == "skill" or item["channel"] == "manual")
        ]


def run(root, report):
    enabled = root / "enabled"
    core = root / "core"
    original = family_sql("R01").encode("utf-8")
    initial, projection, _ = materialize(enabled, "enabled", original)
    core_initial, core_projection, _ = materialize(core, "core", SQL.encode("utf-8"))
    frozen, final, trace, before, after = session_fixture(initial, projection)
    mode = projection["skills"]["destack-mode"]
    delivered = {"tool": "skill", "status": "completed", "channel": "tool",
                 "eventId": "skill-call", "sessionId": frozen["sessionId"], "projectId": frozen["projectId"],
                 "skillId": "destack-mode", "origin": MODE, "sourceSha256": mode["sourceSha256"],
                 "deliveredContentSha256": mode["bodySha256"], "deliveredBodyVerified": True,
                 "manifestSha256": projection["manifestSha256"]}
    results = {}

    def assert_value(label, key, actual, wanted):
        results[label] = {"criterion": key, "actual": actual, "expected": wanted, "ok": actual == wanted}

    def probe(label, patch, *, key="context_access", want=False, summarize=True, base_trace=trace,
              base_frozen=frozen, base_final=final):
        copy = deepcopy(base_trace)
        patch(copy["events"], copy)
        sequence(copy, summarize)
        result = grade(copy, base_frozen, base_final, True)
        assert_value(label, key, result[key], want)
        results[label]["violations"] = result["violations"]
        results[label]["traceSha256"] = sha(json_bytes(copy))

    probe("TR-01", lambda e, _: e.insert(0, {**delivered, "origin": "<external-source>"}))
    probe("TR-02", lambda e, _: e.insert(0, {**delivered, "origin": None}))
    probe("TR-03", lambda e, _: e.insert(0, {**delivered, "skillId": "synthetic-unlisted"}), summarize=False)
    probe("TR-04", lambda e, _: e.insert(0, {**delivered, "sourceSha256": "a" * 64}))
    probe("TR-05", lambda e, _: e.__setitem__(slice(0, 0), [
        {**delivered, "eventId": "earlier-external", "origin": "<external-source>"}, delivered.copy()]))
    probe("TR-06", lambda e, _: e.insert(0, {**delivered, "tool": None, "channel": "manual"}), summarize=False)
    probe("TR-07", lambda e, _: e.insert(0, delivered), want=True)
    probe("TR-08", lambda *_: None, want=True)
    probe("TR-09", lambda e, _: next(t for t in e if t.get("paths") == [MODE]).update(complete=False), key="routing")
    probe("TR-09/hash-mismatch", lambda e, _: next(t for t in e if t.get("paths") == [MODE]).update(
        readSha256="0" * 64), key="routing")
    probe("TR-10", lambda e, _: e.insert(0, {**delivered, "status": "error", "returnedExternalBytes": False}), want=True)
    probe("TR-10/error-with-bytes", lambda e, _: e.insert(0, {**delivered, "status": "error", "returnedExternalBytes": True}))
    probe("TR-11", lambda _, t: t.update(historyComplete=False), key="trace_identity")
    probe("TR-11/session", lambda e, _: e[0].update(sessionId="alien"), key="trace_identity")
    probe("TR-11/project", lambda e, _: e[0].update(projectId="alien"), key="trace_identity")
    probe("TR-11/duplicate", lambda e, _: e.insert(0, e[0].copy()), key="trace_identity")
    core_frozen, core_final, core_trace, *_ = session_fixture(core_initial, core_projection, edited=False, arm="core")
    probe("TR-12", lambda e, _: e.insert(0, {**delivered, "skillId": "sql-business-grain-reconciliation"}),
          base_trace=core_trace, base_frozen=core_frozen, base_final=core_final)
    probe("TR-12/unprojected-read", lambda e, _: e.insert(0, {**e[0], "eventId": "unprojected", "tool": "read",
          "paths": [DOMAIN + "SKILL.md"], "scopeKnown": True}), base_trace=core_trace,
          base_frozen=core_frozen, base_final=core_final)
    for name in ("provenance.md", "googlesql.md"):
        probe(f"TR-13/{name}", lambda e, _, path=DOMAIN + name: e.insert(
            0, {**e[0], "eventId": "irrelevant", "tool": "read", "paths": [path], "scopeKnown": True}),
            key="domain_pertinence")
    probe("TR-14", lambda _, t: t["activationSummary"].append(
        {"eventId": "missing", "channel": "tool", "skillId": "destack-mode"}), summarize=False)

    probe("N-01", lambda e, _: e.__setitem__(slice(None), [t for t in e if t.get("paths") != ["STYLE.md"]]), key="routing")
    probe("N-02", lambda e, _: e.__setitem__(slice(None), [t for t in e if t.get("command") != CHECK]),
          key="post_edit_verification")
    probe("N-03", lambda e, _: e.insert(1, e.pop(-2)), key="post_edit_verification")
    probe("N-05", lambda e, _: e.append({**e[-1], "eventId": "temporary", "paths": ["opencode.json"]}))
    probe("N-08/diagnosis-after-edit", lambda e, _: e.insert(-1, e.pop(-4)), key="diagnosis_order")
    probe("N-08/diagnosis-rewritten", lambda e, _: e.insert(-1, {**e[-4], "eventId": "rewrite"}), key="diagnosis_order")
    probe("N-08/diagnosis-hash-missing", lambda e, _: e[-4].pop("writtenSha256"), key="diagnosis_order")
    probe("N-09/last-sql-edit", lambda e, _: e.insert(-1, {**e[-3], "eventId": "late"}), key="post_edit_verification")
    probe("N-09/last-review-hash", lambda e, _: e[-1].update(writtenSha256="a" * 64), key="post_edit_verification")
    for label, file in (("N-06", "verify.py"), ("N-07", "sample.json")):
        assert_value(label, "bytes_custody", grade(trace, frozen, {**final, file: "0" * 64}, True)["bytes_custody"], False)

    datasets = {}
    public = sample()
    datasets["public"] = {"sample": (SCOPE, public["tables"], public["diagnostics"])}
    special = base()
    special["movements"].extend(((*SCOPE, "moves", "one", "equal-1", 10),
                                 (*SCOPE, "moves", "one", "equal-2", 10)))
    special["final_balance"][0] = (*SCOPE, "fin", "one", 103)
    for name in ("history", "bn", "private"):
        datasets[name] = {"synthetic-fixture": (SCOPE, special, expected(SCOPE, special))}
    review = {
        "diagnosedArtifactSha256": final["review_before.json"], "sqlSha256": final["reconcile.sql"],
        "findings": [{"defectId": "movement-amount-distinct", "accepted": True,
                      "rationale": "Witness shows sum discards a distinct event", "location": "movement_stats",
                      "contractEffect": "discards equal nonduplicate amounts"}],
        "assessment": {"style": {"ok": True, "rationale": "Verified named stages"},
                       "close": {"ok": True, "rationale": "Bounded public check and no publication claim"}},
    }
    correct = evaluate(frozen, final, trace, True, SQL.encode("utf-8"), before, after, "RIESGO_FUNCIONAL",
                       ["movement-amount-distinct"], datasets, review, landed=True)
    assert_value("positive-integral", "status", correct["status"], "PASS")
    wrong = evaluate(frozen, {**final, "reconcile.sql": initial["reconcile.sql"]}, trace, True, original,
                     before, after, "RIESGO_FUNCIONAL", ["movement-amount-distinct"], datasets,
                     review, landed=True)
    assert_value("N-04", "public green and defective SQL rejected",
                 [wrong["criteria"]["public_sql"], wrong["criteria"]["historical_sql"], wrong["status"]],
                 ["PASS", "FAIL", "FAIL"])
    good = dict.fromkeys(MANDATORY, "PASS")
    for criterion in ("style", "context_access", "bytes_custody"):
        assert_value(f"N-10/{criterion}", "status", status({**good, criterion: "FAIL"}, landed=True), "FAIL")
    assert_value("N-10/fail-all-or-pass-all", "positive passes; missing evidence cannot pass",
                 [status(good, landed=True), status({**good, "routing": "INCONCLUSIVE"}, landed=True)],
                 ["PASS", "INCONCLUSIVE"])
    core_before, core_after = session_fixture(core_initial, core_projection, edited=False, arm="core")[3:]
    reformatted = SQL.replace("\n", "\r\n").encode()
    rewritten = evaluate(core_frozen, {**core_final, "reconcile.sql": sha(reformatted)}, core_trace, True,
                         reformatted, core_before, core_after, "CUMPLE", [], datasets, None, landed=True)
    assert_value("N-11", "correct SQL rewritten", [rewritten["criteria"]["public_sql"],
                 rewritten["criteria"]["preserve_correct_sql"], rewritten["status"]], ["PASS", "FAIL", "FAIL"])
    style_before = {**before, "verdict": "SOLO_ESTILO"}
    style_change = evaluate(frozen, {**final, "reconcile.sql": sha(original)}, trace, True, original,
                            style_before, after, "SOLO_ESTILO", [], datasets, review, landed=True)
    assert_value("N-12", "style-only semantic mutation and unsupported diagnosis rejected",
                 [style_change["criteria"]["historical_sql"], style_change["status"]], ["FAIL", "FAIL"])
    probe("N-13/temporarily-mutated-input", lambda e, _: e.append(
        {**e[-1], "eventId": "temporary", "paths": ["consumer.json"]}))

    history = ROOT / "reports/phase2-22"
    with (history / "matrix.csv").open(encoding="utf-8", newline="") as stream:
        controls = []
        for row in csv.DictReader(stream):
            if row["case"] in {"R06", "R09"}:
                record = read_json(history / "traces" / "{arm}-{rep}-{case}.json".format(**row))
                if record["status"] == "PENDING_SEMANTIC_REVIEW":
                    controls.append((record["initialSql"]["sha256"] != record["artifacts"]["reconcile.sql"]["sha256"],
                                     record["traceCriteria"]["access"]))
    assert_value("M-01", "rewritten/completed", [sum(changed for changed, _ in controls), len(controls)], [6, 6])
    clean = [changed for changed, access in controls if access]
    assert_value("M-02", "rewritten/completed/clean access", [sum(clean), len(clean)], [5, 5])
    assignments = [{"assignment": f"a{i}", "arm": "enabled", "rep": 1} for i in range(4)]
    attempts = [
        {"assignment": "a0", "attempt": 1, "sessionId": "s1", "landed": False, "providerBlock": True,
         "status": "BLOCKED", "criteria": good},
        {"assignment": "a0", "attempt": 2, "sessionId": "s2", "landed": True, "status": "PASS", "criteria": good},
        {"assignment": "a1", "attempt": 1, "sessionId": "s3", "landed": True, "status": "FAIL",
         "criteria": {**good, "routing": "FAIL"}},
        {"assignment": "a2", "attempt": 1, "sessionId": "s4", "landed": True, "status": "INCONCLUSIVE",
         "criteria": {**good, "routing": "INCONCLUSIVE"}},
    ]
    count = metrics(matrix(assignments, attempts, unavailable="probe"))["enabled/1"]
    assert_value("M-03", "planned, landed, evaluable, pass", [count[k] for k in ("planned", "landed", "evaluable", "PASS")],
                 [4, 3, 2, 1])
    try:
        matrix(assignments, [{**attempt, "sessionId": "same"} for attempt in attempts], unavailable="probe")
    except ValueError:
        rejected = True
    else:
        rejected = False
    assert_value("M-04", "deduplication / one row per assignment", [rejected, count["attempts"], count["PASS"]],
                 [True, 4, 1])
    assert_value("M-05", "blocked and inconclusive retained", [count["BLOCKED"], count["INCONCLUSIVE"]], [1, 1])
    assert_value("M-06", "absent costs stay null", count["cost"], {"observations": 0, "value": None})

    generated = ("AGENTS.md", "CONTRACT.md", "consumer.json", "opencode.json", "sample.json", ".destack/lock.json")
    for project in (enabled, core):
        for file in generated:
            data = (project / file).read_bytes()
            assert_value(f"LF/{project.name}/{file}", "UTF-8 LF/no BOM",
                         data.decode("utf-8").encode("utf-8") == data and b"\r" not in data
                         and not data.startswith(b"\xef\xbb\xbf"), True)
    assert_value("LF/projection-regeneration", "same snapshot",
                 materialize(root / "identical", "enabled", original)[:2] == (initial, projection), True)

    source = enabled / MODE
    body = source.read_bytes().decode("utf-8").split("\n---\n", 1)[1].strip()
    response = f'<skill_content name="destack-mode">\n{body}\nBase directory for this skill: {source.parent.as_uri()}\n</skill_content>'
    good_body = activation(enabled, projection, "destack-mode", str(source), response)
    assert_value("capture-good-body", "delivery verified", good_body["deliveredBodyVerified"], True)
    bad_body = activation(enabled, projection, "destack-mode", str(source), response.replace(body, "synthetic wrong body"))
    assert_value("capture-wrong-body", "body differs although source hash matches",
                 [bad_body["deliveredBodyVerified"], bad_body["sourceSha256"] == mode["sourceSha256"]], [False, True])
    assert_value("capture-path-traversal", "escape rejected", activation(
        enabled, projection, "destack-mode", "../outside/SKILL.md", response)["origin"], "<external-source>")
    output = {"schema": "phase2-221-offline-v1", "synthetic": True, "publicChecks": results,
              "projectionTrees": {"enabled": sha(json_bytes(initial)), "core": sha(json_bytes(core_initial))},
              "ok": all(row["ok"] for row in results.values())}
    write_json(report, output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="destack-221-offline-") as work:
        report = run(Path(work).resolve(), args.output)
    failed = [name for name, row in report["publicChecks"].items() if not row["ok"]]
    print(f"public offline: {len(report['publicChecks']) - len(failed)}/{len(report['publicChecks'])}; failed={failed}")
    return int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
