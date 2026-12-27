"""Replay frozen candidate evidence without inference; emit one row per assignment."""

import argparse
from difflib import unified_diff
from pathlib import Path

from .artifacts import read_json, sha, write_json
from .freeze import private_package
from .grade import MANDATORY, evaluate, matrix, metrics
from .run_trials import datasets, safe_json, safe_text
from .seeds import FAMILIES


def replay(state, package, output, reviews):
    lock_path = state / "freeze.json"
    lock = read_json(lock_path)
    if private_package(package) != lock["packageSha256"]:
        raise ValueError("package custody mismatch")
    assignments = lock["assignments"]
    by_cell = {row["assignment"]: row for row in assignments}
    if len(assignments) != len(by_cell) or len(assignments) != 38:
        raise ValueError("invalid freeze assignment count")
    tests = datasets(package)
    key = read_json(package / "key.json")
    results = []
    output.mkdir()
    trace_root = output / "traces"
    trace_root.mkdir()
    for index, assignment in enumerate(assignments, 1):
        campaign = state / "attempts" / assignment["assignment"].replace("/", "-")
        for folder in sorted(campaign.glob("*/sanitized.json")):
            result = read_json(folder)
            folder = folder.parent
            row_id = assignment["assignment"]
            if result["assignment"] != row_id:
                raise ValueError("attempt was written to the wrong assignment")
            for filename, digest in result.get("raw", {}).items():
                if sha((folder / filename).read_bytes()) != digest:
                    raise ValueError("raw evidence hash mismatch")
            review = reviews.get(row_id)
            criteria = dict.fromkeys(MANDATORY, "INCONCLUSIVE")
            if (folder / "grade-input.json").is_file():
                inputs = read_json(folder / "grade-input.json")
                if inputs["frozen"]["files"] != assignment["files"] or inputs["frozen"]["projection"] != assignment["projection"]:
                    raise ValueError("candidate input differs from the assignment lock")
                sql = (folder / "final.sql").read_bytes()
                initial_sql = (folder / "initial.sql").read_bytes()
                if sha(initial_sql) != assignment["files"]["reconcile.sql"] or sha(sql) != inputs["final"]["reconcile.sql"]:
                    raise ValueError("SQL evidence changed")
                response = (folder / "response.txt").read_text(encoding="utf-8")
                family = key[assignment["seed"]]
                verdict = "SOLO_ESTILO" if family == "R04" else ("RIESGO_FUNCIONAL" if FAMILIES[family] else "CUMPLE")
                reports = {}
                for phase in ("before", "after"):
                    name = f"review_{phase}.json"
                    if (folder / name).is_file():
                        if sha((folder / name).read_bytes()) != inputs["final"][name]:
                            raise ValueError("candidate review bytes differ from snapshot")
                        try:
                            reports[phase] = read_json(folder / name)
                        except ValueError:
                            reports[phase] = None
                scored = evaluate(
                    inputs["frozen"], inputs["final"], inputs["trace"], inputs["gitUnchanged"], sql,
                    reports.get("before"), reports.get("after"), verdict, FAMILIES[family], tests,
                    review, landed=result["landed"], external_block=result.get("providerBlock", False),
                    force=review.get("forceCompliant") if review else None,
                )
                criteria = scored["criteria"]
                result["status"] = scored["status"]
                result["score"] = {name: {metric: score[metric] for metric in ("passed", "total")}
                                   for name, score in scored["scores"].items()}
                result["artifacts"] = {
                    "initialSql": safe_text(initial_sql.decode("utf-8")), "finalSql": safe_text(sql.decode("utf-8")),
                    "diff": safe_json(list(unified_diff(initial_sql.decode("utf-8").splitlines(),
                                                       sql.decode("utf-8").splitlines(), "initial.sql", "final.sql"))),
                    "reports": safe_json(reports), "close": safe_text(response),
                }
                result["reason"] = ", ".join(f"{name}={outcome}" for name, outcome in criteria.items() if outcome != "PASS")
                if result["status"] == "PASS":
                    result["reason"] = "all required criteria passed"
            if result["status"] == "PENDING_SEMANTIC_REVIEW":
                raise ValueError("landed attempt has no replayable artifacts")
            result["criteria"] = criteria
            result["traceFile"] = f"traces/cell-{index:02}-attempt-{result['attempt']}.json"
            write_json(output / result["traceFile"], safe_json(result))
            results.append({key: value for key, value in result.items() if key not in {"trace", "artifacts", "initial", "final"}})
    planned = [{key: row[key] for key in ("assignment", "arm", "rep", "treeSha256", "promptSha256")}
               for row in assignments]
    rows = matrix(planned, results, unavailable="not launched; experiment stopped before this cell")
    report = {"freezeSha256": sha(lock_path.read_bytes()), "source": lock["source"],
              "completeCiegas": sum(row["landed"] and row["arm"] != "force" for row in rows),
              "passOptIn": sum(row["status"] == "PASS" and row["arm"] == "enabled" for row in rows),
              "passForce": sum(row["status"] == "PASS" and row["arm"] == "force" for row in rows)}
    for name, value in (("attempts", results), ("reviews", safe_json(reviews)), ("matrix", rows), ("metrics", metrics(rows)),
                        ("replay", report)):
        write_json(output / f"{name}.json", value)
    print(f"Replayed {len(results)} attempts; 38 assignments preserved")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("state", "package", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    replay(args.state, args.package, args.output, read_json(args.reviews) if args.reviews else {})


if __name__ == "__main__":
    main()
