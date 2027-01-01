"""Write a deterministic synthetic loyalty snapshot and its expected balances."""

import argparse
import csv
import json
from pathlib import Path
import random


SIZES = (1_000, 10_000)
ACTIVE_ACCOUNTS = 17
ACCOUNTS = tuple(f"A-{index:02d}" for index in range(ACTIVE_ACCOUNTS + 1))
DELIVERIES_PER_PURCHASE = 5
SHUFFLE_SEED = 203


def expected_totals(purchase_count):
    """Sum the final awards by construction, without reading any delivery rows."""
    return [
        [
            account,
            sum(index % 79 + index % 47 + 2
                for index in range(account_index, purchase_count, ACTIVE_ACCOUNTS)),
        ]
        for account_index, account in enumerate(ACCOUNTS[:-1])
    ] + [[ACCOUNTS[-1], 0]]


def write_csv(path, header, rows):
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def generate(destination, size):
    """Create a new fixture directory; size counts delivered accrual rows."""
    if size not in SIZES:
        raise ValueError(f"Supported delivery counts: {SIZES}")
    purchase_count = size // DELIVERIES_PER_PURCHASE
    expected = expected_totals(purchase_count)
    purchases = []
    initial = []
    corrections = []
    for index in range(purchase_count):
        purchase = f"P-{index:05d}"
        purchases.append((purchase, ACCOUNTS[index % ACTIVE_ACCOUNTS]))
        final_points = index % 79 + 1
        original_points = final_points + (-1 if index % 2 else 1)
        other_award = (purchase, "E-2", 1, index % 47 + 1)
        correction = (purchase, "E-1", 2, final_points)
        initial.extend([(purchase, "E-1", 1, original_points), other_award, other_award])
        corrections.extend([correction, correction])

    rng = random.Random(SHUFFLE_SEED)
    rng.shuffle(initial)
    rng.shuffle(corrections)
    destination.mkdir()
    write_csv(destination / "accounts.csv", ("account_id",), [(account,) for account in ACCOUNTS])
    write_csv(destination / "purchases.csv", ("purchase_id", "account_id"), purchases)
    write_csv(
        destination / "accruals.csv",
        ("purchase_id", "event_id", "revision", "points"),
        initial + corrections,
    )
    with (destination / "expected.json").open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(expected, handle)
        handle.write("\n")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", type=int, choices=SIZES)
    parser.add_argument("destination", type=Path, help="new directory with an existing parent")
    args = parser.parse_args()
    generate(args.destination, args.size)


if __name__ == "__main__":
    main()
