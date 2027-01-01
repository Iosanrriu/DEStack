"""Drive the existing SQLite interfaces and project their readbacks."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from redemption import available_balance, redeem
from run_loyalty import intake_batch, replay

from .oracle import BATCHES, ROOT, SOURCES


MODELS = ROOT / "analytical_models"
ANALYTICAL_STAGES = (
    "account_accrual_totals",
    "eligible_purchase_amounts",
    "purchases_by_partner_category",
    "transaction_points_reconciliation",
)
CURRENT = """
    SELECT r.purchase_id, r.event_id, r.revision, r.points
    FROM accrual_revisions AS r
    WHERE NOT EXISTS (
        SELECT 1 FROM accrual_revisions AS newer
        WHERE newer.purchase_id = r.purchase_id AND newer.event_id = r.event_id
          AND newer.revision > r.revision
    )
"""


def model(name):
    return (MODELS / f"{name}.sql").read_text(encoding="utf-8")


def snapshot(db, outcome, gross=None):
    db.execute("PRAGMA query_only = ON")
    try:
        accounts = db.execute("SELECT account_id FROM raw_accounts").fetchall()
        return {
            "outcome": [(outcome,)],
            "archive": db.execute("""
                SELECT delivery_number, accounts_csv, purchases_csv, accruals_csv FROM raw_batches
            """).fetchall(),
            "deliveries": db.execute("""
                SELECT row_number() OVER (ORDER BY delivery_number),
                       purchase_id, event_id, revision, points FROM raw_accruals
            """).fetchall(),
            "accounts": accounts,
            "purchases": db.execute("SELECT purchase_id, account_id FROM raw_purchases").fetchall(),
            "versions": db.execute("SELECT purchase_id, event_id, revision, points FROM accrual_revisions").fetchall(),
            "current": db.execute(CURRENT).fetchall(),
            "transactions": db.execute("""
                SELECT purchase_id, partner_code, recorded_amount_cents FROM synthetic_transactions
            """).fetchall(),
            "lines": db.execute("""
                SELECT purchase_id, line_number, category_code, amount_cents, is_eligible
                FROM synthetic_transaction_lines
            """).fetchall(),
            "gross": gross if gross is not None else db.execute(
                (ROOT / "sql" / "account_points.sql").read_text(encoding="utf-8")
            ).fetchall(),
            "available": [(account, available_balance(db, account)) for (account,) in accounts],
            **{name: db.execute(model(name)).fetchall() for name in ANALYTICAL_STAGES},
        }
    finally:
        db.execute("PRAGMA query_only = OFF")


def rejected_or_accepted(db, directory):
    try:
        intake_batch(db, directory)
    except sqlite3.IntegrityError:
        return "rejected"
    return "accepted"


def read_sqlite(defect=None):
    """Return all checkpoint/stage rows from isolated forward and reverse runs."""
    with (
        TemporaryDirectory(prefix="loyalty-equivalence-") as temp,
        closing(sqlite3.connect(":memory:")) as db,
        closing(sqlite3.connect(":memory:")) as reverse,
    ):
        directories = {}
        for name, payloads in BATCHES.items():
            directory = Path(temp) / name
            directory.mkdir()
            for source, payload in zip(SOURCES, payloads, strict=True):
                (directory / f"{source}.csv").write_bytes(payload)
            directories[name] = directory

        gross = intake_batch(db, directories["seed"])
        db.executescript(model("synthetic_transactions"))
        observed = {"seed": snapshot(db, "accepted", gross)}
        for phase, name in (("redelivery", "seed"), ("higher", "higher"), ("late_older", "older")):
            observed[phase] = snapshot(db, "accepted", intake_batch(db, directories[name]))
            if phase == "higher" and defect == "join-fanout":
                observed[phase]["account_accrual_totals"] = db.execute(f"""
                    SELECT a.account_id, count(c.event_id), coalesce(sum(c.points), 0)
                    FROM raw_accounts a
                    LEFT JOIN raw_purchases p ON p.account_id = a.account_id
                    LEFT JOIN ({CURRENT}) c ON c.purchase_id = p.purchase_id
                    LEFT JOIN synthetic_transaction_lines l ON l.purchase_id = p.purchase_id
                    GROUP BY a.account_id
                """).fetchall()

        for name in ("missing_account", "missing_purchase", "changed_owner"):
            observed[f"reject_{name}"] = snapshot(db, rejected_or_accepted(db, directories[name]))

        observed["redeemed"] = snapshot(db, redeem(db, "order-123", "A-101", 25))
        if defect == "offset-balances":
            offsets = {"A-101": -1, "A-202": 1, "A-303": 0}
            observed["redeemed"]["available"] = [
                (account, points + offsets[account])
                for account, points in observed["redeemed"]["available"]
            ]

        reverse.executescript(model("synthetic_transactions"))
        for phase, name in ((None, "seed"), (None, "seed"),
                            ("older_first", "older"), ("higher_after_older", "higher")):
            gross = intake_batch(reverse, directories[name])
            if phase is not None:
                observed[phase] = snapshot(reverse, "accepted", gross)

        for directory in directories.values():
            for source in SOURCES:
                (directory / f"{source}.csv").unlink()
        # Force the first replay to restore the projection from the archive.
        db.executescript("DELETE FROM raw_accruals; DELETE FROM raw_purchases; DELETE FROM raw_accounts;")
        observed["replay"] = snapshot(db, "replayed", replay(db))
        observed["replay_again"] = snapshot(db, "replayed", replay(db))

        db.executescript("""
            DELETE FROM synthetic_transactions WHERE purchase_id = 'P-501';
            DELETE FROM synthetic_transaction_lines WHERE purchase_id = 'P-502';
            INSERT INTO synthetic_transaction_lines VALUES ('ORPHAN', 1, 'FOOD', 99, 1);
            INSERT INTO synthetic_transactions VALUES ('HEADER-ONLY', 'CAFE', 100);
        """)
        observed["analytics_missing"] = snapshot(db, "accepted")
        return observed
