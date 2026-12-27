"""Retry only provider-blocked assignments in fresh, byte-identical workspaces."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

from freeze import AUDITED
from preflight import put
from run_trials import FORCE, run_one


PROVIDER_LIMIT = "provider.chatgpt-limit"


def provider_limits(run):
    errors = []
    for line in run.read_bytes().splitlines():
        if line.startswith(b"{"):
            event = json.loads(line)
            if event.get("type") == "error":
                error = event.get("error") or {}
                errors.append(error.get("type"))
    return errors == [PROVIDER_LIMIT]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True)
    for name in ("package", "freeze", "enabled", "core", "force", "output", "private", "first", "first-raw"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--part", choices=("blind", "force"), required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    sys.path.insert(0, str(args.package.resolve()))
    import bench

    lock = json.loads(args.freeze.read_bytes())
    states = [json.loads(path.read_bytes()) for path in (args.enabled, args.core, args.force)]
    if lock["auditedCommit"] != AUDITED or lock["controllerFiles"] != bench.path_hashes() or any(
        state["commit"] != AUDITED or state["controller"] != lock["controllerFiles"] for state in states
    ):
        parser.error("controller or source differs from the frozen experiment")

    if args.part == "force":
        rows = {f"force/{variant}/R01": dict(row, arm="force", force=variant)
                for variant, rep in zip(FORCE, (1, 2))
                for row in states[2]["runs"] if row["case"] == "R01" and row["rep"] == rep}
        order = list(rows)
    else:
        rows = {f"{row['arm']}/{row['rep']}/{row['case']}": row for state in states[:2] for row in state["runs"]}
        order = lock["blindOrder"]

    queue = []
    args.output.mkdir(exist_ok=True)
    args.private.mkdir(exist_ok=True)
    for label in order:
        stem = label.replace("/", "-")
        prior = json.loads((args.first / (stem + ".json")).read_bytes())
        if prior["status"] != "BLOCKED" or not provider_limits(args.first_raw / stem / "cli.jsonl"):
            continue
        if rows[label]["initial"] != prior["initial"]:
            raise ValueError("resumption workspace differs from the first attempt: " + label)
        if (args.output / (stem + ".json")).exists() or (args.private / stem).exists():
            parser.error("resumption attempt already exists: " + label)
        queue.append(label)

    prompt = (args.package / "PROMPT.md").read_bytes().decode("utf-8")
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        for offset in range(0, len(queue), args.workers):
            batch = queue[offset:offset + args.workers]
            futures = [executor.submit(run_one, args, label, rows[label], bench, prompt) for label in batch]
            results = [future.result() for future in futures]
            interrupted = [record["id"] for record in results if provider_limits(
                args.private / record["id"].replace("/", "-") / "cli.jsonl"
            )]
            if interrupted or any(not record.get("traceCriteria", {}).get("traceIdentity")
                                  or not record.get("traceCriteria", {}).get("access") for record in results):
                put(args.output / f"{args.part}-interrupted.json", {
                    "providerBlocked": interrupted, "notRelaunched": queue[offset + len(batch):]
                })
                return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
