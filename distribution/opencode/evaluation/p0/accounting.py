"""Append-only observations and fail-closed spend admission (USD decimal strings)."""
import argparse
from contextlib import closing
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sqlite3


TERMINAL = {"succeeded", "failed", "interrupted", "cancelled"}
KINDS = {"authorization", "inventory", "state", "usage", "charge", "billing_close"}


def usd(value):
    if not isinstance(value, str):
        raise ValueError("USD must be a decimal string")
    try:
        value = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid USD") from exc
    if not value.is_finite() or value < 0 or value > 10_000_000 or value.as_tuple().exponent < -20:
        raise ValueError("invalid USD")
    return value


def identifiers(values):
    if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
        raise ValueError("expected list of nonempty identifiers")
    if len(set(values)) != len(values):
        raise ValueError("duplicate identifiers")
    return values


def validate(event):
    kind = event["kind"]
    identifiers([event["id"]])
    if kind not in KINDS or type(event["revision"]) is not int or event["revision"] < 0:
        raise ValueError("invalid event kind or revision")
    if kind == "inventory":
        if "session" in event:
            raise ValueError("inventory belongs to the whole experiment")
        identifiers(event["sessions"])
        if type(event["complete"]) is not bool:
            raise ValueError("inventory completeness required")
    else:
        identifiers([event["session"]])
    if kind == "authorization":
        identifiers([event["assignment"], event["model"]])
        if event["max_usd"] is not None:
            identifiers([event["bound_evidence"]])
            if event["bound_type"] not in {"isolated_provider_ceiling", "verified_no_charge"}:
                raise ValueError("estimate is not an enforceable ceiling")
            amount = usd(event["max_usd"])
            if event["bound_type"] == "verified_no_charge" and amount != 0:
                raise ValueError("no-charge ceiling must be zero")
    elif kind == "state":
        if event["state"] not in TERMINAL | {"created", "running"}:
            raise ValueError("unknown state")
        for field in ("parent", "initiated_by"):
            if event.get(field) is not None:
                identifiers([event[field]])
    elif kind == "usage":
        usd(event["native_usd"])
        expected = {"input", "output", "reasoning", "cache_read", "cache_write"}
        if set(event["tokens"]) != expected or any(
                type(n) is not int or n < 0 for n in event["tokens"].values()):
            raise ValueError("invalid token counters")
    elif kind == "charge":
        identifiers([event["charge"], event["provider_reference"]])
        usd(event["billed_usd"])
    elif kind == "billing_close":
        identifiers(event["charges"])
        identifiers([event["provider_reference"]])


def connect(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA synchronous = FULL")
    initialize(db)
    return db


def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, body TEXT NOT NULL)")


def append(db, events):
    for event in events:
        validate(event)
        body = json.dumps(event, sort_keys=True, separators=(",", ":"))
        old = db.execute("SELECT body FROM observations WHERE id=?", (event["id"],)).fetchone()
        if old is None:
            db.execute("INSERT INTO observations VALUES(?,?)", (event["id"], body))
        elif old[0] != body:
            raise ValueError("same event ID has conflicting contents")


def transaction(db, operation):
    db.execute("BEGIN IMMEDIATE")
    try:
        result = operation()
    except BaseException:
        db.rollback()
        raise
    db.commit()
    return result


