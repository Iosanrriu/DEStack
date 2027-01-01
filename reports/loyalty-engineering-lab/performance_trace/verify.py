"""Reproduce the S21C trace from the retained S20B.5 evidence, offline."""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re

from loyalty_equivalence import postgres_snapshot as snapshot


EVENT = ("P-501", "E-1")
LABEL = "late_older"
LOG_ZONE = timezone(timedelta(hours=-3))
STAGES = {
    "seed": ("fixture_accounts", "fixture_accruals", "fixture_purchases"),
    "bronze": ("bronze_accounts", "bronze_accruals", "bronze_purchases"),
    "silver": ("silver_accruals", "silver_purchases"),
    "gold": ("gold_account_accrual",),
    "test": (
        "bronze_accounts_preserve_deliveries", "bronze_accruals_preserve_deliveries",
        "bronze_purchases_preserve_deliveries", "bronze_source_contract",
        "not_null_gold_account_accrual_account_id.0fb4d9cc08",
        "not_null_silver_purchases_purchase_id.7058566297", "silver_accrual_key",
        "unique_gold_account_accrual_account_id.5810b10529",
        "unique_silver_purchases_purchase_id.d1182b23ef",
    ),
}
COMMANDS = {"seed": ("seed",), "run": ("bronze", "silver", "gold"), "test": ("test",)}
MARKERS = {
    "dbt_version": r"Running with dbt=1\.9\.5",
    "adapter_registered": r"Registered adapter: postgres=1\.9\.1",
    "task_start_proxy": r"Acquiring new postgres connection 'master'",
    "connection_open_requested": r"Opening a new connection",
    "parse_decision": r"Starting full parse\.|skipping parsing",
    "results_line": r"Finished running .* in \d+ hours",
    "results_written": r"Wrote artifact RunExecutionResult",
    "command_succeeded": r"Command `dbt (?:seed|run|test)` succeeded at ",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def seconds(value):
    return round(value, 6)


def verify_command(action, saved, artifact, log):
    invocation = artifact["metadata"]["invocation_id"]
    require(invocation == saved["invocation_id"], f"{action}: invocation mismatch")
    elapsed = artifact["elapsed_time"]
    wall = saved["wall_seconds"]
    require(0 < elapsed < wall and seconds(elapsed) == saved["dbt_seconds"],
            f"{invocation}: launcher/task timing mismatch")
    args = artifact["args"]
    exclusions = list(snapshot.FIXTURE_SPECIFIC_TESTS) if action == "test" else []
    require(args["which"] == action and args.get("exclude", []) == exclusions
            and bool(args.get("full_refresh")) == (action == "seed"),
            f"{invocation}: command flags mismatch")

    # Anchor the saved parent-relative offsets to the actual version marker,
    # then cross-check the other markers and artifact timestamp in that frame.
    sections = re.split(r"^=+ \S+ \| ([0-9a-f-]{36}) =+$", log, flags=re.M)
    require(sections[1::2].count(invocation) == 1, f"{invocation}: missing or repeated log section")
    section = sections[sections.index(invocation) + 1]
    events = re.findall(r"^(\d\d:\d\d:\d\d\.\d+) \[\w+\s*\] \[[^]]+\]: (.*)$", section, re.M)
    generated = datetime.fromisoformat(artifact["metadata"]["generated_at"])
    local_date = generated.astimezone(LOG_ZONE).date()

    def marker(pattern):
        for clock, message in events:
            if re.search(pattern, message):
                stamp = datetime.fromisoformat(f"{local_date}T{clock}").replace(tzinfo=LOG_ZONE)
                return stamp, message
        raise ValueError(f"{invocation}: missing {pattern}")

    offsets = saved["debug_offsets_seconds"]
    version_at, _ = marker(MARKERS["dbt_version"])
    parent_start = version_at - timedelta(seconds=offsets["dbt_version"])
    patterns = MARKERS.copy()
    if action == "seed":
        patterns["schema_created_status"] = r"SQL status: CREATE SCHEMA"
    observed = {}
    for name, pattern in patterns.items():
        stamp, message = marker(pattern)
        measured = (stamp - parent_start).total_seconds()
        require(abs(measured - offsets[name]) <= 0.000001, f"{invocation}: {name} offset mismatch")
        observed[name] = {"offset_seconds": seconds(measured), "message": message}
    require(("Starting full parse." in observed["parse_decision"]["message"]) == (action == "seed"),
            f"{invocation}: parse mode mismatch")
    require(f"`dbt {action}`" in observed["command_succeeded"]["message"],
            f"{invocation}: command completion mismatch")

    end = seconds((generated - parent_start).total_seconds())
    start = seconds(end - elapsed)
    civil_return = offsets["process_return_parent_clock"]
    require(end == offsets["task_end_approx"] and abs(start - offsets["task_start_approx"]) <= 0.000001,
            f"{invocation}: artifact task offsets mismatch")
    require(0 < offsets["dbt_version"] < start < end <= offsets["results_written"]
            <= offsets["command_succeeded"] <= civil_return, f"{invocation}: invalid boundary order")
    # In this capture the first connection-open request is inside the estimated task.
    require(start <= offsets["connection_open_requested"] <= end,
            f"{invocation}: connection-open marker outside task")
    clock_delta = seconds(wall - civil_return)
    require(abs(clock_delta) < 0.001, f"{invocation}: launcher clocks disagree by at least 1 ms")

    nodes = {}
    node_kind = "model" if action == "run" else action
    expected_status = "pass" if action == "test" else "success"
    execute_spans = []
    groups = {stage: [f"{node_kind}.loyalty_vertical_slice.{name}" for name in STAGES[stage]]
              for stage in COMMANDS[action]}
    for result in artifact["results"]:
        uid = result["unique_id"]
        require(uid not in nodes and result["status"] == expected_status,
                f"{invocation}: repeated or unsuccessful node {uid}")
        timings = {"node_seconds": seconds(result["execution_time"]), "status": result["status"]}
        for phase in result["timing"]:
            lo = datetime.fromisoformat(phase["started_at"])
            hi = datetime.fromisoformat(phase["completed_at"])
            name = phase["name"]
            require(name not in timings and parent_start + timedelta(seconds=start) <= lo <= hi <= generated,
                    f"{invocation}: invalid {name} span for {uid}")
            timings[name] = seconds((hi - lo).total_seconds())
            if name == "execute":
                execute_spans.append((lo, hi))
        require(timings["compile"] + timings["execute"] <= timings["node_seconds"] + 0.000001,
                f"{invocation}: compile and execute exceed node duration")
        nodes[uid] = timings
    require(nodes == saved["nodes"], f"{invocation}: node timing mismatch")
    expected_ids = {uid for stage_nodes in groups.values() for uid in stage_nodes}
    require(nodes.keys() == expected_ids, f"{invocation}: unexpected node set")
    ordered = sorted(execute_spans)
    require(all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:])),
            f"{invocation}: serial execution spans overlap")
    stage_times = {}
    for stage, stage_nodes in groups.items():
        stage_times[stage] = {
            "node_count": len(stage_nodes),
            **{f"{name}_sum_seconds": seconds(sum(nodes[uid][name] for uid in stage_nodes))
               for name in ("node_seconds", "compile", "execute")},
        }
    task_other = seconds(elapsed - sum(v["node_seconds_sum_seconds"] for v in stage_times.values()))
    require(task_other >= 0, f"{invocation}: node durations exceed task")
    return {
        "invocation_id": invocation,
        "status": expected_status,
        "launcher_wall_seconds": wall,
        "parent_start_civil_from_log_anchor": parent_start.isoformat(),
        "parent_return_civil_offset_seconds": civil_return,
        "estimated_task_start_offset_seconds": start,
        "estimated_task_end_offset_seconds": end,
        "launcher_to_first_dbt_log_unattributed_seconds": offsets["dbt_version"],
        "first_log_to_estimated_task_start_initialization_seconds": seconds(start - offsets["dbt_version"]),
        "dbt_task_seconds": seconds(elapsed),
        "estimated_task_end_to_parent_return_unattributed_seconds": seconds(civil_return - end),
        "monotonic_minus_civil_clock_seconds": clock_delta,
        "wall_minus_task_seconds": seconds(wall - elapsed),
        "dbt_task_outside_node_sums_seconds": task_other,
        "stage_durations": stage_times,
        "nodes": nodes,
        "log_markers": observed,
        "artifact_verify_seconds": saved["artifact_verify_seconds"],
        "trace_extraction_seconds": saved["trace_extraction_seconds"],
    }


