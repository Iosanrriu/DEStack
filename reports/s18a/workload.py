"""Generate deterministic load inputs; never run a solution."""
import argparse
from hashlib import sha256
import json
import sys


def inputs(case, size):
    if case == "accrual":
        yield from (["event", f"P{i % 4}", f"e{i}", f"A{i % 128}", 2, 8] for i in range(size))
        yield from (["event", f"P{i % 4}", f"e{i}", f"A{i % 128}", 2, 8] for i in range(0, size, 5))
        yield from (["event", f"P{i % 4}", f"e{i}", f"A{i % 128}", 1, 3]
                    for i in reversed(range(0, size, 4)))
        yield from (["event", f"P{i % 4}", f"e{i}", f"A{i % 128}", 1, 4] for i in range(0, size, 20))
    elif case == "redemption":
        yield ["seed", "hot", size // 4]
        for i in range(128):
            yield ["seed", f"A{i}", size]
        for i in range(size):
            yield ["redeem", f"r{i}", "hot" if i % 2 == 0 else f"A{i // 2 % 128}", 1]
        for i in range(0, size, 5):
            yield ["redeem", f"r{i}", "hot" if i % 2 == 0 else f"A{i // 2 % 128}", 1]
    elif case == "publication":
        for epoch in range(1, 5):
            yield ["stage", epoch, epoch - 1, {f"A{i}": (i + epoch) % 17 for i in range(size)}]
            yield ["resume", epoch]
    else:
        labels = ("base", "plus", "gold", "", "Plus", " plus ")
        for i in range(size):
            yield labels[i % len(labels)]


def canonical(value):
    return (json.dumps(value, separators=(",", ":"), sort_keys=True) + "\n").encode("ascii")


def inventory():
    evidence = {}
    for size in (1_000, 10_000):
        expected_counts = {"accrual": size * 3 // 2, "redemption": 129 + size * 6 // 5,
                           "publication": 8, "label": size}
        for case, expected in expected_counts.items():
            digest = sha256()
            count = 0
            for command in inputs(case, size):
                count += 1
                digest.update(canonical(command))
            if count != expected:
                raise ValueError(f"{case}/{size}: expected {expected} commands, got {count}")
            evidence[f"{case}/{size}"] = {"commands": count, "sha256": digest.hexdigest()}
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("accrual", "redemption", "publication", "label"))
    parser.add_argument("size", type=int, choices=(1_000, 10_000))
    args = parser.parse_args()
    for command in inputs(args.case, args.size):
        sys.stdout.buffer.write(canonical(command))
