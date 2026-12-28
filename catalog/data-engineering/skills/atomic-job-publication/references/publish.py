import argparse
from contextlib import closing
from pathlib import Path
import sqlite3


SCHEMA = """
CREATE TABLE IF NOT EXISTS release (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    previous INTEGER NOT NULL,
    total INTEGER NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS balance (
    release_id INTEGER NOT NULL REFERENCES release(id),
    account TEXT NOT NULL,
    cents INTEGER NOT NULL,
    PRIMARY KEY (release_id, account)
) STRICT;
CREATE TABLE IF NOT EXISTS publication (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    head INTEGER REFERENCES release(id)
) STRICT;
INSERT OR IGNORE INTO publication VALUES (1, NULL);
"""


def publish(path: Path, previous: int, batch: int, a: int, b: int, pause_before: bool) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        release = db.execute("SELECT previous FROM release WHERE id = ?", (batch,)).fetchone()
        balances = [("A", a), ("B", b)]
        if release is not None:
            existing = db.execute(
                "SELECT account, cents FROM balance WHERE release_id = ? ORDER BY account", (batch,)
            ).fetchall()
            if release != (previous,) or existing != balances:
                raise ValueError("batch ID already used with different inputs")
            return

        head, = db.execute("SELECT COALESCE(head, 0) FROM publication").fetchone()
        if previous != head:
            raise ValueError("previous release is no longer current")

        db.execute("INSERT INTO release VALUES (?, ?, ?)", (batch, previous, a + b))
        db.executemany(
            "INSERT INTO balance VALUES (?, ?, ?)",
            [(batch, account, cents) for account, cents in balances],
        )
        db.execute("UPDATE publication SET head = ? WHERE singleton = 1", (batch,))
        if pause_before:
            input("Prepared; press Enter to commit.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("previous", type=int)
    parser.add_argument("batch", type=int)
    parser.add_argument("account_a_cents", type=int)
    parser.add_argument("account_b_cents", type=int)
    parser.add_argument("--pause", choices=("before-commit", "after-commit"))
    args = parser.parse_args()
    try:
        publish(
            args.database, args.previous, args.batch,
            args.account_a_cents, args.account_b_cents, args.pause == "before-commit",
        )
        if args.pause == "after-commit":
            input("Durable; press Enter to acknowledge.\n")
    except (ValueError, EOFError, OverflowError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
    print("Committed.", flush=True)