def recover(source):
    raw_hashes = {}

    def read(path):
        data = (source / path).read_bytes()
        raw_hashes[path] = sha256(data).hexdigest()
        return data

    trace = json.loads(read("trace.json"))
    require(len(trace["observations"]) == 2 and trace["container_removed"], "Wrong replay set")
    expected = {LABEL: snapshot.frozen_results()[LABEL]}
    replicas = []
    for index, observation in enumerate(trace["observations"], 1):
        replica = f"rep{index}"
        require(observation["schema"] == f"s20b5_{replica}", "Wrong replay schema")
        for filename, digest in observation["input_sha256"].items():
            read(f"{replica}/input/{filename}")
            require(raw_hashes[f"{replica}/input/{filename}"] == digest, f"{replica}: input drift")
        require(observation["input_sha256"].keys() == {f"{name}.csv" for name in snapshot.SOURCES},
                f"{replica}: wrong source files")
        readbacks = json.loads(read(f"{replica}/readbacks.json"))
        postgres, saved_sqlite = readbacks["postgres"], readbacks["sqlite"]
        sqlite = snapshot.read_sqlite_snapshot(source / replica / "input")
        snapshot.check({LABEL: postgres}, expected, snapshot.STAGES | snapshot.BRONZE)
        snapshot.check({LABEL: saved_sqlite}, expected, snapshot.STAGES)
        snapshot.check({LABEL: sqlite}, expected, snapshot.STAGES)
        shared = {stage: postgres[stage] for stage in snapshot.STAGES}
        snapshot.check({LABEL: shared}, {LABEL: sqlite}, snapshot.STAGES)

        bronze = sorted(row for row in postgres["parsed_accruals"] if tuple(row[:2]) == EVENT)
        silver = [row for row in postgres["current"] if tuple(row[:2]) == EVENT]
        owner, = [row[1] for row in postgres["purchases"] if row[0] == EVENT[0]]
        gold = sorted(postgres["account_accrual_totals"])
        require(observation["event"] == {"bronze": bronze, "silver": silver,
                                         "purchase_owner": owner, "gold": gold},
                f"{replica}: event trace and database readback differ")
        purchases = {row[0]: row[1] for row in postgres["purchases"]}
        contributions = sorted(row for row in postgres["current"] if purchases[row[0]] == owner)
        log = read(f"{replica}/logs/dbt.log").decode("utf-8").replace("\r\n", "\n")
        actions = {action: verify_command(action, observation["actions"][action],
                                          json.loads(read(f"{replica}/{action}.json")), log)
                   for action in COMMANDS}
        verification = {key: observation["phase_seconds"][key] for key in (
            "sqlite_reference_build_and_read", "readback_connection_and_cursor",
            "direct_queries_and_fetch", "readback_connection_close", "typed_reconciliation",
        )}
        verification["artifact_verify"] = seconds(sum(a["artifact_verify_seconds"] for a in actions.values()))
        require(all(isfinite(value) and value >= 0 for value in verification.values()),
                f"{replica}: invalid verification duration")
        replicas.append({
            "schema": observation["schema"],
            "actions": actions,
            "input_sha256": observation["input_sha256"],
            "verification_outside_launcher_seconds": verification,
            "verification_sum_seconds": seconds(sum(verification.values())),
            "other_phases_seconds": {key: observation["phase_seconds"][key] for key in (
                "project_and_input_preparation", "readback_evidence_write",
            )},
            "lineage": {
                "event_key": EVENT,
                "bronze_revision_points_count": [(*row, count) for row, count in sorted(
                    Counter(tuple(row[2:]) for row in bronze).items())],
                "bronze_relation_counts": {key: len(postgres[key]) for key in (
                    "parsed_accounts", "parsed_purchases", "parsed_accruals",
                )},
                "silver_current": silver,
                "silver_purchase_owner": owner,
                "gold_account_contributing_events": contributions,
                "gold_accounts": gold,
            },
        })
    require(replicas[0]["input_sha256"] == replicas[1]["input_sha256"], "Replica input mismatch")
    invocations = {a["invocation_id"] for r in replicas for a in r["actions"].values()}
    require(len(invocations) == 6, "Expected six distinct invocations")
    return {
        "snapshot": LABEL,
        "raw_sha256": raw_hashes,
        "replicas": replicas,
        "standalone_controls_seconds": trace["standalone_controls_seconds"],
        "historical_runner_phases_seconds": trace["phase_seconds"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--emit", action="store_true", help="print the verified public projection as JSON")
    args = parser.parse_args()
    try:
        trace = recover(args.evidence)
        for replica in trace["replicas"]:
            for command in replica["actions"].values():
                del command["invocation_id"]
                del command["parent_start_civil_from_log_anchor"]
                for marker in command["log_markers"].values():
                    del marker["message"]
        rendered = json.dumps(trace, indent=2, sort_keys=True) + "\n"
        expected = Path(__file__).with_name("trace.json").read_text(encoding="utf-8")
        require(rendered == expected, "Retained evidence or reproduced trace differs from the delivery")
        if args.emit:
            print(rendered, end="")
        else:
            print("Verified six retained invocations and two typed Loyalty reconciliations.")
    except (AssertionError, KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Trace verification failed: {error}\n")


if __name__ == "__main__":
    main()
