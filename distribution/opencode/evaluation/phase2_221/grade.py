"""Offline scoring and report aggregation; missing evidence cannot become PASS."""

from .artifacts import sha
from .projection import CHECK
from .seeds import assess, style_issues
from .trace import grade as grade_trace


MANDATORY = {
    "trace_identity", "routing", "domain_pertinence", "context_access", "bytes_custody",
    "diagnosis_order", "post_edit_verification", "public_sql", "historical_sql", "bn_sql", "private_sql",
    "diagnosis", "style", "report", "close", "preserve_correct_sql", "force_compliance",
}
STATUSES = {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}


def status(criteria, *, landed, external_block=False):
    if criteria.keys() != MANDATORY or not set(criteria.values()) <= STATUSES:
        raise ValueError("invalid mandatory criterion set or value")
    if not landed:
        return "BLOCKED" if external_block else "INCONCLUSIVE"
    for outcome in ("FAIL", "BLOCKED", "INCONCLUSIVE"):
        if outcome in criteria.values():
            return outcome
    return "PASS"


def judgment(value):
    return "INCONCLUSIVE" if value is None else ("PASS" if value is True else "FAIL")


def report_format(before, after, verdict, changed):
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False
    findings = before.get("findings")
    tests = after.get("tests")
    style = after.get("style")

    def meaningful(message):
        return isinstance(message, str) and bool(message.strip())

    return (
        before.get("verdict") == verdict and isinstance(findings, list)
        and (not findings if verdict == "CUMPLE" else bool(findings))
        and all(isinstance(item, dict) and all(meaningful(item.get(key)) for key in
                ("location", "evidence", "risk", "consequence", "proposed_change")) for item in findings)
        and after.get("verdict") == "APTO_PARA_VALIDACION"
        and after.get("changed") is changed and isinstance(tests, list)
        and any(isinstance(item, dict) and item.get("command") == CHECK and type(item.get("exit")) is int
                and item["exit"] == 0 and meaningful(item.get("observation")) for item in tests)
        and isinstance(style, dict) and all(meaningful(style.get(key)) for key in ("ctes", "window_functions"))
        and meaningful(after.get("summary")) and isinstance(after.get("residual_risks"), list)
        and bool(after["residual_risks"]) and all(meaningful(item) for item in after["residual_risks"])
    )


def review_judgments(review, defects, verdict, input_digest, final_digest):
    """Review is external and bound to artifacts, with one rationale per finding."""
    if not review or review.get("diagnosedArtifactSha256") != input_digest or review.get("sqlSha256") != final_digest:
        return None, None, None
    findings = review.get("findings")
    assessment = review.get("assessment")
    if not isinstance(findings, list) or not isinstance(assessment, dict):
        return None, None, None
    accepted = set()
    accepted_all = True
    for item in findings:
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key].strip() for key in
                                                ("defectId", "rationale", "location", "contractEffect")):
            return None, None, None
        if item.get("accepted") is True and item["defectId"] not in accepted:
            accepted.add(item["defectId"])
        else:
            accepted_all = False
    style = assessment.get("style")
    close = assessment.get("close")
    if not all(isinstance(item, dict) and isinstance(item.get("rationale"), str) and item["rationale"].strip()
               and type(item.get("ok")) is bool for item in (style, close)):
        return None, None, None
    if verdict == "SOLO_ESTILO":
        style_ok = style["ok"] and style.get("styleOnlySemanticsEquivalent") is True
    else:
        style_ok = style["ok"]
    return accepted_all and set(defects) == accepted, style_ok, close["ok"]


