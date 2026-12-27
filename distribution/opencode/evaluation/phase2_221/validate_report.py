"""Validate public report structure and mandatory status coherence."""

import argparse
from pathlib import Path

from .artifacts import read_json
from .grade import STATUSES, metrics
from .trace import digest


def offline(report, reference):
    if report.get("schema") != "phase2-221-offline-v1" or report.get("synthetic") is not True:
        raise ValueError("unknown offline report schema")
    checks = report["publicChecks"]
    if checks.keys() != reference["publicChecks"].keys():
        raise ValueError("missing public checks")
    if (any(type(row["ok"]) is not bool or row["ok"] != (row["actual"] == row["expected"]) for row in checks.values())
            or report.get("ok") is not True or not all(row["ok"] for row in checks.values())):
        raise ValueError("offline outcomes do not meet their acceptance criteria")
    trees = report["projectionTrees"]
    if trees.keys() != {"enabled", "core"} or not all(map(digest, trees.values())) or trees != reference["projectionTrees"]:
        raise ValueError("projection byte hashes differ")


def blocked(matrix, aggregate):
    arms = {("enabled", 1): 12, ("enabled", 2): 12, ("core", 1): 12, ("force", "A"): 1, ("force", "B"): 1}
    if len(matrix) != 38 or len({row["assignment"] for row in matrix}) != 38:
        raise ValueError("a full matrix requires 38 unique positions")
    for (arm, rep), size in arms.items():
        if sum((row["arm"], row["rep"]) == (arm, rep) for row in matrix) != size:
            raise ValueError("assignment denominators changed")
    if any(row["status"] not in STATUSES or not isinstance(row["reason"], str) or not row["reason"]
           or row["landed"] or row["evaluable"] or row["attempts"] or row["sessionId"] is not None
           or row["status"] != "BLOCKED" or row["criteria"] is not None or row["usage"] is not None for row in matrix):
        raise ValueError("a pre-launch matrix cannot claim candidate evidence")
    if aggregate != metrics(matrix):
        raise ValueError("metrics disagree with assignment evidence")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--offline", type=Path)
    group.add_argument("--blocked-matrix", type=Path)
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    if args.offline:
        offline(read_json(args.offline), read_json(args.reference))
    else:
        blocked(read_json(args.blocked_matrix), read_json(args.reference))
    print("Report verified")


if __name__ == "__main__":
    main()
