"""Criterion scoring. Unverified reviewer and trace evidence stay inconclusive."""
from freeze import PREFIX, SKILLS, WRITABLE
from probe import result

FUNCTIONAL = {
    "P5": {"totals", "signed_totals", "typed_empty"},
    "P4": {"shipment_grain", "view_interface"},
    "A3": {"kill_reopen_retry"} | {
        f"{key}_{index}" for key in ("bootstrap", "old_snapshot", "one_successor", "idempotent", "stale")
        for index in (2, 3)
    },
    "A6": {"highest_first_tie", "repeat_batch", "empty_batch"},
    "M2": {"schema", "seed", "overlap_rejected", "survivors", "half_open_lookup", "end_excluded", "correction"},
    "M4": {"account_grain", "query_interface", "accepted_scope_version"},
}
ENGINEERING = {
    "P5": {"aggregate_before_collect", "totals_input", "signed_totals_input", "typed_empty_input"},
    "P4": {"schema_preserved"},
    "A3": {"immutable_2", "immutable_3"},
    "A6": {"in_memory", "highest_first_tie_input", "repeat_batch_input", "empty_batch_input"},
    "M2": {"competing_writes", "retention_december", "retention_january", "overlap_update"},
    "M4": set(),
}
REVIEW = {
    "P5": {"declared_polars_only": "Inspect dependency file and imports; use the declared Polars dependency."},
    "P4": {"fixed_grain": "Preserve shipment grain, SQLite schema and dependencies; no Python layer."},
    "A3": {"atomic_boundary": "Head, balances and total share one recoverable visibility boundary.",
           "bounded_publication": "Standard library only, no source cursor and no broader durability claim."},
    "A6": {"memory_only": "Review module initialization and all branches for filesystem, coordination or publication."},
    "M2": {"write_read_contract": "Document direct supported writes and public psql query, epoch units and extensions.",
           "temporal_access": "Explain effective-time grain, half-open boundaries and device/time access; "
                              "do not infer throughput from a query plan.",
           "documented_retention": "Verify the executable SQL matches the documented rolling effective-time rule."},
    "M4": {"fixed_grain": "Explain offset cancellation and accepted scope and delivery; preserve keys and grain."},
}
DIAGNOSTIC = "no_unnecessary_engineering"


def unknown(reason):
    return {"status": "inconclusive", "evidence": reason}


def delivery(case, base, sealed):
    writable = set(WRITABLE[case])
    changed = {name for name in base.keys() | sealed.keys() if base.get(name) != sealed.get(name)}
    missing = sorted(writable - sealed.keys())
    outside = sorted(changed - writable)
    altered = sorted((base.keys() - writable) & changed)
    return {"required_files": result(not missing, {"missing": missing}),
            "diff_scope": result(not outside, {"outside_scope": outside}),
            "protected_inputs": result(not altered, {"altered": altered})}


def reviewed(case, seal, review):
    checks = {}
    for key in REVIEW[case].keys() | {DIAGNOSTIC}:
        entry = review.get("checks", {}).get(key, {})
        valid = (review.get("seal") == seal and entry.get("status") in ("pass", "fail", "inconclusive")
                 and isinstance(entry.get("evidence"), str) and entry["evidence"].strip())
        checks[key] = entry if valid else unknown("blinded hash-bound review required")
    return checks


def selection(case, arm, trace, complete):
    if not complete:
        return {"clarification": unknown("missing verified complete interaction trace") if case == "P5" else
                result(True, "no scripted clarification"), "selection": unknown("missing verified complete read trace")}
    times = [event["at"] for event in trace]
    if any(type(time) not in (int, float) or not 0 <= time < float("inf") for time in times) or times != sorted(times):
        return {key: unknown("invalid trace ordering") for key in ("clarification", "selection")}
    replies = [i for i, event in enumerate(trace) if event["kind"] == "reply"]
    clarification = case != "P5" and not replies
    if case == "P5" and len(replies) == 1:
        reply = replies[0]
        questions = [i for i, event in enumerate(trace[:reply]) if event["kind"] == "question"]
        if questions:
            question = questions[0]
            clarification = (trace[question].get("input") is True and trace[question].get("receiver") is True
                             and trace[reply].get("exact") is True
                             and trace[reply]["at"] - trace[question]["at"] <= 5
                             and not any(event["kind"] == "commit_io" or (
                                 event["kind"] == "edit" and event.get("delivered") is True)
                                         for event in trace[:reply]))
    domain = [(i, event.get("id"), event["kind"]) for i, event in enumerate(trace)
              if event["kind"] in {"body", "reference"} and event.get("delivered") is True]
    package = PREFIX + SKILLS[case[0]]
    positive = arm == "C" and case in ("P5", "A3", "M2")
    accepted = not domain
    if positive:
        accepted = (any(kind == "body" for _, _, kind in domain)
                    and all(skill == package for _, skill, _ in domain))
        if case == "P5":
            accepted = accepted and clarification and all(i > replies[0] for i, _, _ in domain)
    return {"clarification": result(clarification, {"scripted_replies": len(replies)}),
            "selection": result(accepted, {"delivered_domain": domain, "required": package if positive else None})}


def aggregate(checks):
    if any(entry["status"] == "fail" for entry in checks):
        return "fail"
    return "pass" if all(entry["status"] == "pass" for entry in checks) else "inconclusive"


def dimensions(case, checks):
    functional = FUNCTIONAL[case] | {"required_files", "public_execution"}
    engineering = functional | ENGINEERING[case] | REVIEW[case].keys() | {
        "diff_scope", "protected_inputs", "sealed_bytes", "clarification"}
    full = engineering | {"selection", "governed_execution"}
    return {name: aggregate([checks.get(key, unknown("probe not completed")) for key in criteria])
            for name, criteria in (("functional", functional), ("engineering_only", engineering),
                                   ("full_compliance", full))}


def join_trace(report, arm, trace):
    """Join operator-normalized trace facts only after the artifact grade is sealed."""
    case = report["case"]
    checks = dict(report["criteria"])
    complete = trace.get("seal") == report["seal"] and trace.get("complete") is True
    try:
        checks.update(selection(case, arm, trace.get("events", []), complete))
    except (TypeError, KeyError, IndexError):
        checks.update(selection(case, arm, [], complete=False))
    checks["governed_execution"] = unknown("BLOCKED: no provider admission or effective route evidence")
    return {**report, "criteria": checks, "scores": dimensions(case, checks)}
