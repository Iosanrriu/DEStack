"""Frozen observations derived from the public contracts and synthetic inputs."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("accounts", "purchases", "accruals")
ACCOUNTS = b"account_id\r\n"
PURCHASES = b"purchase_id,account_id\r\n"
ACCRUALS = b"purchase_id,event_id,revision,points\r\n"


def batch(purchases=b"", accruals=b""):
    return ACCOUNTS, PURCHASES + purchases, ACCRUALS + accruals


BATCHES = {
    "seed": tuple((ROOT / "fixtures" / f"{name}.csv").read_bytes() for name in SOURCES),
    "higher": batch(b"P-501,A-101\r\n", b'P-501,"E-1",4,080\r\nP-501,E-2,1,80\r\nP-501,E-2,1,80\r\n'),
    "older": batch(accruals=b"P-501,E-1,3,60\r\n"),
    # Each rejected batch contains an otherwise valid change before the error.
    "missing_account": batch(b"P-504,A-303\r\nP-505,A-999\r\n"),
    "missing_purchase": batch(b"P-504,A-303\r\n", b"P-504,E-1,1,5\r\nP-999,E-1,1,5\r\n"),
    "changed_owner": batch(b"P-504,A-303\r\nP-501,A-202\r\n"),
}

# Rows at delivery grain, before deduplication; their ordinals are derived from
# the fixed delivery order, not from engine-specific surrogate keys.
DELIVERED = {
    "seed": (
        ("P-501", "E-1", 1, 100), ("P-501", "E-1", 1, 100),
        ("P-502", "E-1", 1, 65), ("P-503", "E-1", 1, 40),
        ("P-501", "E-1", 2, 70), ("P-501", "E-1", 2, 70),
    ),
    "higher": (("P-501", "E-1", 4, 80), ("P-501", "E-2", 1, 80), ("P-501", "E-2", 1, 80)),
    "older": (("P-501", "E-1", 3, 60),),
}

BASE_VERSIONS = (
    ("P-501", "E-1", 1, 100), ("P-501", "E-1", 2, 70),
    ("P-502", "E-1", 1, 65), ("P-503", "E-1", 1, 40),
)
HIGHER_VERSIONS = (("P-501", "E-1", 4, 80), ("P-501", "E-2", 1, 80))
OLDER_VERSION = (("P-501", "E-1", 3, 60),)
OTHER_CURRENT = (("P-502", "E-1", 1, 65), ("P-503", "E-1", 1, 40))
OTHER_GROSS = (("A-202", 40), ("A-303", 0))
OTHER_ACCRUALS = (("A-202", 1, 40), ("A-303", 0, 0))
OTHER_RECONCILIATION = (
    ("P-502", "A-101", 6500, 6500, 6500, 65, 65, 0, 0, 0, 0, 0, 0),
    ("P-503", "A-202", 4050, 4050, 4050, 40, 40, 0, 0, 0, 0, 0, 0),
)

TRANSACTIONS = (("P-501", "CAFE", 7500), ("P-502", "CAFE", 6500), ("P-503", "SHOP", 4050))
LINES = (
    ("P-501", 1, "FOOD", 3500, 1), ("P-501", 2, "FOOD", 3500, 1),
    ("P-501", 3, "EXTRAS", 500, 0), ("P-502", 1, "FOOD", 6500, 1),
    ("P-503", 1, "GOODS", 1999, 1), ("P-503", 2, "GOODS", 2051, 1),
)

BASE = {
    "outcome": (("accepted",),),
    "accounts": (("A-101",), ("A-202",), ("A-303",)),
    "purchases": (("P-501", "A-101"), ("P-502", "A-101"), ("P-503", "A-202")),
    "versions": BASE_VERSIONS,
    "current": (("P-501", "E-1", 2, 70),) + OTHER_CURRENT,
    "transactions": TRANSACTIONS,
    "lines": LINES,
    "gross": (("A-101", 135),) + OTHER_GROSS,
    "available": (("A-101", 135),) + OTHER_GROSS,
    "account_accrual_totals": (("A-101", 2, 135),) + OTHER_ACCRUALS,
    "eligible_purchase_amounts": (
        ("P-501", 7500, 7000), ("P-502", 6500, 6500), ("P-503", 4050, 4050),
    ),
    "purchases_by_partner_category": (
        ("CAFE", "EXTRAS", 1, 500), ("CAFE", "FOOD", 2, 13500), ("SHOP", "GOODS", 1, 4050),
    ),
    "transaction_points_reconciliation": (
        ("P-501", "A-101", 7500, 7500, 7000, 70, 70, 0, 0, 0, 0, 0, 0),
    ) + OTHER_RECONCILIATION,
}

HIGHER = {
    **BASE,
    "versions": BASE_VERSIONS + HIGHER_VERSIONS,
    "current": HIGHER_VERSIONS + OTHER_CURRENT,
    "gross": (("A-101", 225),) + OTHER_GROSS,
    "available": (("A-101", 225),) + OTHER_GROSS,
    "account_accrual_totals": (("A-101", 3, 225),) + OTHER_ACCRUALS,
    "transaction_points_reconciliation": (
        ("P-501", "A-101", 7500, 7500, 7000, 70, 160, 0, 0, 0, 0, 0, 1),
    ) + OTHER_RECONCILIATION,
}

OLDER_FIRST = {
    **BASE,
    "versions": BASE_VERSIONS + OLDER_VERSION,
    "current": OLDER_VERSION + OTHER_CURRENT,
    "gross": (("A-101", 125),) + OTHER_GROSS,
    "available": (("A-101", 125),) + OTHER_GROSS,
    "account_accrual_totals": (("A-101", 2, 125),) + OTHER_ACCRUALS,
    "transaction_points_reconciliation": (
        ("P-501", "A-101", 7500, 7500, 7000, 70, 60, 0, 0, 0, 0, 0, 1),
    ) + OTHER_RECONCILIATION,
}

FINAL = {**HIGHER, "versions": BASE_VERSIONS + HIGHER_VERSIONS + OLDER_VERSION}
REDEEMED = {**FINAL, "outcome": (("redeemed",),), "available": (("A-101", 200),) + OTHER_GROSS}
REPLAYED = {**REDEEMED, "outcome": (("replayed",),)}
MISSING_ANALYTICS = {
    **REDEEMED,
    "outcome": (("accepted",),),
    "transactions": TRANSACTIONS[1:] + (("HEADER-ONLY", "CAFE", 100),),
    "lines": tuple(row for row in LINES if row[0] != "P-502") + (("ORPHAN", 1, "FOOD", 99, 1),),
    "eligible_purchase_amounts": (
        ("P-501", 7500, 7000), ("P-502", None, None), ("P-503", 4050, 4050),
    ),
    "purchases_by_partner_category": (("SHOP", "GOODS", 1, 4050),),
    "transaction_points_reconciliation": (
        ("HEADER-ONLY", None, 100, None, None, None, 0, 1, 0, 0, 1, None, None),
        ("ORPHAN", None, None, 99, 99, 0, 0, 1, 0, 1, 0, None, 0),
        ("P-501", "A-101", None, 7500, 7000, 70, 160, 0, 0, 1, 0, None, 1),
        ("P-502", "A-101", 6500, None, None, None, 65, 0, 0, 0, 1, None, None),
        OTHER_RECONCILIATION[1],
    ),
}


def at(snapshot, *deliveries):
    return {
        **snapshot,
        "archive": tuple((i, *BATCHES[name]) for i, name in enumerate(deliveries, 1)),
        "deliveries": tuple(
            (i, *row)
            for i, row in enumerate((row for name in deliveries for row in DELIVERED[name]), 1)
        ),
    }


FORWARD = ("seed", "seed", "higher", "older")
EXPECTED = {
    "seed": at(BASE, "seed"),
    "redelivery": at(BASE, "seed", "seed"),
    "higher": at(HIGHER, *FORWARD[:3]),
    "late_older": at(FINAL, *FORWARD),
    "reject_missing_account": at({**FINAL, "outcome": (("rejected",),)}, *FORWARD),
    "reject_missing_purchase": at({**FINAL, "outcome": (("rejected",),)}, *FORWARD),
    "reject_changed_owner": at({**FINAL, "outcome": (("rejected",),)}, *FORWARD),
    "redeemed": at(REDEEMED, *FORWARD),
    "replay": at(REPLAYED, *FORWARD),
    "replay_again": at(REPLAYED, *FORWARD),
    "analytics_missing": at(MISSING_ANALYTICS, *FORWARD),
    "older_first": at(OLDER_FIRST, "seed", "seed", "older"),
    "higher_after_older": at(FINAL, "seed", "seed", "older", "higher"),
}
