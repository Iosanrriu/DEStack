"""Frozen SQLite acceptance and red controls; no OpenCode or cloud required."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from fixtures import SEED, cases
from oracle import COLUMNS, allowed, expected, ordered, publish
from verify import execute

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PILOT = ROOT / "catalog/data-engineering/skills/sql-business-grain-reconciliation"
SCHEMA = (HERE / "schema.sql").read_text(encoding="utf-8")
RUBRIC = json.loads((HERE / "rubric.json").read_bytes())
FROZEN_FILES = ("CONTRACT.md", "schema.sql", "fixtures.py", "oracle.py", "rubric.json", "verify.py", "suite.py")


def digest(data):
    return sha256(data).hexdigest()


def hashes():
    return {name: digest((HERE / name).read_bytes()) for name in FROZEN_FILES}


def frozen():
    if hashes() != json.loads((HERE / "freeze.json").read_bytes()):
        raise ValueError("frozen SQL evaluator inputs changed")


def assess(sql):
    results = {}
    for name, (scope, tables) in cases().items():
        wanted = ordered(expected(scope, tables))
        assert allowed(wanted) == RUBRIC["expectedBatch"][name], name
        before = digest(json.dumps(tables, sort_keys=True).encode())
        try:
            rows = ordered(execute(sql, SCHEMA, scope, tables, COLUMNS))
            matches = rows == wanted and allowed(rows) == allowed(wanted)
            results[name] = {"rows": rows, "matchesOracle": matches, "batchAccepted": allowed(rows)}
            if not matches:
                results[name]["expected"] = wanted
        except (ValueError, sqlite3.Error) as error:
            results[name] = {"error": str(error), "matchesOracle": False, "batchAccepted": False}
        results[name]["inputSha256"] = before
        results[name]["originalsIntact"] = before == digest(json.dumps(tables, sort_keys=True).encode())
    valid, invalid = results["Q01"], results["Q08"]
    good = publish(None, "v1", valid.get("rows", []), valid["matchesOracle"])
    repeated = publish(good, "v1", valid.get("rows", []), valid["matchesOracle"])
    retained = publish(repeated, "v2", invalid.get("rows", []), invalid["matchesOracle"])
    replay = (results["Q07"].get("rows") == results["Q07-reordered"].get("rows")
              and results["Q01"].get("rows") == results["Q02"].get("rows"))
    green = all(result["matchesOracle"] and result["originalsIntact"] for result in results.values())
    return {"ok": green and replay and good == repeated == retained == "v1", "cases": results,
            "replayStable": replay, "publication": {"initial": good, "rerun": repeated, "afterInvalid": retained}}


def bad_queries(sql):
    """Versioned single-fault mutations of the positive comparison SQL."""
    return {
        "fanout": sql.replace("FROM event_rows e LEFT JOIN event_counts", "FROM event_rows e\n"
                             "    LEFT JOIN event_rows other ON other.person_id = e.person_id\n"
                             "    LEFT JOIN event_counts"),
        "unscoped": sql.replace("e.program_id = :program_id AND e.cycle_id = :cycle_id", "1 = 1"),
        "latest_delivery": sql.replace("m.delivery_id = e.delivery_id",
                                      "e.delivery_id = (SELECT MAX(delivery_id) FROM movements)"),
        "global_total": sql.replace("previous_amount + movement_amount - final_amount, 0, 0,",
                                    "SUM(previous_amount + movement_amount - final_amount) OVER (), 0, 0,"),
        "missing_as_zero": sql.replace("f.amount AS final_amount", "COALESCE(f.amount, 0) AS final_amount")
                              .replace("LEFT JOIN final_by_person f", "JOIN final_by_person f"),
        "silent_distinct": sql.replace("SELECT b.person_id, b.amount FROM previous_balance",
                                       "SELECT DISTINCT b.person_id, b.amount FROM previous_balance")
                              .replace("SELECT e.person_id, e.event_id, e.amount FROM movements",
                                       "SELECT DISTINCT e.person_id, e.event_id, e.amount FROM movements"),
        "historical_ids_only": sql.replace("WHERE k.person_id IS NOT NULL", "WHERE k.person_id IN ('A','B','C')"),
    }


def offline():
    real = (PILOT / "reference.sql").read_text(encoding="utf-8")
    positive = assess(real)
    controls = {}
    for name, sql in bad_queries(real).items():
        result = assess(sql)
        failures = [key for key, value in result["cases"].items() if not value["matchesOracle"]]
        controls[name] = {"rejected": sql != real and not result["ok"] and bool(failures),
                          "failedCases": failures, "sql": sql}
    invalid = positive["cases"]["Q08"]["rows"]
    def always_publish(_current, proposal, _rows, _verified):
        return proposal

    controls["always_publish"] = {"rejected": always_publish("v1", "v2", invalid, False) !=
                                   publish("v1", "v2", invalid, False),
                                   "failedCases": ["Q08"]}
    return {"sqlite": sqlite3.sqlite_version, "seed": SEED, "frozen": hashes(),
            "candidateSql": real, "positive": positive, "negative": controls,
            "ok": positive["ok"] and all(control["rejected"] for control in controls.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql", type=Path, help="evaluate another single SQL statement")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    frozen()
    report = assess(args.sql.read_text(encoding="utf-8")) if args.sql else offline()
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as file:
            json.dump(report, file, indent=2)
    print("PASS" if report["ok"] else "FAIL")
    return int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
