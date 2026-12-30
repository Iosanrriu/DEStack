"""Normalize the two sealed Arena-18 snapshots; emit corrections as new events."""
import argparse
from decimal import Decimal
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes(), parse_float=Decimal)


def model(item):
    return f"{item['providerID']}/{item['id']}#{item['variant']}"


def usage(sid, revision, cost, tokens):
    return {"kind": "usage", "id": f"{sid}/usage/{revision}", "session": sid,
            "revision": revision, "native_usd": str(cost),
            "tokens": {key: tokens[key] for key in ("input", "output", "reasoning")} |
                      {f"cache_{key}": tokens["cache"][key] for key in ("read", "write")}}


def events(original, audit, corrections):
    rows = original["records"]
    native = audit["native"]
    assert len(rows) == len(native) == len({row["session"] for row in rows}) == 72
    for row in rows:
        sid = row["session"]
        later = native[row["key"]]
        if sid != later["session"]:
            raise ValueError("historical record and audit do not refer to the same session")
        if corrections:
            yield usage(sid, 2, later["nativeCostUSD"], later["nativeTokens"])
        else:
            yield {"kind": "authorization", "id": f"{sid}/authorization", "session": sid,
                   "assignment": row["key"], "revision": 1, "model": model(row["requested"]),
                   "max_usd": None}
            yield {"kind": "state", "id": f"{sid}/state", "session": sid, "revision": 1,
                   "state": row["outcome"], "model": model(row["effective"])}
            yield usage(sid, 1, row["costUSD"], row["tokens"])
    helpers = audit["auxiliarySessions"] if corrections else {}
    initiators = {}
    for caller in native.values():
        for finding in caller["containmentFindings"]:
            if "session" in finding:
                initiators[finding["session"]] = caller["session"]
    for sid, helper in helpers.items():
        yield {"kind": "state", "id": f"{sid}/state/2", "session": sid, "revision": 2,
               "state": helper["outcome"] or "created", "model": model(helper["model"]),
               "initiated_by": initiators[sid]}
        yield usage(sid, 2, helper["cost"], helper["tokens"])
    revision = 2 if corrections else 1
    yield {"kind": "inventory", "id": f"arena-18/inventory/{revision}", "revision": revision,
           "sessions": sorted({row["session"] for row in rows} | helpers.keys()),
           "complete": False}  # Retrospective records are not an exhaustive account billing export.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("--corrections", action="store_true")
    args = parser.parse_args()
    for event in events(read(args.original), read(args.audit), args.corrections):
        print(json.dumps(event))


if __name__ == "__main__":
    main()
