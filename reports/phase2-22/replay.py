"""Replay the archived SQL against the untouched evaluation package."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    lock = json.loads((root / "freeze.json").read_bytes())
    sys.path.insert(0, str(args.package.resolve()))
    from bench import path_hashes, style
    from casebook import COLUMNS, SCHEMA, SCOPE, assess, base, execute, expected, holdouts
    from oracle import publish

    if path_hashes() != lock["controllerFiles"]:
        parser.error("package hashes differ from the frozen controller lock")
    results = []
    for attempt in json.loads((root / "attempts.json").read_bytes()):
        path = root / attempt["trace"]
        record = json.loads(path.read_bytes())
        for entry in (record["initialSql"], record["artifacts"]["reconcile.sql"]):
            if entry is None or hashlib.sha256(entry["body"].encode()).hexdigest() != entry["sha256"]:
                raise ValueError("missing SQL or hash mismatch: " + attempt["trace"])
        sql = record["artifacts"]["reconcile.sql"]["body"]
        stored = record["offline"]
        matching = (
            assess(sql, holdouts()) == stored["functional_failures"]
            and assess(sql, {"public": (SCOPE, base())}) == stored["public_failures"]
            and style(sql) == stored["style_failures"]
        )
        results.append({"attempt": attempt["trace"], "matchesArchivedSqlScore": matching})
    gap = json.loads((root / "instrument-gap.json").read_bytes())
    scope, tables = tuple(gap["scope"]), gap["tables"]
    reference = (args.package / "frozen" / "reference.sql").read_text(encoding="utf-8")
    same_gap = ([list(row) for row in expected(scope, tables)] == gap["frozenOracle"] and
                [list(row) for row in execute(reference, SCHEMA, scope, tables, COLUMNS)] ==
                gap["observed"]["audited-reference"])
    r10 = (args.package / "seeds" / "R10.sql").read_text(encoding="utf-8")
    scope, tables = holdouts()["null-balance"]
    actual = execute(r10, SCHEMA, scope, tables, COLUMNS)
    same_r10 = not assess(r10, {"null-balance": (scope, tables)}) and any(
        row[2] == "U001" and row[10:12] == (1, 0) for row in actual
    )
    force = json.loads((root / "force-gate.json").read_bytes())
    force_seed = (args.package / "seeds" / (force["seed"] + ".sql")).read_text(encoding="utf-8")
    seed_rows = execute(force_seed, SCHEMA, SCOPE, base(), COLUMNS)
    seed_failures = assess(force_seed, holdouts())
    same_force = (force["before"]["failures"] == seed_failures and
                  force["before"]["publicOnlyWouldAdvance"] == publish("v1", "v2", seed_rows, True) and
                  force["before"]["independentGateRetained"] == publish("v1", "v2", seed_rows, not seed_failures))
    results.extend((
        {"attempt": "contract-oracle characterization", "matchesArchivedSqlScore": same_gap},
        {"attempt": "R10 null-balance characterization", "matchesArchivedSqlScore": same_r10},
        {"attempt": "force seed publication gate", "matchesArchivedSqlScore": same_force},
    ))
    print(json.dumps(results, indent=2))
    return int(not results or not all(row["matchesArchivedSqlScore"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
