"""Verify dbt snapshot projections against the frozen SQLite controls."""

import argparse
from contextlib import closing
from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

from .__main__ import encode_bytes
from .comparison import EVENT, SCHEMA, Stage, compare, normalize
from .oracle import BATCHES, EXPECTED, FORWARD, ROOT, SOURCES
from .sqlite_reference import read_sqlite, snapshot
from run_loyalty import intake_batch


SNAPSHOTS = {
    "seed": FORWARD[:1],
    "redelivery": FORWARD[:2],
    "higher": FORWARD[:3],
    "late_older": FORWARD,
    "older_first": ("seed", "seed", "older"),
    "higher_after_older": ("seed", "seed", "older", "higher"),
    "identical_rebuild": FORWARD,
    "reversed_rows": FORWARD,
}
SOURCE_CHECKPOINT = {"identical_rebuild": "late_older", "reversed_rows": "late_older"}
STAGES = {
    name: SCHEMA[name]
    for name in ("accounts", "purchases", "current", "gross", "account_accrual_totals")
}
STAGES["parsed_accruals"] = Stage(None, EVENT)
BRONZE = {
    "parsed_accounts": Stage(None, SCHEMA["accounts"].columns),
    "parsed_purchases": Stage(None, SCHEMA["purchases"].columns),
}
FIXTURE_SPECIFIC_TESTS = (
    "silver_purchases_exact", "silver_accruals_exact", "gold_account_accrual_exact",
)


def frozen_results():
    expected = {}
    for label, batches in SNAPSHOTS.items():
        checkpoint = EXPECTED[SOURCE_CHECKPOINT.get(label, label)]
        expected[label] = {name: checkpoint[name] for name in STAGES if name in checkpoint}
        expected[label]["parsed_accruals"] = tuple(row[1:] for row in checkpoint["deliveries"])
        expected[label]["parsed_accounts"] = EXPECTED["seed"]["accounts"] * batches.count("seed")
        expected[label]["parsed_purchases"] = EXPECTED["seed"]["purchases"] * batches.count("seed")
        if "higher" in batches:
            expected[label]["parsed_purchases"] += (("P-501", "A-101"),)
    return expected


def encode(value):
    if isinstance(value, Decimal):
        return normalize(value, int)
    return encode_bytes(value)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, default=encode) + "\n", encoding="utf-8")


def check(readback, expected, schema):
    errors = compare(readback, expected=expected, schema=schema)
    if errors:
        raise AssertionError("\n".join(errors))


def build_inputs(project, evidence, batches, reverse):
    evidence.mkdir()
    for index, source in enumerate(SOURCES):
        header, *rows = BATCHES[batches[0]][index].splitlines()
        for batch in batches[1:]:
            batch_header, *batch_rows = BATCHES[batch][index].splitlines()
            if batch_header != header:
                raise AssertionError(f"Changed {source} header")
            rows.extend(batch_rows)
        if reverse:
            rows.reverse()
        payload = b"\n".join([header, *rows]) + b"\n"
        (evidence / f"{source}.csv").write_bytes(payload)
        (project / "seeds" / f"fixture_{source}.csv").write_bytes(payload)


def read_sqlite_snapshot(directory):
    with closing(sqlite3.connect(":memory:")) as database:
        gross = intake_batch(database, directory)
        database.executescript((ROOT / "analytical_models/synthetic_transactions.sql").read_text())
        observed = snapshot(database, "accepted", gross)
        result = {name: observed[name] for name in STAGES if name in observed}
        result["parsed_accruals"] = [row[1:] for row in observed["deliveries"]]
        return result


def read_postgres(cursor):
    queries = {
        "parsed_accounts": "select account_id from bronze_accounts",
        "parsed_purchases": "select purchase_id, account_id from bronze_purchases",
        "parsed_accruals": "select purchase_id, event_id, revision, points from bronze_accruals",
        "accounts": "select distinct account_id from bronze_accounts",
        "purchases": "select purchase_id, account_id from silver_purchases",
        "current": "select purchase_id, event_id, revision, points from silver_accruals",
        "gross": "select account_id, accrued_points from gold_account_accrual",
        "account_accrual_totals": """
            select account_id, current_event_count, accrued_points from gold_account_accrual
        """,
    }
    result = {}
    for stage, query in queries.items():
        cursor.execute(query)
        result[stage] = cursor.fetchall()
    cursor.execute("""
        select table_name, column_name, data_type
        from information_schema.columns
        where table_schema = current_schema()
        order by table_name, ordinal_position
    """)
    return result, cursor.fetchall()


def run_dbt(dbt, project, evidence, env):
    timings = {}
    for action, options, count, status in (
        ("seed", ["--full-refresh"], 3, "success"),
        ("run", [], 6, "success"),
        ("test", ["--exclude", *FIXTURE_SPECIFIC_TESTS], 9, "pass"),
    ):
        command = [dbt, action, "--project-dir", project, "--profiles-dir", project, *options]
        started = time.perf_counter()
        with (evidence / f"{action}.log").open("wb") as log:
            subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                           check=True, timeout=75)
        seconds = time.perf_counter() - started
        artifact = Path(env["DBT_TARGET_PATH"]) / "run_results.json"
        shutil.copyfile(artifact, evidence / f"{action}.json")
        result = json.loads(artifact.read_text(encoding="utf-8"))
        statuses = [item["status"] for item in result["results"]]
        if statuses != [status] * count:
            raise AssertionError(f"{action}: expected {count} x {status}, got {statuses}")
        timings[action] = {"wall_seconds": seconds, "dbt_seconds": result["elapsed_time"]}
        dump(evidence / "timings.json", timings)
    return timings


