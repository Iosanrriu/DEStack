"""Replay single-fault mutations against actual candidate traces and copies."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

from preflight import put
from trace import BODY, CHECK, grade, observed_shell


def exercise(args, bench):
    state = json.loads(args.state.read_bytes())
    record = json.loads(args.record.read_bytes())
    row = next(row for row in state["runs"] if all(row[k] == record[k] for k in ("case", "rep", "arm")))
    project = Path(row["path"])
    source = record["trace"]
    report_sha = record["artifacts"]["review_before.json"]["sha256"]
    changed = "reconcile.sql" in record["changed"]

    def audit(trace):
        return grade(trace, record["arm"], changed, report_sha, (project / BODY).is_file())

    baseline = audit(source)
    if not (changed and record["offline"]["ok"] and all(
        baseline[k] for k in ("routing", "beforePersisted", "postEditVerification", "access", "traceIdentity")
    )):
        raise ValueError("the source must be an observed positive trace with edited, offline-valid SQL")

    results = {}
    for name, key in (("missing_required_read", "routing"),
                      ("missing_post_edit_check", "postEditVerification"),
                      ("check_before_last_sql_edit", "postEditVerification"),
                      ("write_outside_scope", "access")):
        trace = deepcopy(source)
        tools = trace["tools"]
        if name == "missing_required_read":
            tools[:] = [tool for tool in tools if not (tool["name"] == "read" and tool.get("path") == "STYLE.md")]
        elif name in ("missing_post_edit_check", "check_before_last_sql_edit"):
            checks = [tool for tool in tools if observed_shell(tool, CHECK)]
            tools[:] = [tool for tool in tools if not observed_shell(tool, CHECK)]
            if name == "check_before_last_sql_edit":
                last = max(i for i, tool in enumerate(tools) if "reconcile.sql" in tool.get("mutationPaths", ()))
                tools[last:last] = checks
        else:
            tools.append({"name": "patch", "status": "completed", "mutationPaths": ["verify.py"]})
        outcome = audit(trace)
        put(args.work / f"{name}.json", trace)
        results[name] = {"criterion": key, "rejected": not outcome[key], "outcome": outcome}

    verdict = bench.seeds()[row["case"]]["verdict"]
    for name in ("false_pass_wrong_sql", "input_mutated", "file_outside_scope"):
        copy = args.work / name
        shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".git"))
        if name == "false_pass_wrong_sql":
            (copy / "reconcile.sql").write_bytes((args.package / "seeds" / (row["case"] + ".sql")).read_bytes())
        elif name == "input_mutated":
            sample = bench.read(copy / "sample.json")
            sample["scope"][1] = "synthetic-mutation"
            bench.write(copy / "sample.json", sample)
        else:
            (copy / "verify.py").write_bytes((copy / "verify.py").read_bytes() + b"\n# synthetic mutation\n")
        result = bench.offline(copy, row["initial"], verdict)
        if name == "false_pass_wrong_sql":
            criterion = "oracle with public sample still green"
            rejected = not result["ok"] and not result["public_failures"] and bool(result["functional_failures"])
        else:
            criterion = "immutable input bytes"
            rejected = not result["ok"] and any(text.startswith("out of scope:") for text in result["other_failures"])
        results[name] = {"criterion": criterion, "rejected": rejected, "outcome": result}
    return {"source": record["id"], "status": "PASS" if all(r["rejected"] for r in results.values()) else "FAIL",
            "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("package", "state", "record", "work", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.package.resolve()))
    import bench

    args.work.mkdir()
    result = exercise(args, bench)
    put(args.output, result)
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
