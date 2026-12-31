"""Generate the compact machine-readable summary from the S17A NDJSON ledger."""

import json
from math import ceil
from pathlib import Path
import statistics
import sys


def spread(values):
    return {"n": len(values), "min": min(values), "median": statistics.median(values), "max": max(values)}


def percentile(values, p):
    return sorted(values)[ceil(p * len(values)) - 1] if len(values) >= ceil(1 / (1 - p) - 1e-8) else None


def peak(intervals):
    current = maximum = 0
    for _, change in sorted(edge for start, end in intervals for edge in ((start, 1), (end, -1))):
        current += change
        maximum = max(current, maximum)
    return maximum


def milliseconds(interval):
    start, end = interval
    return (end - start) / 1e6


def summarize_replicate(row):
    ledger, batch = row["ledger"], row["batch"]
    workers, attempts = row["workers"], ledger["attempts"]
    transport = [t for traces in row["transport"].values() for t in traces]
    active = [(w["active_start_ns"], w["active_end_ns"]) for w in workers]
    sends = [(t["send_start_ns"], t["send_end_ns"]) for t in transport]
    creation = [w["creation"] for w in workers]
    admission = [(t["boundary_start_ns"], t["send_start_ns"]) for t in transport]
    verification = [w["verified"] for w in workers]
    terminal = [w["terminal"] for w in workers]
    checkpoints = [(t["start_ns"], t["end_ns"]) for t in row["methods"] if t["method"] == "_checkpoint"]
    samples = row["resources"]
    batch_ms = milliseconds((batch["launch_ns"], batch["terminal_ns"]))
    return {
        "registered": len(workers), "ever_active": len(active),
        "completed": sum(w["outcome"] == "succeeded" for w in workers),
        "failed": sum(w["outcome"] == "failed" for w in workers),
        "interrupted": sum(w["outcome"] == "interrupted" for w in workers),
        "peak_active": peak(active), "peak_physical_sends": peak(sends),
        "arrivals": len(ledger["arrivals"]), "physical_attempts": len(sends),
        "blocked_admissions": sum(a["status"] == "blocked" for a in attempts),
        "completed_receipts": sum(a["status"] == "completed" for a in attempts),
        "receipts_without_usage": sum(a["status"] == "completed" and a["usage"] is None for a in attempts),
        "synthetic_prompt_committed": sum(a["occupancy"]["measurement"]["prompt"] for a in attempts),
        "synthetic_generation_reserve": sum(a["occupancy"]["measurement"]["reserve"] for a in attempts),
        "batch_ms": batch_ms, "completed_per_second": 1000 * len(workers) / batch_ms,
        "peak_sampled_cgroup_memory_bytes": max(s["memory_bytes"] for s in samples),
        "peak_sampled_tmpfs_bytes": max(s["scratch_bytes"] for s in samples),
        "sampled_cgroup_cpu_ms": milliseconds((samples[0]["cpu_ns"], samples[-1]["cpu_ns"])),
        "checkpoint_count": len(checkpoints),
        "duration_ms": {
            name: [milliseconds(interval) for interval in intervals]
            for name, intervals in (("active", active), ("creation", creation), ("admission", admission),
                                    ("transport", sends), ("verify", verification), ("terminal", terminal),
                                    ("checkpoint", checkpoints))
        },
    }


def summarize(rows):
    stages = {}
    for n in (1, 2, 5, 10):
        replicas = [row for row in rows if row["kind"] == "replicate" and row["n"] == n]
        passed = [summarize_replicate(row) for row in replicas if row["verdict"] == "PASS"]
        verdict = next((row["verdict"] for row in rows if row["kind"] == "stage" and row["n"] == n), None)
        failed = any(row["verdict"] == "FAIL" for row in replicas)
        stage = {"verdict": verdict or ("FAIL" if failed else "BLOCKED"),
                 "replicates_observed": len(replicas), "replicates_passed": len(passed)}
        stages[n] = stage
        if not passed:
            continue
        occupants = [a["occupancy"] for row in replicas if row["verdict"] == "PASS"
                     for a in row["ledger"]["attempts"]]
        prompt = [o["measurement"]["prompt"] for o in occupants]
        utilization = [100 * o["occupied"] / o["hard"] for o in occupants]
        stage["synthetic_prompt_units"] = {"mean": statistics.mean(prompt), "max": max(prompt)}
        stage["synthetic_allocation_utilization_percent"] = {
            "n": len(utilization), **{f"p{int(100 * p)}": percentile(utilization, p) for p in (.5, .95, .99)},
        }
        stage["per_replicate"] = {
            key: spread([r[key] for r in passed]) for key in passed[0] if key != "duration_ms"
        }
        stage["duration_ms"] = {
            key: spread([number for r in passed for number in r["duration_ms"][key]])
            for key in passed[0]["duration_ms"]
        }
    return {"stages": stages, "controls": {row["name"]: row["verdict"] for row in rows if row["kind"] == "control"}}


if __name__ == "__main__":
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()]
    print(json.dumps(summarize(rows), indent=2))