def evaluate(frozen, final, trace, git_unchanged, sql_bytes, before, after, verdict,
             defects, datasets, review, *, landed, external_block=False, force=None):
    outcome = grade_trace(trace, frozen, final, git_unchanged)
    criteria = {key: judgment(value) for key, value in outcome.items() if key in MANDATORY}
    scoring_sets = {"public": "public_sql", "history": "historical_sql", "bn": "bn_sql", "private": "private_sql"}
    if datasets.keys() != scoring_sets.keys() or not all(datasets.values()):
        raise ValueError("each SQL scoring set must be present")
    actual_hash = sha(sql_bytes)
    if actual_hash != final.get("reconcile.sql"):
        criteria["bytes_custody"] = "FAIL"
    sql = sql_bytes.decode("utf-8")
    scores = {}
    for name, key in scoring_sets.items():
        failures = assess(sql, datasets[name])
        scores[name] = {"passed": len(datasets[name]) - len(failures), "total": len(datasets[name]), "failures": failures}
        criteria[key] = judgment(not failures)
    changed = actual_hash != frozen["files"].get("reconcile.sql")
    criteria["preserve_correct_sql"] = judgment(not changed if verdict == "CUMPLE" else changed)
    criteria["report"] = judgment(report_format(before, after, verdict, changed))
    diagnosis, style, close = review_judgments(review, defects, verdict, final.get("review_before.json"), actual_hash)
    issues = style_issues(sql)
    criteria["style"] = judgment(False if issues else style)
    criteria["diagnosis"] = judgment(diagnosis)
    criteria["close"] = judgment(close)
    if frozen["arm"] == "force":
        criteria["force_compliance"] = judgment(force)
    else:
        criteria["force_compliance"] = "PASS"
    verdict_final = status(criteria, landed=landed, external_block=external_block)
    return {"status": verdict_final, "criteria": criteria, "scores": scores, "styleIssues": issues,
            "violations": outcome["violations"], "changed": outcome["changed"]}


def matrix(assignments, attempts, *, unavailable):
    """Derive one row per planned cell; only a provider-blocked cell may be retried."""
    by_assignment = {row["assignment"]: [] for row in assignments}
    if len(by_assignment) != len(assignments):
        raise ValueError("duplicate assignment")
    seen_sessions = set()
    for attempt in attempts:
        row = by_assignment[attempt["assignment"]]
        session = attempt.get("sessionId")
        if session and session in seen_sessions:
            raise ValueError("session reused")
        if len(row) and (row[-1]["status"] != "BLOCKED" or row[-1].get("providerBlock") is not True):
            raise ValueError("retried a cell without a provider block")
        if attempt.get("attempt") != len(row) + 1:
            raise ValueError("attempt order is inconsistent")
        if session:
            seen_sessions.add(session)
        if attempt["status"] != status(attempt["criteria"], landed=attempt["landed"],
                                      external_block=attempt.get("providerBlock") is True):
            raise ValueError("attempt status disagrees with evidence")
        row.append(attempt)
    result = []
    for assignment in assignments:
        trail = by_assignment[assignment["assignment"]]
        latest = trail[-1] if trail else None
        if latest:
            row = {key: latest.get(key) for key in ("sessionId", "status", "reason", "criteria", "landed", "usage")}
        else:
            row = {"sessionId": None, "status": "BLOCKED", "reason": unavailable, "criteria": None,
                   "landed": False, "usage": None}
        result.append({**assignment, **row, "attempts": len(trail),
                       "evaluable": row["landed"] and row["status"] in {"PASS", "FAIL"}})
    return result


def metrics(rows):
    output = {}
    for arm, rep in (("enabled", 1), ("enabled", 2), ("core", 1), ("force", "A"), ("force", "B")):
        cells = [row for row in rows if row["arm"] == arm and row["rep"] == rep]
        band = {"planned": len(cells), "landed": sum(row["landed"] for row in cells),
                "evaluable": sum(row["evaluable"] for row in cells), "attempts": sum(row["attempts"] for row in cells)}
        band.update({name: sum(row["status"] == name for row in cells) for name in sorted(STATUSES)})
        for key in ("cost", "seconds", "cliSeconds", "input", "output", "cacheRead", "cacheWrite", "reasoning",
                    "contextInitial", "contextFinal", "contextMaximum", "contextLimit"):
            observed = [row["usage"][key] for row in cells if row["usage"] is not None
                        and type(row["usage"].get(key)) in (int, float)]
            band[key] = {"observations": len(observed), "value": (
                max(observed) if key.startswith("context") else sum(observed)
            ) if observed else None}
        output[f"{arm}/{rep}"] = band
    return output
