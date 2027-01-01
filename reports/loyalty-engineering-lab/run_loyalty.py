"""Run the synthetic loyalty report."""

import argparse
from contextlib import closing, contextmanager
import csv
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
import sqlite3


ROOT = Path(__file__).resolve().parent
SOURCES = {
    "accounts": (
        ("account_id",),
        "INSERT INTO raw_accounts (account_id) VALUES (?)",
    ),
    "purchases": (
        ("purchase_id", "account_id"),
        "INSERT INTO raw_purchases (purchase_id, account_id) VALUES (?, ?)",
    ),
    "accruals": (
        ("purchase_id", "event_id", "revision", "points"),
        """
        INSERT INTO raw_accruals (purchase_id, event_id, revision, points)
        VALUES (?, ?, ?, ?)
        """,
    ),
}
REDELIVERY = {
    "accounts": " ON CONFLICT (account_id) DO NOTHING",
    "purchases": " ON CONFLICT (purchase_id) DO UPDATE SET account_id = excluded.account_id",
    "accruals": "",
}


@contextmanager
def _write_transaction(database, *, incremental=False):
    if database.in_transaction:
        raise ValueError("Reconciliation needs a connection outside a transaction")
    schema = (ROOT / "sql" / "snapshot.sql").read_text(encoding="utf-8")
    if incremental:
        schema += (ROOT / "sql" / "incremental.sql").read_text(encoding="utf-8")
    database.execute("PRAGMA foreign_keys = ON")
    try:
        database.executescript("BEGIN IMMEDIATE;\n" + schema)
        yield
        database.execute("COMMIT")
    except BaseException:
        if database.in_transaction:
            database.execute("ROLLBACK")
        raise


def _read_batch(directory):
    return tuple((directory / f"{name}.csv").read_bytes() for name in SOURCES)


def _load_batch(database, payloads, *, incremental=False):
    for (name, (columns, insert)), payload in zip(SOURCES.items(), payloads, strict=True):
        with TextIOWrapper(BytesIO(payload), encoding="utf-8", newline="") as source:
            rows = csv.reader(source, strict=True)
            if tuple(next(rows, ())) != columns:
                raise ValueError(f"Unexpected columns in {name}.csv")
            if incremental:
                insert += REDELIVERY[name]
            database.executemany(insert, rows)


def _clear_projection(database):
    for name in reversed(SOURCES):
        database.execute(f"DELETE FROM raw_{name}")


def _has_history(database):
    return database.execute("SELECT 1 FROM raw_batches LIMIT 1").fetchone() is not None


def _checked_report(database):
    conflict = database.execute(
        """
        SELECT purchase_id, event_id, revision
        FROM accrual_revisions
        GROUP BY purchase_id, event_id, revision
        HAVING count(*) > 1
        ORDER BY purchase_id, event_id, revision
        LIMIT 1
        """
    ).fetchone()
    if conflict is not None:
        raise ValueError(f"Conflicting points for accrual revision {conflict}")
    report = (ROOT / "sql" / "account_points.sql").read_text(encoding="utf-8")
    return [list(row) for row in database.execute(report)]


def reconcile(database, fixture_dir):
    """Replace the local snapshot and return ordered [account_id, points] rows."""
    with _write_transaction(database):
        if _has_history(database):
            raise ValueError("Snapshot reconciliation cannot replace incremental history")
        _clear_projection(database)
        _load_batch(database, _read_batch(fixture_dir))
        return _checked_report(database)


def intake_batch(database, batch_dir):
    """Archive one CSV delivery and apply it atomically to the account report."""
    payloads = _read_batch(batch_dir)
    with _write_transaction(database, incremental=True):
        if not _has_history(database) and database.execute(
            "SELECT 1 FROM raw_accounts LIMIT 1"
        ).fetchone() is not None:
            raise ValueError("Seed an empty incremental database from the original CSVs")
        database.execute(
            "INSERT INTO raw_batches (accounts_csv, purchases_csv, accruals_csv) VALUES (?, ?, ?)",
            payloads,
        )
        _load_batch(database, payloads, incremental=True)
        return _checked_report(database)


def replay(database):
    """Rebuild the normalized rows from the committed CSV delivery archive."""
    with _write_transaction(database, incremental=True):
        if not _has_history(database):
            raise ValueError("Replay requires a committed incremental delivery")
        _clear_projection(database)
        for payloads in database.execute("""
            SELECT accounts_csv, purchases_csv, accruals_csv
            FROM raw_batches ORDER BY delivery_number
        """):
            _load_batch(database, payloads, incremental=True)
        return _checked_report(database)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture_dir", nargs="?", type=Path, default=ROOT / "fixtures")
    parser.add_argument("--database", type=Path, help="SQLite file for incremental intake")
    parser.add_argument("--replay", action="store_true", help="Rebuild from the database archive")
    args = parser.parse_args()
    if args.replay and args.database is None:
        parser.error("--replay requires --database")
    with closing(sqlite3.connect(args.database or ":memory:")) as database:
        if args.replay:
            report = replay(database)
        elif args.database is not None:
            report = intake_batch(database, args.fixture_dir)
        else:
            report = reconcile(database, args.fixture_dir)
        print(json.dumps(report))


if __name__ == "__main__":
    main()
