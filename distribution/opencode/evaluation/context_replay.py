"""Replay retained measurements; never contact a harness or provider."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from controls.context_governance import COUNTERS, Policy, digest


def timestamp(value):
    return datetime.fromisoformat(value) if value else None


def classify(event, session):
    """Separate event kind, outcome, task lifecycle and usage evidence."""
    kind = event["type"]
    if kind in ("inference", "retry"):
        error = (event.get("error") or {}).get("type")
        if error == "aborted":
            outcome = "aborted"
        elif error == "provider.chatgpt-limit":
            outcome = "rejected"
        elif error:
            outcome = "error"
        else:
            outcome = "recorded" if kind == "retry" else "completed"
        return kind, outcome, "not_evaluated"
    lifecycle = "not_confirmed_terminal"
    idle = timestamp(session["time"].get("idle"))
    last = timestamp(session.get("last_inference"))
    at = timestamp(event.get("started"))
    if idle and last and at and at > max(idle, last) and session["outcome"] == "succeeded":
        lifecycle = "after_completed_and_idle"
    elif event.get("after_last_retained_inference"):
        lifecycle = "after_last_retained_only"
    statuses = {"cache_warming_scheduled": "scheduled", "cache_warming_started": "started",
                "cache_warming_failed": "rejected"
                if event.get("provider_code") == "subscription_sharing_usage_limit_exceeded" else "failed"}
    return "cache_maintenance", statuses[kind], lifecycle


def crossings(events, policy, role, reserve=0):
    first = {}
    for row in events:
        ctx = row["context"]
        prompt, capacity = ctx["prompt_tokens"], ctx["prompt_capacity_tokens"]
        if prompt is None or capacity is None:
            continue
        proactive, hard = policy.limits(role, capacity)
        for name, limit in (("checkpoint", proactive), ("hard_limit", hard)):
            if prompt + reserve >= limit and name not in first:
                first[name] = {"step": row["session_step"], "phase": row["phase"],
                               "prompt_tokens": prompt, "assumed_reserve": reserve,
                               "occupied": prompt + reserve, "threshold": limit}
    return first


def replay(root):
    inputs = {name: (root / name).read_bytes() for name in ("inference_events.jsonl", "sessions.json")}
    events = [json.loads(line) for line in inputs["inference_events.jsonl"].splitlines()]
    metadata = json.loads(inputs["sessions.json"])
    sessions = {s["id"]: s for s in metadata["sessions"]}
    coordinator = metadata["target_session_id"]
    by_session = defaultdict(list)
    classifications = Counter()
    errors = Counter()
    warm_lifecycle = Counter()
    warming_by_session = Counter()
    usage = dict.fromkeys(COUNTERS, 0)
    missing = 0
    warm_codes = Counter()
    for event in events:
        session_id = event["session_id"]
        session = sessions[session_id]
        kind, outcome, lifecycle = classify(event, session)
        classifications[f"{kind}.{outcome}"] += 1
        if kind == "inference":
            by_session[session_id].append(event)
            if session_id == coordinator:
                counters = event["tokens"]
                missing += counters is None
                if counters is not None:
                    for key in COUNTERS:
                        usage[key] += counters[key]
            if event.get("error"):
                errors[event["error"]["type"]] += 1
        elif kind == "cache_maintenance":
            warm_lifecycle[f"{outcome}.{lifecycle}"] += 1
            if outcome == "rejected":
                warm_codes[event["provider_code"]] += 1
                if (event.get("provider_at_read") == "openai" and lifecycle == "after_completed_and_idle"
                        and session["arena18_assignment_key"]):
                    warming_by_session[session_id] += 1

    policy = Policy()
    worker_cohorts = defaultdict(Counter)
    for session_id, rows in by_session.items():
        rows.sort(key=lambda row: row["session_step"])
        if session_id == coordinator:
            continue
        capacity_source = rows[0]["context"]["capacity_source"]
        capacities = {(row["context"]["capacity_source"], row["context"]["prompt_capacity_tokens"]) for row in rows}
        if len(capacities) != 1:
            raise ValueError("mixed context capacities need separate replay cohorts")
        counts = worker_cohorts[capacity_source]
        counts["sessions"] += 1
        counts["measured_steps"] += sum(row["context"]["prompt_tokens"] is not None for row in rows)
        counts["checkpoint"] += 0
        counts["hard_limit"] += 0
        counts.update(crossings(rows, policy, "worker").keys())

    steps = by_session[coordinator]
    reserve = sessions[coordinator]["native_context"]["window"]["reserve"]
    return {
        "interpretation": "Retrospective policy simulation only; no measured savings.",
        "sha256": {name: digest(data) for name, data in inputs.items()},
        "event_count": len(events), "session_count": len(sessions),
        "events": dict(classifications), "inference_errors": dict(errors),
        "explicit_retry_records": sum(n for label, n in classifications.items() if label.startswith("retry.")),
        "cache_maintenance_timing": dict(warm_lifecycle), "warming_rejection_codes": dict(warm_codes),
        "after_completed_openai_arena": {"rejections": sum(warming_by_session.values()),
                                         "sessions": len(warming_by_session),
                                         "sessions_with_multiple": sum(n > 1 for n in warming_by_session.values()),
                                         "max_rejections_in_one_session": max(warming_by_session.values(), default=0)},
        "coordinator": {"recorded_steps": len(steps), "steps_without_usage": missing,
                        "retained_usage": usage, "cumulative_prompt": sum(usage[k] for k in COUNTERS[:3]),
                        "unattributed_residual": sessions[coordinator]["native_minus_retained_unattributed"],
                        "measured_prompt_only": crossings(steps, policy, "coordinator"),
                        "native_compaction_reserve_sensitivity": crossings(steps, policy, "coordinator", reserve)},
        "worker_assumption": "Non-coordinator sessions with measured steps, as workers; no generation reserve. "
                             "Catalog-only capacities are proxies, not eligible live measurements.",
        "worker_cohorts": {source: dict(counts) for source, counts in worker_cohorts.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit_dir", type=Path)
    print(json.dumps(replay(parser.parse_args().audit_dir), indent=2, sort_keys=True))
