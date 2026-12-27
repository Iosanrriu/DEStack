"""Reproduce the phase 2.2 findings from the exact evidence checkout and ZIP."""

import argparse
from copy import deepcopy
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time


EVIDENCE = "15122293180cfed852baa8e50abf772fb0924b22"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def run(cwd, *args):
    start = time.monotonic()
    command = [str(arg) for arg in args]
    result = subprocess.run(command, cwd=cwd, capture_output=True)
    return result.stdout, {
        "command": command, "exit": result.returncode,
        "stdoutSha256": sha(result.stdout), "stderrSha256": sha(result.stderr),
        "seconds": round(time.monotonic() - start, 3),
    }


def reproduce(evidence, private, zip_path, mandate, report):
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=evidence).decode().strip() != EVIDENCE:
        raise ValueError("use the pristine evidence worktree, not a later checkout")
    v1 = evidence / "distribution/opencode/evaluation/phase2_22"
    historical = evidence / "reports/phase2-22"
    lock = load(historical / "freeze.json")
    package = private / "v1-package"
    if sha(zip_path.read_bytes()) != lock["archiveSha256"] or sha(mandate.read_bytes()) != lock["mandateSha256"]:
        raise ValueError("input attachment hash mismatch")
    report.mkdir()
    sys.path.insert(0, str(package))
    import bench
    import casebook
    if bench.path_hashes() != lock["controllerFiles"]:
        raise ValueError("extracted package hash mismatch")
    spec = importlib.util.spec_from_file_location("phase22_trace", v1 / "trace.py")
    trace = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trace)

    def record(path):
        return load(historical / path)

    def grade(row, tools=None):
        review = row["artifacts"]["review_before.json"] or {}
        return trace.grade(row["trace"] if tools is None else tools, row["arm"],
                           "reconcile.sql" in row["changed"], review.get("sha256"),
                           trace.BODY in row["initial"])

    def observed(name, actual, expected, sources, historical_red=True):
        findings[name] = {
            "status": ("REPRODUCED" if historical_red else "MATCHED") if actual == expected else "NOT_REPRODUCED",
            "actual": actual, "expected": expected,
            "evidence": {path: sha((historical / path).read_bytes()) for path in sources},
        }

    findings = {}
    preflight = record("preflight-02.json")
    contaminated = record("traces/enabled-2-R06.json")
    observed("A22-01", {
        "skillToolProbed": "skill" in preflight["contextToolNames"],
        "externalRecoveryCompleted": any(
            tool["name"] == "skill" and tool["status"] == "completed"
            and contaminated["trace"]["recoveredSkills"].get(tool["skill"]) == "<personal-or-external-skill>"
            for tool in contaminated["trace"]["tools"]
        ),
        "accessAccepted": grade(contaminated)["access"], "byteCustody": contaminated["custody"],
    }, {"skillToolProbed": False, "externalRecoveryCompleted": True,
        "accessAccepted": False, "byteCustody": True}, ["preflight-02.json", "traces/enabled-2-R06.json"])

    positive_path = "traces/enabled-2-R08.json"
    positive = record(positive_path)
    mutations = {}
    for label, skill, origin in (
        ("TR-01", "destack-mode", "<personal-or-external-skill>"),
        ("TR-02", "destack-mode", None),
        ("TR-03", "synthetic-unlisted-skill", None),
    ):
        mutated = deepcopy(positive["trace"])
        mutated["tools"].insert(0, {"name": "skill", "status": "completed", "skill": skill})
        if skill == "destack-mode":
            mutated["recoveredSkills"][skill] = origin
        mutations[label] = {key: grade(positive, mutated)[key] for key in ("access", "routing")}
        (report / f"{label}.json").write_text(json.dumps(mutated, indent=2) + "\n", encoding="utf-8", newline="\n")
    observed("A22-02", mutations, dict.fromkeys(mutations, {"access": True, "routing": True}), [positive_path])

    gap = record("instrument-gap.json")
    scope = tuple(gap["scope"])
    reference = (package / "frozen/reference.sql").read_text(encoding="utf-8")
    oracle_flags = casebook.expected(scope, gap["tables"])[0][7:9]
    sql_flags = casebook.execute(reference, casebook.SCHEMA, scope, gap["tables"], casebook.COLUMNS)[0][7:9]
    observed("A22-03", {"oracle": list(oracle_flags), "reference": list(sql_flags), "contractV2": [1, 1]},
             {"oracle": [1, 0], "reference": [1, 0], "contractV2": [1, 1]}, ["instrument-gap.json"])

    scope, tables = casebook.holdouts()["null-balance"]
    r10 = (package / "seeds/R10.sql").read_text(encoding="utf-8")
    explicit = casebook.execute(r10, casebook.SCHEMA, scope, tables, casebook.COLUMNS)
    absent_tables = deepcopy(tables)
    absent_tables["previous_balance"] = [row for row in tables["previous_balance"] if row[3] != "U001"]
    absent = casebook.execute(r10, casebook.SCHEMA, scope, absent_tables, casebook.COLUMNS)
    actual = [list(next(row for row in rows if row[2] == "U001")[10:12]) for rows in (explicit, absent)]
    observed("A22-04", actual, [[1, 0], [0, 1]], ["r10-key-gap.json"])

    matrix = list(csv.DictReader((historical / "matrix.csv").open(encoding="utf-8", newline="")))
    controls = []
    for cell in matrix:
        if cell["case"] in {"R06", "R09"}:
            path = "traces/{arm}-{rep}-{case}.json".format(**cell)
            row = record(path)
            if row["status"] == "PENDING_SEMANTIC_REVIEW":
                controls.append({"cell": row["id"], "access": grade(row)["access"],
                                 "initial": row["initialSql"]["sha256"],
                                 "final": row["artifacts"]["reconcile.sql"]["sha256"]})
    filtered = [row for row in controls if row["access"]]
    observed("A22-05", {
        "complete": [sum(row["initial"] != row["final"] for row in controls), len(controls)],
        "uncontaminated": [sum(row["initial"] != row["final"] for row in filtered), len(filtered)],
        "narrativeSaidFiveOfFiveComplete": "**5/5 ejecuciones\ncompletas**" in (historical / "README.md").read_text(encoding="utf-8"),
    }, {"complete": [6, 6], "uncontaminated": [5, 5], "narrativeSaidFiveOfFiveComplete": True},
        ["matrix.csv", "README.md"])

    copied = report / "historical-copy"
    shutil.copytree(historical, copied)
    _, matrix_command = run(evidence, sys.executable, "-B", copied / "matrix.py")
    equal = {name: (copied / name).read_bytes() == (historical / name).read_bytes()
             for name in ("matrix.csv", "metrics.json")}
    reviews_path = copied / "reviews.json"
    reviews = load(reviews_path)
    reviews[contaminated["id"]]["status"] = "PASS"
    reviews_path.write_text(json.dumps(reviews), encoding="utf-8", newline="\n")
    _, changed_matrix_command = run(evidence, sys.executable, "-B", copied / "matrix.py")
    with (copied / "matrix.csv").open(encoding="utf-8", newline="") as stream:
        exposed = next(row for row in csv.DictReader(stream)
                       if (row["arm"], row["rep"], row["case"]) == ("enabled", "2", "R06"))
    crlf = {}
    for arm in ("enabled", "core"):
        for row in load(private / f"{arm}.json")["runs"]:
            project = Path(row["path"])
            crlf[f"{arm}/{row['rep']}/{row['case']}"] = sorted(
                name for name in row["initial"] if b"\r\n" in (project / name).read_bytes()
            )
    expected_crlf = ["AGENTS.md", "CONTRACT.md", "consumer.json", "opencode.json", "sample.json"]
    observed("A22-06", {"matrixBytesMatch": equal, "mutatedStatus": exposed["status"], "access": exposed["access"],
                       "projectsWithExpectedCrlf": sum(names == expected_crlf for names in crlf.values()),
                       "custodyCanPassDespiteContextFailure": contaminated["custody"] and not grade(contaminated)["access"]},
             {"matrixBytesMatch": dict.fromkeys(equal, True), "mutatedStatus": "PASS", "access": "FAIL",
              "projectsWithExpectedCrlf": 36, "custodyCanPassDespiteContextFailure": True},
             ["matrix.py", "matrix.csv", "metrics.json", "reviews.json", "traces/enabled-2-R06.json"])

    published = record("evaluated-holdouts-sha256.json")
    project_paths = {path for arm in ("enabled", "core") for row in load(private / f"{arm}.json")["runs"]
                     for path in row["initial"]}
    observed("A22-07", {
        "publishedScenarios": len(record("evaluated-holdouts.json")),
        "publishedKeyEntries": len(record("evaluated-key.json")),
        "publishedHashesMatch": all(sha((historical / path).read_bytes()) == digest for path, digest in published.items()),
        "instrumentIncludedInProjects": any(Path(path).name in {"bench.py", "casebook.py", *published}
                                           for path in project_paths),
    }, {"publishedScenarios": 42, "publishedKeyEntries": 12, "publishedHashesMatch": True,
        "instrumentIncludedInProjects": False}, list(published) + ["evaluated-holdouts-sha256.json"])

    attempts = record("attempts.json")
    trace_matches = sum(grade(row) == row["traceCriteria"] for row in (record(a["trace"]) for a in attempts))
    sql_out, sql_command = run(evidence, sys.executable, "-B", historical / "replay.py", "--package", package)
    sql_rows = json.loads(sql_out)
    selftest_out, selftest_command = run(package, sys.executable, "-B", "bench.py", "selftest")
    selftest = json.loads(selftest_out)
    freeze = load(private / "freeze-v1.json")
    (report / "sql-replay.json").write_bytes(sql_out)

    state = load(private / "enabled.json")
    project_row = next(row for row in state["runs"] if (row["rep"], row["case"]) == (2, "R08"))
    project = report / "positive-v1"
    shutil.copytree(project_row["path"], project, ignore=shutil.ignore_patterns(".git"))
    for name, artifact in positive["artifacts"].items():
        body = artifact["body"].encode("utf-8")
        if sha(body) != artifact["sha256"]:
            raise ValueError(f"archived artifact digest differs: {name}")
        (project / name).write_bytes(body)
    if bench.snapshot(project) != positive["final"]:
        raise ValueError("positive snapshot differs from archival final bytes")
    project_row["path"] = str(project)
    state_path = report / "negative-state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8", newline="\n")
    negatives_path = report / "negative-replay.json"
    _, negative_command = run(evidence, sys.executable, "-B", v1 / "negatives.py", "--package", package,
                              "--state", state_path, "--record", historical / positive_path,
                              "--work", report / "mutations", "--output", negatives_path)
    negatives = load(negatives_path)
    baseline = {
        "sqlScoresMatched": sum(row["matchesArchivedSqlScore"] for row in sql_rows[:63]),
        "characterizationsMatched": sum(row["matchesArchivedSqlScore"] for row in sql_rows[63:]),
        "traceGradesMatched": trace_matches, "archivedAttempts": len(attempts),
        "archivedSessionsDistinct": len({row["session"] for row in attempts}),
        "auditedHashesMatched": len(freeze["auditedFiles"]) if freeze == lock else 0,
        "projectionsMatched": len(freeze["assignments"]) if freeze == lock else 0,
        "freezeBytesMatch": (private / "freeze-v1.json").read_bytes() == (historical / "freeze.json").read_bytes(),
        "matrixBytesMatch": equal,
        "negativeBytesMatch": negatives_path.read_bytes() == (historical / "negative-replay.json").read_bytes(),
        "negativeControlsRejected": sum(row["rejected"] for row in negatives["results"].values()),
        "selftest": {key: val for key, val in selftest.items() if key != "cases"},
        "archivedStatusCounts": {status: sum(row["status"] == status for row in matrix)
                                 for status in ("PASS", "FAIL", "INCONCLUSIVE", "BLOCKED")},
        "commands": [sql_command, selftest_command, matrix_command, changed_matrix_command, negative_command],
        "controlHashPairs": controls,
    }
    mandatory = (
        baseline["sqlScoresMatched"] == baseline["traceGradesMatched"] == baseline["archivedSessionsDistinct"] == 63,
        baseline["characterizationsMatched"] == 3, baseline["negativeControlsRejected"] == 7,
        baseline["negativeBytesMatch"], baseline["freezeBytesMatch"], all(equal.values()),
        baseline["auditedHashesMatched"] == 15, baseline["projectionsMatched"] == 36,
        all(command["exit"] == 0 for command in baseline["commands"]),
        all(row["status"] == "REPRODUCED" for row in findings.values()),
    )
    return {"evidenceCommit": EVIDENCE, "baseline": baseline, "findings": findings, "ok": all(mandatory)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("evidence", "private", "zip", "mandate", "work", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    result = reproduce(args.evidence.resolve(), args.private.resolve(), args.zip, args.mandate, args.work.resolve())
    # Fixed paths are unnecessary for replay and may contain private usernames.
    roots = {str(args.evidence.resolve()): "$evidence", str(args.work.resolve()): "$work",
             str(args.private.resolve()): "$private", sys.executable: "python"}
    for command in result["baseline"]["commands"]:
        for i, part in enumerate(command["command"]):
            for directory, label in roots.items():
                if part == directory or part.startswith(directory + "\\") or part.startswith(directory + "/"):
                    command["command"][i] = label + part[len(directory):].replace("\\", "/")
                    break
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    return int(not result["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
