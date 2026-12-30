"""Read-only inventory and cumulative usage from a campaign-dedicated native service."""
import argparse
from decimal import Decimal
import json
import subprocess
from urllib.parse import quote, urlparse

from history import model, usage


def observe(native, server, revision, inventory_attestation=None, env=None):
    if urlparse(server).hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("use the dedicated loopback campaign service")
    command = [native, "--server", server, "api", "get"]

    def get(path):
        response = subprocess.check_output(command + [path], encoding="utf-8", timeout=45, env=env)
        return json.loads(response, parse_float=Decimal)

    def inventory():
        cursor = None
        ids = []
        seen_cursors = set()
        while True:
            query = "?limit=100" if cursor is None else f"?limit=100&cursor={quote(cursor, safe='')}"
            batch = get("/api/session" + query)
            ids.extend(row["id"] for row in batch["data"])
            cursor = (batch.get("cursor") or {}).get("next")
            if not cursor:
                break
            if cursor in seen_cursors:
                raise ValueError("native pagination cursor repeated")
            seen_cursors.add(cursor)
        if len(ids) != len(set(ids)):
            raise ValueError("inventory paginated across a changing session list")
        return set(ids)

    before = inventory()
    events = []
    for sid in sorted(before):
        item = get("/api/session/" + quote(sid, safe=""))["data"]
        if sid != item["id"]:
            raise ValueError("mismatched session identity")
        selected = item.get("model")
        events.append({"kind": "state", "id": f"{sid}/native-state/{revision}",
                       "session": sid, "revision": revision, "parent": item.get("parentID"),
                       "state": item.get("outcome") or ("running" if item["time"].get("busy") else "created"),
                       "model": model(selected) if selected else None})
        if item.get("tokens") is not None and item.get("cost") is not None:
            events.append(usage(sid, revision, item["cost"], item["tokens"]))
    after = inventory()
    events.append({"kind": "inventory", "id": f"native/inventory/{revision}", "revision": revision,
                   "sessions": sorted(before | after),
                   "complete": before == after and bool(inventory_attestation),
                   "completeness_reference": inventory_attestation})
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencode", default="opencode")
    parser.add_argument("--server", required=True)
    parser.add_argument("--revision", required=True, type=int,
                        help="monotonically increasing collection revision; retry at a new revision")
    parser.add_argument("--inventory-attestation",
                        help="reference to independent evidence that enumeration includes empty/auxiliary sessions")
    args = parser.parse_args()
    for event in observe(args.opencode, args.server, args.revision, args.inventory_attestation):
        print(json.dumps(event))


if __name__ == "__main__":
    main()
