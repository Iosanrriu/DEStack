"""Spend points from a local incremental loyalty database."""

from contextlib import contextmanager
from pathlib import Path


_ACCOUNT_POINTS = (
    Path(__file__).resolve().parents[1] / "sql" / "account_points.sql"
).read_text(encoding="utf-8").strip().removesuffix(";")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS main.redemption_requests (
    request_id TEXT PRIMARY KEY CHECK (request_id <> ''),
    account_id TEXT NOT NULL CHECK (account_id <> ''),
    points INTEGER NOT NULL CHECK (points > 0),
    status TEXT NOT NULL CHECK (status IN ('redeemed', 'insufficient_balance'))
) STRICT
"""


def _has_table(database, name):
    return database.execute(
        "SELECT 1 FROM main.sqlite_schema WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone() is not None


@contextmanager
def _transaction(database, *, write=False):
    if database.in_transaction:
        raise ValueError("Redemption requires an idle connection")
    try:
        database.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if not _has_table(database, "raw_batches") or database.execute(
            "SELECT 1 FROM raw_batches LIMIT 1"
        ).fetchone() is None:
            raise ValueError("Redemption requires committed incremental intake")
        yield
        database.execute("COMMIT")
    except BaseException:
        if database.in_transaction:
            database.execute("ROLLBACK")
        raise


def _validate_identifier(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonblank string")


def _balance(database, account_id):
    earned = database.execute(
        f"SELECT points FROM ({_ACCOUNT_POINTS}) WHERE account_id = ?", (account_id,)
    ).fetchone()
    if earned is None:
        raise ValueError(f"Unknown account: {account_id}")
    if not _has_table(database, "redemption_requests"):
        return earned[0]
    spent, = database.execute(
        """
        SELECT coalesce(sum(points), 0)
        FROM main.redemption_requests
        WHERE account_id = ? AND status = 'redeemed'
        """,
        (account_id,),
    ).fetchone()
    return max(0, earned[0] - spent)


def available_balance(database, account_id):
    """Return spendable points from a single committed database snapshot."""
    _validate_identifier(account_id, "account_id")
    with _transaction(database):
        return _balance(database, account_id)


def redeem(database, request_id, account_id, points):
    """Commit a redemption decision or return the decision for an exact replay."""
    _validate_identifier(request_id, "request_id")
    _validate_identifier(account_id, "account_id")
    if type(points) is not int or not 0 < points <= 2**63 - 1:
        raise ValueError("points must be a positive SQLite integer")

    with _transaction(database, write=True):
        database.execute(_SCHEMA)
        previous = database.execute(
            "SELECT account_id, points, status FROM main.redemption_requests WHERE request_id = ?",
            (request_id,),
        ).fetchone()
        if previous is not None:
            original_account, original_points, status = previous
            if (original_account, original_points) != (account_id, points):
                raise ValueError("Request ID is already bound to another payload")
            return status

        status = "redeemed" if _balance(database, account_id) >= points else "insufficient_balance"
        database.execute(
            """
            INSERT INTO main.redemption_requests (request_id, account_id, points, status)
            VALUES (?, ?, ?, ?)
            """,
            (request_id, account_id, points, status),
        )
        return status
