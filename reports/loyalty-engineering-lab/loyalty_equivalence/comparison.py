"""Typed readback contract shared by SQLite and PostgreSQL adapters."""

from collections import Counter
from collections.abc import Mapping
from decimal import Decimal
from typing import NamedTuple

from .oracle import EXPECTED


class Stage(NamedTuple):
    key_size: int | None
    columns: dict


EVENT = dict(purchase_id=str, event_id=str, revision=int, points=int)
BALANCE = Stage(1, dict(account_id=str, points=int))
SCHEMA = {
    "outcome": Stage(1, dict(status=str)),
    "archive": Stage(1, dict(
        batch_ordinal=int, accounts_csv=bytes, purchases_csv=bytes, accruals_csv=bytes,
    )),
    "deliveries": Stage(1, dict(delivery_ordinal=int, **EVENT)),
    "accounts": Stage(1, dict(account_id=str)),
    "purchases": Stage(1, dict(purchase_id=str, account_id=str)),
    "versions": Stage(3, EVENT),
    "current": Stage(2, EVENT),
    "transactions": Stage(1, dict(purchase_id=str, partner_code=str, recorded_amount_cents=int)),
    "lines": Stage(2, dict(
        purchase_id=str, line_number=int, category_code=str, amount_cents=int, is_eligible=bool,
    )),
    "gross": BALANCE,
    "available": BALANCE,
    "account_accrual_totals": Stage(1, dict(account_id=str, current_event_count=int, accrued_points=int)),
    "eligible_purchase_amounts": Stage(1, dict(
        purchase_id=str, line_amount_cents=int | None, eligible_amount_cents=int | None,
    )),
    "purchases_by_partner_category": Stage(2, dict(
        partner_code=str, category_code=str, purchase_count=int, gross_line_amount_cents=int,
    )),
    "transaction_points_reconciliation": Stage(1, dict(
        purchase_id=str, account_id=str | None, recorded_amount_cents=int | None,
        line_amount_cents=int | None, eligible_amount_cents=int | None, expected_points=int | None,
        accrued_points=int, missing_purchase=bool, missing_account=bool, missing_transaction=bool,
        missing_lines=bool, amount_mismatch=bool | None, points_mismatch=bool | None,
    )),
}


def normalize(value, kind):
    if value is None and isinstance(None, kind):
        return None
    if type(value) is str and isinstance(value, kind):
        return value
    if isinstance(0, kind):
        if type(value) is int:
            return value
        if isinstance(value, Decimal) and value.is_finite() and value == value.to_integral_value():
            return int(value)
    if isinstance(False, kind) and not isinstance(0, kind):
        if type(value) is bool or (type(value) is int and value in (0, 1)):
            return bool(value)
    if kind is bytes:
        if isinstance(value, (bytes, bytearray, memoryview)):
            return bytes(value)
        # JSON transports byte strings as canonical lowercase hex.
        if type(value) is str:
            try:
                decoded = bytes.fromhex(value)
            except ValueError:
                pass
            else:
                if decoded.hex() == value:
                    return decoded
    raise ValueError(f"expected {kind!s}, got {value!r} ({type(value).__name__})")


def rows_for(rows, stage):
    if isinstance(rows, (Mapping, str, bytes)):
        raise ValueError("expected an iterable of positional rows")
    for number, row in enumerate(rows, 1):
        if isinstance(row, (Mapping, str, bytes)) or len(row) != len(stage.columns):
            raise ValueError(f"row {number}: expected columns {tuple(stage.columns)}")
        values = []
        for (name, kind), value in zip(stage.columns.items(), row, strict=True):
            try:
                values.append(normalize(value, kind))
            except ValueError as error:
                raise ValueError(f"row {number}, {name}: {error}") from error
        yield tuple(values)


def compare(readback, *, expected=EXPECTED, schema=SCHEMA):
    """Compare all checkpoints and stages required by the supplied contract."""
    errors = []
    if not isinstance(readback, Mapping):
        return ["readback: expected a mapping of checkpoints"]
    errors.extend(f"{name}: unexpected checkpoint" for name in sorted(readback.keys() - expected.keys()))
    for checkpoint, expected_stages in expected.items():
        if checkpoint not in readback:
            errors.append(f"{checkpoint}: missing checkpoint")
            continue
        observed = readback[checkpoint]
        if not isinstance(observed, Mapping):
            errors.append(f"{checkpoint}: expected a mapping of stages")
            continue
        errors.extend(
            f"{checkpoint}/{name}: unexpected stage" for name in sorted(observed.keys() - schema.keys())
        )
        for name, stage in schema.items():
            path = f"{checkpoint}/{name}"
            if name not in observed:
                errors.append(f"{path}: missing stage")
                continue
            try:
                actual = Counter(rows_for(observed[name], stage))
            except (TypeError, ValueError) as error:
                errors.append(f"{path}: {error}")
                continue
            wanted = Counter(rows_for(expected_stages[name], stage))
            if stage.key_size is not None:
                grain = Counter()
                for row, count in actual.items():
                    grain[row[:stage.key_size]] += count
                for key, count in sorted(grain.items(), key=lambda item: repr(item[0])):
                    if count > 1:
                        errors.append(f"{path}: duplicate key {key!r} ({count} rows)")
            for label, difference in (("missing", wanted - actual), ("unexpected", actual - wanted)):
                for row, count in sorted(difference.items(), key=lambda item: repr(item[0])):
                    errors.append(f"{path}: {label} {count} x {row!r}")
    return errors
