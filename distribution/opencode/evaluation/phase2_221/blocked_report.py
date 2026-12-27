"""Write full, unfrozen denominators when preflight prevents candidate launches."""

import argparse
from pathlib import Path

from .artifacts import read_json, sha, write_json
from .grade import matrix, metrics
from .preflight import PROBES
from .validate_report import blocked


def render(preflight_path, output):
    preflight = read_json(preflight_path)
    if preflight["blindLaunchAuthorized"] is not False or preflight["status"] not in {"INCONCLUSIVE", "FAIL"}:
        raise ValueError("only a failed or inconclusive preflight can produce a pre-launch report")
    if set(preflight["tests"]) != set(PROBES):
        raise ValueError("missing required preflight dispositions")
    failed = [test for test in PROBES if preflight["tests"][test] != "PASS"]
    reason = "G2 no autorizó inferencias ciegas"
    if failed:
        reason += ": " + ", ".join(failed)
    assignments = [
        {"assignment": f"{arm}/{rep}/slot-{slot:02}", "arm": arm, "rep": rep, "slot": slot,
         "frozen": False}
        for arm, rep, count in (("enabled", 1, 12), ("enabled", 2, 12), ("core", 1, 12),
                                ("force", "A", 1), ("force", "B", 1))
        for slot in range(1, count + 1)
    ]
    rows = matrix(assignments, [], unavailable=reason)
    aggregate = metrics(rows)
    blocked(rows, aggregate)
    for name, value in (
        ("matrix.json", rows), ("metrics.json", aggregate), ("attempts.json", []), ("reviews.json", {}),
        ("freeze-status.json", {"status": "NOT_FROZEN", "reason": reason,
                                "preflightSha256": sha(preflight_path.read_bytes()), "plannedCells": len(rows),
                                "candidateAttempts": 0, "sourceEvaluated": None, "runOrder": None}),
    ):
        write_json(output / name, value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(args.preflight, args.output)


if __name__ == "__main__":
    main()
