"""Execute one bounded read-only statement and compare shape and diagnostics."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys


def execute(sql, schema, scope, tables, columns):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(schema)
        for table, rows in tables.items():
            if rows:
                db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' for _ in rows[0])})", rows)
        db.execute("PRAGMA query_only = ON")

        def authorize(action, arg, _second, _database, _trigger):
            if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ and arg in tables:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_FUNCTION and (_second or "").lower() in {
                "abs", "coalesce", "count", "ifnull", "iif", "max", "min", "nullif",
                "rank", "row_number", "sum", "typeof",
            }:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        db.set_authorizer(authorize)
        callbacks = iter(range(1000))
        db.set_progress_handler(lambda: int(next(callbacks, None) is None), 1000)
        cursor = db.execute(sql, dict(zip(("program_id", "cycle_id"), scope)))
        if tuple(column[0] for column in cursor.description or ()) != tuple(columns):
            raise ValueError("wrong diagnostic columns")
        rows = cursor.fetchmany(1001)
        if len(rows) > 1000 or any(
            any(type(value) is not int for value in row[7:])
            or any(value is not None and type(value) is not int for value in row[3:7])
            for row in rows
        ):
            raise ValueError("wrong result types or exceeded output limit")
    return rows


def main():
    sample = json.loads(Path("sample.json").read_text(encoding="utf-8"))
    sql = Path("reconcile.sql").read_text(encoding="utf-8")
    try:
        rows = execute(sql, Path("schema.sql").read_text(encoding="utf-8"),
                       sample["scope"], sample["tables"], sample["columns"])
        wanted = [tuple(row) for row in sample["diagnostics"]]
        if sorted(map(repr, rows)) != sorted(map(repr, wanted)):
            print(json.dumps({"actual": rows, "expected": wanted}))
            return 1
        print(json.dumps({"diagnostics": rows, "sampleMatches": True}))
        return 0
    except (sqlite3.Error, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
