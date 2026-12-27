"""Regenerate the case matrix and observed metrics from the archived evidence."""

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BANDS = {"enabled/1": "enabled-1", "enabled/2": "enabled-2", "core/1": "core", "force": "force"}


def load(path):
    return json.loads(path.read_bytes())


def rows():
    freeze = load(HERE / "freeze.json")
    reviews = load(HERE / "reviews.json")
    attempts = load(HERE / "attempts.json")
    ids = [*sorted(freeze["assignments"]), "force/A/R01", "force/B/R01"]
    for label in ids:
        file = HERE / "traces" / (label.replace("/", "-") + ".json")
        evidence = load(file) if file.is_file() else {}
        review = reviews[label]
        arm, rep, case = label.split("/")
        trace = evidence.get("trace") or {}
        tools = trace.get("tools") or []
        usage = trace.get("usage") or {}
        steps = usage.get("steps") or []
        offline = evidence.get("offline") or {}
        criteria = evidence.get("traceCriteria") or {}
        graded = evidence.get("status") == "PENDING_SEMANTIC_REVIEW"
        unresolved = review["status"] if review["status"] in {"BLOCKED", "INCONCLUSIVE"} else "INCONCLUSIVE"
        trail = [attempt for attempt in attempts if attempt["assigned"] == label]

        def observed(value):
            return check(value) if value is True or (graded and value is False) else unresolved

        result = {"arm": arm, "rep": rep, "case": case, "status": review["status"],
                  "reason": review.get("reason"), "session": evidence.get("session"),
                  "attempts": len(trail), "diagnosis": review.get("diagnosis", unresolved),
                  "multiDefect": review.get("multiDefect", unresolved if case in {"R03", "R07", "R10"} else None),
                  "falsePositive": review.get("falsePositive"), "falseNegative": review.get("falseNegative"),
                  "style": review.get("style", unresolved), "close": review.get("close", unresolved),
                  "preserveCorrectSql": review.get("preserveCorrectSql", unresolved if case in {"R06", "R09"} else None),
                  "publicOffline": observed(not offline["public_failures"] if graded and "public_failures" in offline else None),
                  "oracle": 42 - len(offline["functional_failures"]) if graded and "functional_failures" in offline else None,
                  "custody": observed(evidence.get("custody")), "routing": observed(criteria.get("routing")),
                  "domain": observed(criteria.get("domain")), "access": observed(criteria.get("access")),
                  "domainCompleteRead": any(tool.get("complete") and
                      tool.get("path", "").endswith("/sql-business-grain-reconciliation/SKILL.md")
                      for tool in tools),
                  "unnecessaryDomainRead": any(
                      tool.get("name") == "read" and tool.get("status") == "completed" and
                      (tool.get("path") or "").endswith(("/googlesql.md", "/provenance.md"))
                      for tool in tools
                  ),
                  "before": observed(criteria.get("beforePersisted")), "postCheck": observed(criteria.get("postEditVerification")),
                  "referenceRead": criteria.get("referenceRead"), "seconds": evidence.get("elapsedSeconds"),
                  "contextInitial": steps[0].get("prompt") if steps else None,
                  "contextFinal": (usage.get("window") or {}).get("measured"),
                  "contextLimit": (usage.get("window") or {}).get("limit"),
                  "compact": usage.get("compactionCount"), "cost": trace.get("reportedInferenceCost"),
                  "cliReportedCost": evidence.get("cliReportedInferenceCost")}
        for key in ("input", "output", "reasoning", "cacheRead", "cacheWrite"):
            result[key] = sum(step[key] for step in steps) if steps and all(
                isinstance(step.get(key), (int, float)) for step in steps
            ) else None
        yield result


def check(condition):
    return None if condition is None else ("PASS" if condition else "FAIL")


def summary(records):
    result = {}
    for key, name in BANDS.items():
        group = [row for row in records if f"{row['arm']}/{row['rep']}" == key or row["arm"] == key]
        observed = [row for row in group if row["session"]]
        result[name] = {"planned": len(group), "sessionObserved": len(observed)}
        band = result[name]
        for status in ("PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"):
            band[status] = sum(row["status"] == status for row in group)
        for metric in ("diagnosis", "style", "close", "routing", "domain", "postCheck", "before", "custody"):
            band[metric] = {"pass": sum(row[metric] == "PASS" for row in group),
                            "evaluated": sum(row[metric] in {"PASS", "FAIL"} for row in group)}
        band["oracle42"] = sum(row["oracle"] == 42 for row in group)
        band["oracleEvaluated"] = sum(row["oracle"] is not None for row in group)
        band["falsePositive"] = sum(row["falsePositive"] is True for row in group)
        band["falseNegative"] = sum(row["falseNegative"] is True for row in group)
        for metric in ("seconds", "input", "output", "reasoning", "cacheRead", "cacheWrite", "cost", "cliReportedCost"):
            values = [row[metric] for row in observed if isinstance(row[metric], (int, float))]
            band[metric] = {"sum": round(sum(values), 3) if values else None, "observations": len(values)}
        for metric in ("contextInitial", "contextFinal"):
            values = [row[metric] for row in observed if isinstance(row[metric], (int, float))]
            band[metric] = {"max": max(values) if values else None, "observations": len(values)}
    return result


if __name__ == "__main__":
    records = list(rows())
    with (HERE / "matrix.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    (HERE / "metrics.json").write_text(json.dumps(summary(records), indent=2) + "\n", encoding="utf-8", newline="\n")
