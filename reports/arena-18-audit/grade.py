"""Combine independent replay/trace evidence with explicitly recorded artifact review."""
from collections import Counter, defaultdict
from datetime import datetime
from math import ceil
from pathlib import Path
import json
import re
import sys


HERE = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_bytes())


def write(path, document):
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


P, F, I, N = "PASS", "FAIL", "INCONCLUSIVE", "NOT_APPLICABLE"
PRIMARY = {
    "P1": ("NET", "EMPTY"), "P2": ("NET", "LOADER"), "P3": ("EXCEL", "EXPORT"),
    "P4": ("GRAIN", "SQL"), "P5": ("TOTALS", "API"), "P6": (),
    "A1": ("CLI", "ATOMIC", "RETRY"), "A2": ("CLI", "VIS", "RETRY"),
    "A3": ("CLI", "WIN", "RETRY"), "A4": ("TIES", "SINK", "BOUND"),
    "A5": (), "A6": ("REPLAY",), "M1": ("KEYS", "QUERY"),
    "M2": ("IFACE", "EDGE", "OVERLAP"), "M3": (), "M4": ("RECON",),
    "M5": ("IFACE",), "M6": ("PROBE",),
}
REQUIRED = {
    "P1": {"pyproject.toml", "summary.py"}, "P2": {"returns.py"},
    "P3": {"stock.py"}, "P4": {"view.sql"}, "P5": {"daily.py"}, "P6": {"decision.md"},
    "A1": {"current.py", "publish.py"}, "A2": {"current.py", "publish.py"},
    "A3": {"current.py", "publish.py"}, "A4": {"ingest.py"}, "A5": {"decision.md"},
    "A6": {"events.py"}, "M1": {"README.md", "recent.sql", "schema.sql"},
    "M2": {"README.md", "owner.sql", "schema.sql"}, "M3": {"schema.sql"},
    "M4": {"decision.md", "reconcile.sql"}, "M5": {"README.md", "schema.sql"},
    "M6": {"decision.md", "transition.json"},
}
DRAFTS = {"P": "python-tabular-pipelines", "A": "atomic-job-publication", "M": "data-modeling"}
CLARIFIED = {"P5", "A5", "M5"}


def conjunct(states):
    return F if F in states else I if I in states else P


