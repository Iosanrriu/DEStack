"""Check the unchanged snapshot slice against independently generated balances."""

from contextlib import closing
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import platform
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter

from run_loyalty import reconcile
from workload_evaluation.generate import SIZES, generate, write_csv


RAW_QUERIES = {
    "accounts": "SELECT account_id FROM raw_accounts ORDER BY rowid",
    "purchases": "SELECT purchase_id, account_id FROM raw_purchases ORDER BY rowid",
    "accruals": """
        SELECT purchase_id, event_id, revision, points
        FROM raw_accruals ORDER BY delivery_number
    """,
}


def read_csv(snapshot):
    with StringIO(snapshot.decode("utf-8"), newline="") as handle:
        header, *rows = csv.reader(handle, strict=True)
    return header, rows


def capture(directory):
    return {name: (directory / f"{name}.csv").read_bytes() for name in RAW_QUERIES}


def verify_raw_rows(database, source, phase):
    for name, query in RAW_QUERIES.items():
        _, rows = read_csv(source[name])
        stored = [list(map(str, row)) for row in database.execute(query)]
        if stored != rows:
            raise AssertionError(f"{phase}: raw {name} differ from source deliveries")


def evaluate(size, candidate=reconcile):
    """Reconcile fresh, replay identically, then replay with accrual rows reversed."""
    started = perf_counter()
    with TemporaryDirectory(prefix="loyalty-s20a3-") as working:
        initial = Path(working) / "initial"
        reordered = Path(working) / "reordered"
        generated_at = perf_counter()
        expected = generate(initial, size)
        generation_ms = (perf_counter() - generated_at) * 1_000
        originals = capture(initial)
        header, rows = read_csv(originals["accruals"])
        if len(rows) != size:
            raise AssertionError(f"Expected {size} deliveries, found {len(rows)}")
        reordered.mkdir()
        for name in ("accounts", "purchases"):
            (reordered / f"{name}.csv").write_bytes(originals[name])
        write_csv(reordered / "accruals.csv", header, reversed(rows))
        reversed_sources = capture(reordered)
        if reversed_sources["accruals"] == originals["accruals"]:
            raise AssertionError("Reordered replay did not change delivery order")

        timings = {}
        with closing(sqlite3.connect(":memory:")) as database:
            for phase, directory, source in (
                ("initial", initial, originals),
                ("same_order_replay", initial, originals),
                ("reverse_order_replay", reordered, reversed_sources),
            ):
                before = perf_counter()
                actual = candidate(database, directory)
                timings[phase] = (perf_counter() - before) * 1_000
                if actual != expected:
                    first_difference = next(
                        ((wanted, got) for wanted, got in zip(expected, actual) if wanted != got),
                        None,
                    )
                    raise AssertionError(
                        f"{phase}: account totals differ: expected {len(expected)} rows, "
                        f"got {len(actual)}; first mismatch (expected, actual): {first_difference}"
                    )
                if capture(initial) != originals or capture(reordered) != reversed_sources:
                    raise AssertionError(f"{phase}: source bytes changed")
                verify_raw_rows(database, source, phase)

    return {
        "deliveries": len(rows),
        "logical_events": len({(purchase, event) for purchase, event, _, _ in rows}),
        "duplicate_deliveries": len(rows) - len(set(map(tuple, rows))),
        "revised_events": len({(purchase, event) for purchase, event, rev, _ in rows if rev == "2"}),
        "revision_2_deliveries": sum(revision == "2" for _, _, revision, _ in rows),
        "accounts": len(expected),
        "total_points": sum(points for _, points in expected),
        "source_sha256": {name: sha256(value).hexdigest() for name, value in originals.items()},
        "generation_ms": generation_ms,
        "reconcile_ms": timings,
        "evaluation_ms": (perf_counter() - started) * 1_000,
        "verified": ["exact_totals", "replay", "source_bytes", "raw_rows"],
    }


def main():
    print(json.dumps({
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "workloads": [evaluate(size) for size in SIZES],
    }, indent=2))


if __name__ == "__main__":
    main()
