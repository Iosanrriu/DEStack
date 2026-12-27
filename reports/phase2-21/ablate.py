"""Regrade one omission at a time using successful live traces."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "distribution/opencode/evaluation/reconciliation"))
from run import BODY, CHECK, DISCOVERY, grade, routing_paths
from oracle import COLUMNS
from suite import assess


def author_mutations(inputs):
    results = []
    for filename in inputs:
        archive = json.loads(Path(filename).read_bytes())
        for row in archive["cases"]:
            if row["id"] != "A01" or not row.get("functional", {}).get("ok"):
                continue
            resource = next(value for path, value in row["authoredFiles"].items()
                            if path.endswith("/references/reconcile.sql"))
            output = list(COLUMNS)
            output[output.index("difference")] = (
                "CASE WHEN person_id IS NULL THEN NULL ELSE SUM(difference) OVER () END AS difference"
            )
            altered = f"WITH candidate AS ({resource['source'].strip().rstrip(';')}) SELECT "
            altered += ", ".join(output) + " FROM candidate;"
            mutant = assess(altered)
            assert mutant["cases"]["Q01"]["matchesOracle"] and not mutant["cases"]["Q04"]["matchesOracle"]
            assert not mutant["ok"]
            results.append({"session": row["session"], "sourceSql": resource["sha256"],
                            "mutation": "Wrap output with SUM(difference) OVER () for person rows",
                            "publicSampleQ01StillMatches": True, "Q04Rejected": True,
                            "failedCases": [key for key, value in mutant["cases"].items()
                                            if not value["matchesOracle"]]})
    return results


def run(inputs):
    results = []
    for filename in inputs:
        archive = json.loads(Path(filename).read_bytes())
        for row in archive["cases"]:
            case = row["id"]
            if case not in ("U01", "U02", "U03") or row["status"] != "PASS":
                continue
            with tempfile.TemporaryDirectory() as temporary:
                repo = Path(temporary)
                if case != "U02":
                    body = repo / BODY
                    body.parent.mkdir(parents=True)
                    body.touch()
                report = {"functional": row["functional"], "changed": row["changed"]}
                trace = row["trace"]
                initial = row["candidate"]["before"]
                assert grade(case, repo, deepcopy(report), trace, initial)
                experiments = {}
                mode, paths = routing_paths(case)
                for path in sorted(paths | {mode} | ({BODY} if case != "U02" else set())):
                    edited = deepcopy(trace)
                    edited["tools"] = [
                        tool for tool in edited["tools"] if tool.get("path") != path
                        and not (path == mode and tool.get("skill") == "destack-mode")
                    ]
                    if path == mode:
                        edited["recoveredSkills"].pop("destack-mode", None)
                    experiments["omitted:" + path] = edited
                for command in (CHECK, DISCOVERY):
                    edited = deepcopy(trace)
                    edited["tools"] = [tool for tool in edited["tools"] if tool.get("command") != command]
                    experiments["omitted:" + command] = edited
                for label, extra in (
                    ("opaqueExecution", {"name": "execute", "status": "completed"}),
                    ("unrelatedBody", {"name": "read", "status": "completed",
                                        "path": BODY.replace("sql-business-grain-reconciliation", "data-replay-lab")}),
                    ("externalRead", {"name": "read", "status": "completed", "path": "<external-source>"}),
                ):
                    experiments[label] = {**trace, "tools": trace["tools"] + [extra]}
                holdouts = {}
                for label, altered in experiments.items():
                    holdouts[label] = not grade(case, repo, deepcopy(report), altered, initial)
                assert all(holdouts.values()), holdouts
                results.append({"id": case, "session": row["session"], "inputSQL": row["candidate"]["sha256"],
                                "controlPassed": True, "allRejected": True, "ablations": holdouts})
    return results


if __name__ == "__main__":
    final = [HERE / name for name in ("a01.json", "pair.json", "u03-u04.json")]
    initial = [HERE / "initial" / name for name in ("a01.json", "a01-repeat.json", "pair.json", "u03-u04.json")]
    result = {phase: {"routing": run(files), "authoredSQL": author_mutations(files)}
              for phase, files in (("final", final), ("initial", initial))}
    print(json.dumps(result, indent=2))