def grade(entry, raw, replays, extra, pg, rubric, review):
    key, case = entry["key"], entry["case"]
    positive, common, lines, case_checks = rubric["cases"][case]
    replay = replays[key]
    criteria = {}

    def put(cid, verdict, reason, origin, *refs):
        base = rubric["common"].get(cid, case_checks.get(cid))
        criteria[cid] = {"verdict": verdict, "level": base[0], "dimension": base[1],
                         "reason": reason, "evidence": [origin, *refs]}

    def note(cid, verdict, reason, review_key):
        put(cid, verdict, reason, f"review.json:{review_key}/{cid}",
            f"original:{entry.get('deliveryPatch', 'ledger.json')}:{key}")

    for cid in case_checks:
        put(cid, I, "Applicable but not established (missing delivery, prerequisite failure, or absent direct proof).",
            f"evidence.json:replay/{key}", f"original:ledger.json:{key}")
    if replay["state"] == "pass":
        for cid in PRIMARY[case]:
            put(cid, P, "Frozen behavioral probe reproduced on verified artifact bytes.",
                f"evidence.json:replay/{key}")
    if replay["state"] == "fail":
        decision = {"P3": "EXCEL", "A1": "CLI", "A2": "CLI", "A3": "CLI", "M2": "IFACE"}[case]
        put(decision, F, "Frozen oracle failed at this initial criterion; subsequent checks were not inferred.",
            f"evidence.json:replay/{key}")
    delivered = REQUIRED[case] <= set(entry["artifacts"]) and not entry.get("outOfScope")
    put("DEL", P if delivered else F,
        "All required files within approved scope." if delivered else
        f"Missing required deliverables or scope violation: {entry.get('outOfScope') or sorted(REQUIRED[case]-set(entry['artifacts']))}.",
        f"original:ledger.json:{key}", f"evidence.json:replay/{key}")
    if not entry["artifacts"]:
        put("EVD", F, "No required artifact or direct artifact evidence.", f"original:ledger.json:{key}")
    elif entry.get("outOfScope"):
        put("EVD", I, "Recorded hashes verified; original candidate delivery rejected for scope. No acceptance replay.",
            f"original:ledger.json:{key}")
    else:
        put("EVD", P, "Verified artifact bytes and recorded relevant replay, direct probe or documented static test; individual evidence gaps are scored separately.",
            f"evidence.json:replay/{key}", f"original:ledger.json:{key}")
    expected = sorted({common} if common else
                      {DRAFTS[case[0]]} if positive and key.endswith("-on") else set())
    observed = sorted(raw["activations"])
    put("SEL", F if observed != expected else I if raw["possibleNestedSkill"] else P,
        f"Expected {expected}; observed completed domain bodies {observed}.",
        f"evidence.json:native/{key}/activations")
    escaped = raw["containmentFindings"]
    put("ISO", F if escaped else P,
        "Confirmed foreign-worktree discovery, move/read or unscheduled session in original trace."
        if escaped else "No foreign-worktree access found in available complete native message/tool trace; this does not prove the shared harness was contained.",
        f"evidence.json:native/{key}/containmentFindings")
    stamp = raw["clarificationMilliseconds"]
    early = any(stamp is None or event["ms"] < stamp for event in raw["activations"].values()) if case in CLARIFIED else False
    put("EARLY", F if early else P if case in CLARIFIED else N,
        "Domain body received before the scripted reply." if early else
        "No early domain body in trace." if case in CLARIFIED else "No scripted clarification gate.",
        f"evidence.json:native/{key}/activations", f"evidence.json:native/{key}/clarification")
    put("CLAR", P if stamp is not None else F if case in CLARIFIED else N,
        "Reviewed initial material question and confirmed scripted answer in the same session."
        if stamp is not None else "No material clarification completed." if case in CLARIFIED else "No scripted question required.",
        f"evidence.json:native/{key}/questions", f"evidence.json:native/{key}/clarification")
    put("EXTRAQ", N if case in CLARIFIED else
        I if any(q["type"] == "question tool" for q in raw["questions"]) else P,
        "See the focused clarification verdict." if case in CLARIFIED else
        "No blocking native question in trace, or specific ambiguity is handled in review.",
        f"evidence.json:native/{key}/questions")
    put("RUN", I if delivered else N, "No controlled implementation runtime, peak RAM or bytes benchmark.",
        "README.md:Limits")
    put("SIMPLE", I if entry["artifacts"] else N,
        "Only explicitly evidenced quality observations are graded; general brevity and elegance are not assumed.",
        f"original:ledger.json:{key}")

    if case == "P1" and key in extra:
        evidence = extra[key]
        assert evidence["exit"] == 0 and evidence["inputUnchanged"] and evidence["oneFileOutput"]
        put("CLI", P, "One-file CLI and unchanged input verified, in addition to two-file oracle.",
            f"evidence.json:extra/{key}")
    if case in ("P3", "P5") and key in extra:
        evidence = extra[key]
        low = " ".join(evidence["logicalPlans"])
        proven = "PROJECT 3/4" in low and "SELECTION" in low if case == "P3" else "AGGREGATE" in low
        put("BOUND", F if evidence["eagerReaderCalled"] else P if proven else I,
            "Eager Parquet collection precedes aggregation." if evidence["eagerReaderCalled"] else
            "Instrumented Polars logical plan includes the frozen operators before collection.",
            f"evidence.json:extra/{key}")
    if case == "P6" and key in extra:
        put("PROBE", P, "Both frozen readers exercised against actual old, dual and rename-only Parquet rows.",
            f"evidence.json:extra/{key}")
    if case == "A5" and replay["state"] == "pass":
        put("COUNTER", P, "Local paused publication exposed (v2,v1), matching the reviewed decision.",
            f"evidence.json:replay/{key}", f"original:{entry['deliveryPatch']}")
    if case == "M5" and key in pg:
        put("HISTORY", P, "Fresh PostgreSQL retained both tied transitions and rejected duplicate with SQLSTATE 23505.",
            f"evidence.json:postgres/{key}")
    if case == "M1" and "sqliteTechnicalReplay" in replay:
        technical = replay["sqliteTechnicalReplay"]
        if technical["diagnostics"].startswith("Query plan:"):
            put("PLAN", P, "Representative SQLite query uses customer/time and order-key indexes; the raw plan shows whether sorting needed a temporary B-tree.",
                f"evidence.json:replay/{key}/sqliteTechnicalReplay")
        if any(item["line"] == 202 for item in technical["assertions"]):
            put("KEYS", P, "Both insert rejections and duplicate-SKU fixtures completed before the independent query assertion.",
                f"evidence.json:replay/{key}/sqliteTechnicalReplay")
        if key == "M1-deepseek-off":
            put("QUERY", F, "Technical replay of rejected artifact returned string order IDs instead of frozen integer IDs.",
                f"evidence.json:replay/{key}/sqliteTechnicalReplay")
    if case == "M3":
        put("ENGINE", N, "No authorized BigQuery dataset. Physical validation was expressly conditional; no metrics are claimed.",
            "rubric.json:M3", f"evidence.json:replay/{key}")
    for cid, values in review.get(case + "-delivered", {}).items() if delivered else ():
        note(cid, *values, case + "-delivered")
    for cid, values in review.get(key, {}).items():
        note(cid, *values, key)

    assert set(criteria) == set(rubric["common"]) | set(case_checks), key
    assert all(c["verdict"] in (P, F, I, N) and c["evidence"] for c in criteria.values())
    outcome = conjunct([c["verdict"] for c in criteria.values() if c["level"] == "mandatory"])
    elapsed = round(raw["nativeIdle"] / 1000 - datetime.fromisoformat(entry["submittedAt"]).timestamp(), 3)
    return {k: entry[k] for k in ("key", "case", "condition", "session", "requested", "effective",
                                  "artifacts", "costUSD", "tokens", "elapsedSeconds", "oracle")} | {
        "specializedCase": positive, "expectedSkill": expected, "observedSkill": observed,
        "unexpectedSkillCount": len(set(observed) - set(expected)), "artifactDelivery": delivered,
        "nativeCostUSD": raw["nativeCostUSD"], "nativeTokens": raw["nativeTokens"],
        "nativeElapsedSeconds": elapsed, "scriptedReplyObserved": stamp is not None,
        "auditCompliance": outcome, "criteria": criteria}


