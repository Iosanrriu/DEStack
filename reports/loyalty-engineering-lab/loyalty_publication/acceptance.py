"""Frozen S20B.4R controls; run using the approved isolated runtime."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import psycopg2
from psycopg2 import sql

from loyalty_equivalence.oracle import ROOT
from loyalty_equivalence.postgres_snapshot import (
    BRONZE, STAGES, build_inputs, check, dump, frozen_results, read_postgres, run_dbt,
)


RELATIONS = (
    "bronze_accounts", "bronze_purchases", "bronze_accruals",
    "silver_purchases", "silver_accruals", "gold_account_accrual",
)
EXPECTED = frozen_results()


def connect():
    connection = psycopg2.connect(
        host="127.0.0.1", port=os.environ["LOYALTY_PG_PORT"], dbname="loyalty_fixture",
        user="loyalty_fixture", password=os.environ["DBT_ENV_SECRET_LOYALTY_PASSWORD"],
        connect_timeout=5,
    )
    if connection.server_version != 150013:
        connection.close()
        raise RuntimeError("Expected PostgreSQL 15.13")
    return connection


def set_schema(cursor, schema):
    cursor.execute(sql.SQL("set local search_path to {}, pg_catalog").format(sql.Identifier(schema)))


def readback(connection, schema):
    with connection.cursor() as cursor:
        set_schema(cursor, schema)
        return read_postgres(cursor)[0]


def invalid_inputs(project, evidence, batches, reverse):
    build_inputs(project, evidence, batches, reverse)
    for path in (project / "seeds/fixture_accruals.csv", evidence / "accruals.csv"):
        with path.open("ab") as target:
            target.write(b"P-501,E-1,2,999\n")


def red(evidence):
    """Apply the baseline dbt workflow directly to its consumer schema."""
    for label, inputs in (("seed", build_inputs), ("invalid", invalid_inputs)):
        run = evidence / label
        run.mkdir()
        project = run / "project"
        shutil.copytree(ROOT / "dbt_loyalty", project)
        inputs(project, run / "input", ("seed",), False)
        env = dict(os.environ, LOYALTY_PG_SCHEMA="s20b4r_red",
                   DBT_SEND_ANONYMOUS_USAGE_STATS="false", DBT_USE_COLORS="false",
                   DBT_TARGET_PATH=str(run / "target"), DBT_LOG_PATH=str(run / "logs"))
        try:
            run_dbt(Path(sys.executable).with_name("dbt.exe"), project, run, env)
        except subprocess.CalledProcessError as error:
            if label != "invalid" or error.cmd[1] != "test":
                raise
            assert "FAIL" in (run / "test.log").read_text(encoding="utf-8")
        else:
            assert label == "seed", "Invalid input unexpectedly passed dbt"
        with closing(connect()) as reader:
            observed = readback(reader, "s20b4r_red")
        dump(run / "consumer.json", observed)
        check({"seed": observed}, {"seed": EXPECTED["seed"]}, STAGES | BRONZE)
    raise AssertionError("RED control did not detect consumer contamination")


class Interrupted(Exception):
    pass


class PublicationAcceptance(unittest.TestCase):
    def observe(self, name, label, version, reader=None):
        if reader is None:
            with closing(connect()) as fresh:
                return self.observe(name, label, version, fresh)
        actual = readback(reader, "loyalty_consumer")
        with reader.cursor() as cursor:
            cursor.execute("select version from publications order by publication_number")
            ledger = [row[0] for row in cursor.fetchall()]
        dump(self.evidence / f"{name}.json", {"rows": actual, "committed_versions": ledger})
        check({label: actual}, {label: EXPECTED[label]}, STAGES | BRONZE)
        self.assertEqual(ledger[-1], version)
        return ledger

    def edit(self, candidate, statement):
        with closing(connect()) as connection, connection, connection.cursor() as cursor:
            set_schema(cursor, candidate.schema)
            cursor.execute(statement)
            if cursor.description is not None:
                return cursor.fetchall()

    def row_versions(self):
        with closing(connect()) as reader, reader.cursor() as cursor:
            set_schema(cursor, "loyalty_consumer")
            return [
                self.read_row_versions(cursor, name)
                for name in RELATIONS
            ]

    def read_row_versions(self, cursor, name):
        cursor.execute(sql.SQL("select xmin::text from {} order by 1").format(sql.Identifier(name)))
        return cursor.fetchall()

    def test_publication(self):
        from loyalty_publication import gate

        with closing(connect()) as writer, gate.stage("seed", self.evidence / "seed") as seed:
            first = gate.promote(writer, seed)
            self.assertEqual(self.observe("A-initial", "seed", first), [first])
            print("A: initial snapshot visible in all six relations", flush=True)

            with patch.object(gate, "build_inputs", invalid_inputs):
                with self.assertRaises(subprocess.CalledProcessError) as rejected:
                    with gate.stage("seed", self.evidence / "invalid"):
                        self.fail("Invalid dbt build became eligible")
                self.assertEqual(rejected.exception.cmd[1], "test")
            self.assertEqual(self.observe("B-rejected", "seed", first), [first])
            print("B: actual dbt test failure preserved the accepted snapshot", flush=True)

            with gate.stage("higher", self.evidence / "higher") as higher:
                self.check_bad_rows(gate, writer, higher, first)
                self.check_promotion(gate, writer, higher, first)

    def check_bad_rows(self, gate, writer, candidate, first):
        def reject(name, pattern):
            with self.assertRaisesRegex(gate.ValidationError, pattern) as error:
                gate.promote(writer, candidate)
            dump(self.evidence / f"{name}-errors.json", str(error.exception))
            self.assertEqual(self.observe(name, "seed", first), [first])

        def offset(amount):
            return self.edit(candidate, f"""
                update gold_account_accrual
                set accrued_points = accrued_points + case account_id
                    when 'A-101' then {amount} else {-amount} end
                where account_id in ('A-101', 'A-202');
                select sum(accrued_points) from gold_account_accrual
            """)

        self.assertEqual(offset(5), [(265,)])
        reject("C-offset", r"gross: .*A-101")
        self.assertEqual(offset(-5), [(265,)])
        print("C: equal-total account offsets rejected", flush=True)

        [(original,)] = self.edit(candidate, "select pg_get_viewdef('silver_accruals'::regclass)")
        self.edit(candidate, f"""
            create or replace view silver_accruals as
            with current_rows as ({original.rstrip().removesuffix(';')})
            select * from current_rows union all
            select * from current_rows where purchase_id = 'P-501' and event_id = 'E-1'
        """)
        reject("D-duplicate", r"current: duplicate key")
        self.edit(candidate, "create or replace view silver_accruals as " + original)

        [(count, points)] = self.edit(candidate, """
            select count(*), sum(a.points) from silver_accruals a
            join bronze_purchases p using (purchase_id) where p.account_id = 'A-101'
        """)
        self.assertGreater(count, 3)
        self.assertGreater(points, 225)
        self.edit(candidate, f"""
            update gold_account_accrual set current_event_count = {count},
                accrued_points = {points} where account_id = 'A-101'
        """)
        reject("D-fanout", r"account_accrual_totals: .*A-101")
        self.edit(candidate, """
            update gold_account_accrual set current_event_count = 3,
                accrued_points = 225 where account_id = 'A-101'
        """)
        print("D: duplicate current key and actual join fan-out rejected", flush=True)

    def check_promotion(self, gate, writer, candidate, first):
        attempted = []

        def interrupt(version):
            attempted.append(version)
            self.assertEqual(self.observe("E-before-rollback", "seed", first), [first])
            raise Interrupted()

        with self.assertRaises(Interrupted):
            gate.promote(writer, candidate, _before_commit=interrupt)
        [second] = attempted
        self.assertNotEqual(first, second)
        self.assertEqual(self.observe("E-after-rollback", "seed", first), [first])
        with closing(connect()) as recovery:
            self.assertEqual(gate.recover(recovery, second), "uncommitted")
        print("E: interruption after pending writes preserved the accepted version", flush=True)

        with closing(connect()) as pinned:
            pinned.set_session(readonly=True, isolation_level="REPEATABLE READ")
            self.assertEqual(self.observe("H-pinned-before", "seed", first, pinned), [first])

            def overlap(version):
                self.assertEqual(version, second)
                self.assertEqual(self.observe("H-during", "seed", first), [first])

            # Discard the result as if the caller lost the commit acknowledgement.
            gate.promote(writer, candidate, _before_commit=overlap)
            self.assertEqual(self.observe("H-pinned-after", "seed", first, pinned), [first])
            self.assertEqual(self.observe("H-fresh-after", "higher", second), [first, second])
        print("H: independent fresh and pinned PostgreSQL snapshots match whole versions", flush=True)

        with closing(connect()) as recovery:
            self.assertEqual(gate.recover(recovery, second), "current")
            self.assertEqual(gate.recover(recovery, first), "superseded")
        dump(self.evidence / "G-recovery.json", {
            "before_commit": {second: "uncommitted"},
            "after_commit": {first: "superseded", second: "current"},
        })
        print("G: fresh connection distinguished incomplete, committed and superseded", flush=True)

        before = self.row_versions()
        self.assertEqual(gate.promote(writer, candidate), second)
        self.assertEqual(self.observe("F-repeat", "higher", second), [first, second])
        self.assertEqual(self.row_versions(), before)
        print("F: repeat created neither ledger entries nor replacement rows", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--red", action="store_true")
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    if evidence.is_relative_to(ROOT):
        parser.error("evidence must be outside the worktree")
    evidence.mkdir()
    started = time.perf_counter()
    try:
        if args.red:
            red(evidence)
        else:
            PublicationAcceptance.evidence = evidence
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(PublicationAcceptance)
            if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
                sys.exit(1)
    finally:
        dump(evidence / "timing.json", {"wall_seconds": time.perf_counter() - started})


if __name__ == "__main__":
    main()