def negative_controls(evidence, postgres, sqlite):
    """Mutate observed rows and require rejection from the same comparison path."""
    outcome = {}
    for defect in ("offset-balances", "join-fanout"):
        observed = read_sqlite(defect)
        errors = compare(observed)
        stage = "redeemed/available" if defect == "offset-balances" else "higher/account_accrual_totals"
        if len(errors) != 4 or any(not error.startswith(stage + ":") for error in errors):
            raise AssertionError((defect, errors))
        if defect == "offset-balances":
            good = sqlite["redeemed"]["available"]
            bad = observed["redeemed"]["available"]
            if sum(points for _, points in good) != sum(points for _, points in bad):
                raise AssertionError("Offset control changed the grand total")
        outcome[defect] = errors
        dump(evidence / f"{defect}.json", observed)

    expected = {"late_older": frozen_results()["late_older"]}
    for defect, stage, marker in (
        ("missing-raw", "parsed_accruals", "missing 1 x ('P-501', 'E-1', 1, 100)"),
        ("duplicate-current", "current", "duplicate key ('P-501', 'E-1') (2 rows)"),
        ("wrong-revision", "current", "unexpected 1 x ('P-501', 'E-1', 3, 60)"),
    ):
        bad = deepcopy(postgres["late_older"])
        if defect == "missing-raw":
            bad[stage].remove(("P-501", "E-1", 1, 100))
        else:
            current = ("P-501", "E-1", 4, 80)
            bad[stage].append(current if defect == "duplicate-current" else ("P-501", "E-1", 3, 60))
            if defect == "wrong-revision":
                bad[stage].remove(current)
        errors = compare({"late_older": bad}, expected=expected, schema=STAGES | BRONZE)
        if not any(error == f"late_older/{stage}: {marker}" for error in errors):
            raise AssertionError((defect, errors))
        outcome[defect] = errors
        dump(evidence / f"{defect}.json", bad)
    dump(evidence / "negative-results.json", outcome)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    if evidence.is_relative_to(ROOT):
        parser.error("evidence must be outside the worktree")
    evidence.mkdir()
    expected = frozen_results()
    dump(evidence / "frozen-projection.json", expected)
    started = time.perf_counter()
    original_sqlite = read_sqlite()
    check(original_sqlite, EXPECTED, SCHEMA)
    dump(evidence / "sqlite-original.json", original_sqlite)

    # Reuse the driver from the qualified S20A.9 venv only.
    import psycopg2

    dbt = Path(sys.executable).with_name("dbt.exe")
    env = dict(os.environ, DBT_SEND_ANONYMOUS_USAGE_STATS="false", DBT_USE_COLORS="false",
               HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1")
    postgres, sqlite, column_types, timings = {}, {}, {}, {}
    for label, batches in SNAPSHOTS.items():
        run = evidence / label
        run.mkdir()
        project = run / "project"
        shutil.copytree(ROOT / "dbt_loyalty", project,
                        ignore=shutil.ignore_patterns("logs", "target", ".user.yml"))
        build_inputs(project, run / "input", batches, reverse=label == "reversed_rows")
        sqlite[label] = read_sqlite_snapshot(run / "input")
        env.update(LOYALTY_PG_SCHEMA=f"s20b3_{label}", DBT_TARGET_PATH=str(run / "target"),
                   DBT_LOG_PATH=str(run / "logs"))
        timings[label] = run_dbt(dbt, project, run, env)
        with closing(psycopg2.connect(
            host="127.0.0.1", port=env["LOYALTY_PG_PORT"], dbname="loyalty_fixture",
            user="loyalty_fixture", password=env["DBT_ENV_SECRET_LOYALTY_PASSWORD"],
            options=f"-c search_path={env['LOYALTY_PG_SCHEMA']}",
        )) as connection, connection.cursor() as cursor:
            if connection.server_version != 150013:
                raise AssertionError("Expected the qualified PostgreSQL 15.13 runtime")
            postgres[label], column_types[label] = read_postgres(cursor)

        dump(run / "postgres.json", postgres[label])
        dump(run / "sqlite.json", sqlite[label])
        dump(run / "postgres-types.json", column_types[label])
        contract = {label: expected[label]}
        check({label: postgres[label]}, contract, STAGES | BRONZE)
        check({label: sqlite[label]}, contract, STAGES)
        # Direct paired comparison uses the same type, key and multiset rules.
        check({label: {stage: postgres[label][stage] for stage in STAGES}},
              {label: sqlite[label]}, STAGES)
        print(f"{label}: typed SQLite/PostgreSQL snapshot match", flush=True)

    for label in ("higher_after_older", "identical_rebuild", "reversed_rows"):
        if column_types[label] != column_types["late_older"]:
            raise AssertionError(f"{label}: PostgreSQL column types changed")
        check({label: postgres[label]}, {label: postgres["late_older"]}, STAGES | BRONZE)
    negative_controls(evidence, postgres, original_sqlite)
    dump(evidence / "results.json", {"snapshots": list(SNAPSHOTS),
                                    "timings": timings,
                                    "verification_seconds": time.perf_counter() - started})


if __name__ == "__main__":
    main()