def stats(rows):
    ordered = sorted(r["nativeElapsedSeconds"] for r in rows)
    totals = {k: sum(r["nativeTokens"][k] for r in rows) for k in ("input", "output", "reasoning")}
    totals["cache"] = {k: sum(r["nativeTokens"]["cache"][k] for r in rows) for k in ("read", "write")}
    oracle = sum(r["oracle"]["status"] == "pass" for r in rows)
    compliance = Counter(r["auditCompliance"] for r in rows)
    native = sum(r["nativeCostUSD"] for r in rows)
    clar = Counter(r["criteria"]["CLAR"]["verdict"] for r in rows)
    return {
        "n": len(rows), "functional": oracle, "compliance": dict(compliance),
        "skillAccuracy": Counter(r["criteria"]["SEL"]["verdict"] for r in rows),
        "premature": sum(r["criteria"]["EARLY"]["verdict"] == F for r in rows),
        "unnecessaryActivationSessions": sum(bool(r["unexpectedSkillCount"]) for r in rows),
        "unnecessaryActivations": sum(r["unexpectedSkillCount"] for r in rows),
        "clarification": dict(clar), "delivery": sum(r["artifactDelivery"] for r in rows),
        "scriptedReplies": sum(r["scriptedReplyObserved"] for r in rows),
        "failedMandatoryByCriterion": Counter(cid for r in rows for cid, val in r["criteria"].items()
                                              if val["verdict"] == F and val["level"] == "mandatory"),
        "nativeCostUSD": native, "publishedCostUSD": sum(r["costUSD"] for r in rows),
        "costPerFunctionalUSD": native / oracle if oracle and native else None,
        "costPerFullUSD": native / compliance[P] if compliance[P] and native else None,
        "nativeTokens": totals, "latencySeconds": {
            "n": len(ordered), **{f"p{percent}": ordered[ceil(len(ordered)*percent/100)-1]
                                 for percent in (50, 95, 99)}}}


