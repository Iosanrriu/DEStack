"""Build and publish a validated synthetic Loyalty snapshot."""

import argparse
from contextlib import closing, contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from uuid import uuid4

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import TRANSACTION_STATUS_IDLE

from loyalty_equivalence.comparison import compare, rows_for
from loyalty_equivalence.oracle import ROOT
from loyalty_equivalence.postgres_snapshot import (
    BRONZE, SNAPSHOTS, STAGES, build_inputs, dump, frozen_results, read_postgres, run_dbt,
)


CONSUMER = "loyalty_consumer"
CONTRACT = STAGES | BRONZE
LAYOUT = {
    "bronze_accounts": ("parsed_accounts", ("text",)),
    "bronze_accruals": ("parsed_accruals", ("text", "text", "bigint", "bigint")),
    "bronze_purchases": ("parsed_purchases", ("text", "text")),
    "gold_account_accrual": ("account_accrual_totals", ("text", "bigint", "numeric")),
    "silver_accruals": ("current", ("text", "text", "bigint", "bigint")),
    "silver_purchases": ("purchases", ("text", "text")),
}


class ValidationError(ValueError):
    pass


@dataclass(frozen=True)
class _Candidate:
    schema: str
    label: str
    evidence: Path


def _connect():
    connection = psycopg2.connect(
        host="127.0.0.1", port=os.environ["LOYALTY_PG_PORT"], dbname="loyalty_fixture",
        user="loyalty_fixture", password=os.environ["DBT_ENV_SECRET_LOYALTY_PASSWORD"],
        connect_timeout=5,
    )
    if connection.server_version != 150013:
        connection.close()
        raise RuntimeError("Expected the qualified PostgreSQL 15.13 runtime")
    return connection


@contextmanager
def stage(label, evidence):
    """Yield only after dbt has seeded, built and tested a private schema."""
    evidence = evidence.resolve()
    if evidence.is_relative_to(ROOT):
        raise ValueError("Evidence must be outside the worktree")
    batches = SNAPSHOTS[label]
    evidence.mkdir()
    project = evidence / "project"
    shutil.copytree(ROOT / "dbt_loyalty", project,
                    ignore=shutil.ignore_patterns("logs", "target", ".user.yml"))
    build_inputs(project, evidence / "input", batches, reverse=label == "reversed_rows")
    schema = f"loyalty_candidate_{uuid4().hex}"
    env = dict(os.environ, LOYALTY_PG_SCHEMA=schema, DBT_TARGET_PATH=str(evidence / "target"),
               DBT_LOG_PATH=str(evidence / "logs"), DBT_SEND_ANONYMOUS_USAGE_STATS="false",
               DBT_USE_COLORS="false")
    with closing(_connect()) as cleanup:
        try:
            run_dbt(Path(sys.executable).with_name("dbt.exe"), project, evidence, env)
            yield _Candidate(schema, label, evidence)
        finally:
            with cleanup, cleanup.cursor() as cursor:
                cursor.execute(sql.SQL("drop schema if exists {} cascade").format(
                    sql.Identifier(schema),
                ))


def _validate(cursor, candidate):
    cursor.execute(sql.SQL("set local search_path to {}, pg_catalog, pg_temp").format(
        sql.Identifier(candidate.schema),
    ))
    observed, types = read_postgres(cursor)
    label = candidate.label
    errors = compare({label: observed}, expected={label: frozen_results()[label]}, schema=CONTRACT)
    if errors:
        raise ValidationError("\n".join(errors))
    layout = [
        (relation, column, kind)
        for relation, (stage_name, kinds) in LAYOUT.items()
        for column, kind in zip(CONTRACT[stage_name].columns, kinds, strict=True)
    ]
    if [column for column in types if column[0] in LAYOUT] != layout:
        raise ValidationError("Candidate PostgreSQL column layout differs from the publication contract")
    rows = [
        (relation, sorted(rows_for(observed[stage_name], CONTRACT[stage_name])))
        for relation, (stage_name, _) in LAYOUT.items()
    ]
    payload = json.dumps(["loyalty-publication/v1", layout, rows], separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _ledger_exists(cursor):
    cursor.execute("select to_regclass('loyalty_consumer.publications') is not null")
    return cursor.fetchone()[0]


def _status(cursor, version):
    cursor.execute("""
        select version from loyalty_consumer.publications order by publication_number desc
    """)
    versions = [row[0] for row in cursor.fetchall()]
    if version not in versions:
        return "uncommitted"
    return "current" if versions[0] == version else "superseded"


def recover(connection, version):
    """Report commit state from the publication ledger using a fresh transaction."""
    if connection.get_transaction_status() != TRANSACTION_STATUS_IDLE:
        raise ValueError("Recovery needs an idle connection")
    with connection, connection.cursor() as cursor:
        return _status(cursor, version) if _ledger_exists(cursor) else "uncommitted"


def promote(connection, candidate, *, _before_commit=None):
    """Validate then replace all published rows and append the ledger in one commit."""
    if connection.autocommit or connection.get_transaction_status() != TRANSACTION_STATUS_IDLE:
        raise ValueError("Promotion needs an idle connection with autocommit disabled")
    with connection, connection.cursor() as cursor:
        cursor.execute("set transaction isolation level repeatable read")
        version = _validate(cursor, candidate)
        dump(candidate.evidence / "candidate-version.json", {"version": version})
        initial = not _ledger_exists(cursor)
        if initial:
            # Fail closed on any pre-existing unmanaged consumer schema.
            cursor.execute("create schema loyalty_consumer")
            cursor.execute("""
                create table loyalty_consumer.publications (
                    publication_number bigint generated always as identity primary key,
                    version text not null unique
                )
            """)
        elif _status(cursor, version) != "uncommitted":
            return version

        for relation in LAYOUT:
            target = sql.Identifier(CONSUMER, relation)
            source = sql.Identifier(candidate.schema, relation)
            if initial:
                cursor.execute(sql.SQL("create table {} as table {}").format(target, source))
            else:
                cursor.execute(sql.SQL("delete from {}").format(target))
                cursor.execute(sql.SQL("insert into {} table {}").format(target, source))
        cursor.execute("insert into loyalty_consumer.publications (version) values (%s)", (version,))
        if _before_commit is not None:
            _before_commit(version)
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    publish = commands.add_parser("publish")
    publish.add_argument("snapshot", choices=SNAPSHOTS)
    publish.add_argument("--evidence", required=True, type=Path)
    recovery = commands.add_parser("recover")
    recovery.add_argument("version")
    args = parser.parse_args()
    with closing(_connect()) as writer:
        if args.command == "publish":
            with stage(args.snapshot, args.evidence) as candidate:
                version = promote(writer, candidate)
            print(json.dumps({"version": version, "state": recover(writer, version)}))
        else:
            print(recover(writer, args.version))


if __name__ == "__main__":
    main()