def reports(db, limit):
    records = [json.loads(raw) for (raw,) in db.execute("SELECT body FROM observations")]
    latest = {}
    revisions = {}
    for item in records:
        key = (item["kind"], item.get("charge", item.get("session", "")))
        revision = item["revision"]
        signature = {k: v for k, v in item.items() if k != "id"}
        if revisions.setdefault((key, revision), signature) != signature:
            raise ValueError(f"conflicting revision: {key}")
        if key[0] == "charge" and key in latest and latest[key]["session"] != item["session"]:
            raise ValueError("charge cannot move between sessions")
        if key[0] == "authorization" and key in latest and revisions[(key, latest[key]["revision"])] != signature:
            raise ValueError("authorization is immutable")
        if key not in latest or latest[key]["revision"] < revision:
            latest[key] = item

    inventory = latest.get(("inventory", ""), {})
    actual = set(inventory.get("sessions", []))
    by_kind = {kind: {key: item for (group, key), item in latest.items() if group == kind}
               for kind in KINDS - {"inventory"}}
    actual |= set(by_kind["state"]) | set(by_kind["usage"]) | set(by_kind["billing_close"])
    actual |= {item["session"] for item in by_kind["charge"].values()}
    # A session disappearing from the latest listing must not erase its spend.
    actual |= {sid for item in records if item["kind"] == "inventory" for sid in item["sessions"]}
    authorized = by_kind["authorization"]
    reasons = []
    if not inventory.get("complete") or actual - set(inventory.get("sessions", [])):
        reasons.append("inventory incomplete or stale")
    if set(authorized) - actual:
        reasons.append("reserved sessions missing from inventory")
    if len({a["assignment"] for a in authorized.values()}) != len(authorized):
        reasons.append("assignment has multiple sessions")
    totals = {"native": Decimal(0), "verified": Decimal(0), "bounded": Decimal(0)}
    rows = {}
    for sid in sorted(actual | set(authorized)):
        auth = authorized.get(sid)
        state = by_kind["state"].get(sid, {})
        usage = by_kind["usage"].get(sid)
        close = by_kind["billing_close"].get(sid)
        charges = {cid: value for cid, value in by_kind["charge"].items() if value["session"] == sid}
        terminal = state.get("state") in TERMINAL
        native = usd(usage["native_usd"]) if usage else None
        confirmed = sum((usd(charge["billed_usd"]) for charge in charges.values()), Decimal(0))
        # A revision is stream-local; the close enumerates charge IDs and the provider's cutoff.
        sealed = bool(close and terminal and set(close["charges"]) == set(charges) and
                      all(c["revision"] <= close["revision"] for c in charges.values()))
        totals["native"] += native or Decimal(0)
        totals["verified"] += confirmed
        bound = usd(auth["max_usd"]) if auth and auth["max_usd"] is not None else None
        if not auth or state.get("parent") or state.get("initiated_by"):
            reasons.append(f"{sid}: unauthorized or auxiliary session")
        if not state:
            reasons.append(f"{sid}: no native state")
        elif auth and state.get("model") != auth["model"]:
            reasons.append(f"{sid}: model differs from authorization")
        if bound is None:
            reasons.append(f"{sid}: spend cannot be bounded")
        elif max(native or Decimal(0), confirmed) > bound:
            reasons.append(f"{sid}: observed cost exceeded reservation")
        else:
            totals["bounded"] += confirmed if sealed else bound
        rows[sid] = {
            "assignment": auth["assignment"] if auth else None,
            "state": state.get("state"), "parent": state.get("parent"),
            "initiated_by": state.get("initiated_by"),
            "model": state.get("model"), "tokens": usage["tokens"] if usage else None,
            "native_usd": str(native) if native is not None else None,
            "provider_charges_usd": str(confirmed) if charges or sealed else None,
            "provider_final": sealed, "charge_ids": sorted(charges),
        }
    if totals["bounded"] > limit:
        reasons.append("campaign limit exceeded")
    return {
        "inventory_revision": inventory.get("revision"),
        "unauthorized": sorted(actual - set(authorized)),
        "auxiliary": sorted(sid for sid, row in rows.items() if row["parent"] or row["initiated_by"]),
        "sessions": rows, "observations": len(records),
        "billing": "verified" if inventory.get("complete") and not reasons and
        all(r["provider_final"] and r["tokens"] is not None for r in rows.values()) else "provisional",
        "accept_new": not reasons, "blockers": reasons,
        "native_usd": str(totals["native"]), "provider_confirmed_usd": str(totals["verified"]),
        "reserved_upper_usd": str(totals["bounded"]) if not reasons else None,
        "remaining_budget_usd": str(limit - totals["bounded"]) if not reasons else None,
    }


def ingest(db, events, limit):
    def reconcile():
        append(db, events)
        return reports(db, limit)

    return transaction(db, reconcile)


def reserve_locked(db, event, limit):
    """Apply P0 admission within the caller's BEGIN IMMEDIATE transaction."""
    if not db.in_transaction:
        raise ValueError("reservation requires a write transaction")
    validate(event)
    if event["kind"] != "authorization" or event["max_usd"] is None:
        raise ValueError("reserve requires a verified ceiling")
    prior = db.execute("SELECT 1 FROM observations WHERE id=?", (event["id"],)).fetchone()
    if prior is not None:
        append(db, [event])
        return False
    summary = reports(db, limit)
    if not summary["accept_new"] or usd(event["max_usd"]) > usd(summary["remaining_budget_usd"]):
        raise ValueError("new spend cannot be bounded inside the remaining budget")
    if event["session"] in summary["sessions"] or event["assignment"] in (
            row["assignment"] for row in summary["sessions"].values()):
        raise ValueError("session or assignment already observed")
    append(db, [event])
    return True


def reserve(db, event, limit):
    created = transaction(db, lambda: reserve_locked(db, event, limit))
    return ("reserved; recheck inventory after dispatch" if created else
            "already reserved; reconcile before any retry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--limit", required=True, type=usd)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("report")
    for command in ("ingest", "reserve"):
        sub.add_parser(command).add_argument("file", type=Path)
    args = parser.parse_args()
    with closing(connect(args.database)) as db:
        if args.command == "ingest":
            if args.file.resolve() == args.database.resolve():
                raise ValueError("input must differ from database")
            with args.file.open(encoding="utf-8") as stream:
                report = ingest(db, (json.loads(line) for line in stream if line.strip()), args.limit)
        elif args.command == "reserve":
            print(reserve(db, json.loads(args.file.read_bytes()), args.limit))
            return
        else:
            report = reports(db, args.limit)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