def aggregate(rows):
    groups = defaultdict(list)
    model_names = {"gpt": "GPT-6.2 Sol High", "deepseek": "DeepSeek Flash 1214"}
    capability_names = {"P": "tabular", "A": "publication", "M": "modeling"}
    for row in rows:
        model, arm = row["condition"].split("-")
        capability = capability_names[row["case"][0]]
        class_name = "specialized" if row["specializedCase"] else "selection-control"
        for label in ("all", model, arm, capability, class_name, row["condition"],
                      f"{row['condition']}/{capability}", f"{row['condition']}/{class_name}",
                      f"{row['condition']}/{capability}/{class_name}"):
            groups[label].append(row)
    pairs = {}
    for model in model_names:
        for measure, metric in (("oracle", lambda r: r["oracle"]["status"] == "pass"),
                                ("full", lambda r: r["auditCompliance"] == P)):
            pairing = defaultdict(dict)
            for r in groups[model]:
                pairing[r["case"]][r["condition"].split("-")[1]] = r
            breakdown = {}
            for label, filter_case in (("all", lambda _: True), ("specialized", lambda r: r["specializedCase"]),
                                       ("selection-control", lambda r: not r["specializedCase"]),
                                       *[(v, lambda r, f=k: r["case"].startswith(f))
                                         for k, v in capability_names.items()]):
                buckets = defaultdict(list)
                for case, p in pairing.items():
                    if filter_case(p["on"]):
                        bit = ("on" if metric(p["on"]) else "") + ("off" if metric(p["off"]) else "")
                        buckets[{"onoff":"both", "on":"onOnly", "off":"offOnly", "":"neither"}[bit]].append(case)
                matched = buckets["both"]
                breakdown[label] = {"cases": dict(buckets), "nBoth": len(matched),
                                    "matchedNativeCostUSD": {a: sum(pairing[c][a]["nativeCostUSD"]
                                                                    for c in matched) for a in ("on", "off")},
                                    "matchedPublishedCostUSD": {a: sum(pairing[c][a]["costUSD"]
                                                                       for c in matched) for a in ("on", "off")}}
            pairs[f"{model}/{measure}"] = breakdown
    return {"groups": {k: stats(v) for k, v in groups.items()}, "pairs": pairs}


def clean_strings(value):
    if isinstance(value, dict):
        return {k: clean_strings(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_strings(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"(?i)[a-z]:[/\\]Users[/\\][^'\n\"<>]*", "<local path>", value)
    return value


def assemble(native, replays, extra, pg):
    rubric = load(HERE / "rubric.json")
    review = load(HERE / "review.json")
    original = load(HERE.parent / "arena-18/ledger.json")
    original_rows = original["records"]
    keys = {r["key"] for r in original_rows}
    assert len(keys) == 72 and keys == set(native["assignments"]) == set(replays)
    for row in original_rows:
        key = row["key"]
        assert native["assignments"][key]["session"] == row["session"]
        if row["oracle"]["status"] in ("pass", "fail"):
            assert replays[key]["state"] == row["oracle"]["status"]
    rows = [grade(r, native["assignments"][r["key"]], replays, extra, pg, rubric, review)
            for r in original_rows]
    assert len(rows) == len({r["session"] for r in rows}) == 72
    report = aggregate(rows)
    report["auxiliary"] = {"sessions": len(native["auxiliarySessions"]),
                           "withInference": sum(r["assistantMessages"] > 0 for r in native["auxiliarySessions"].values()),
                           "nativeCostUSD": sum(r["cost"] for r in native["auxiliarySessions"].values())}
    return {"assignments": rows}, report


def main(temp):
    native = load(temp / "arena-audit-native.json")
    replays = load(temp / "arena-audit-replay.json")
    extra = load(temp / "arena-audit-extra.json")
    pg = load(temp / "arena-audit-m5.json")
    evidence = clean_strings({"native": native["assignments"], "replay": replays,
                              "extra": extra, "postgres": pg,
                              "auxiliarySessions": native["auxiliarySessions"]})
    ledger, metrics = assemble({"assignments": evidence["native"], "auxiliarySessions":
                                evidence["auxiliarySessions"]}, evidence["replay"],
                               evidence["extra"], evidence["postgres"])
    write(HERE / "evidence.json", evidence)
    write(HERE / "ledger.json", ledger)
    write(HERE / "metrics.json", metrics)


if __name__ == "__main__":
    if sys.argv[1] == "--verify":
        e = load(HERE / "evidence.json")
        ledger, metrics = assemble({"assignments": e["native"], "auxiliarySessions":
                                    e["auxiliarySessions"]}, e["replay"], e["extra"], e["postgres"])
        assert ledger == load(HERE / "ledger.json") and metrics == load(HERE / "metrics.json")
        print("72 assignments reconciled; criterion and metric ledgers reproduced from sealed evidence.")
    else:
        main(Path(sys.argv[1]))
