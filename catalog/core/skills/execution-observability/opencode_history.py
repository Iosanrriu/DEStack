"""Offline adapter for the Arena-18 consumption export, not a live event adapter."""

import argparse
from collections import Counter
from datetime import datetime
from hashlib import file_digest
import json
from pathlib import Path

from detectors import Metric, Observation, Observer, Policy, Violation


# Frozen offline replay thresholds. Context limits come from 9cffc55's
# coordinator prompt-only replay. Other thresholds are diagnostic examples.
PROMPT_CHECKPOINT = 100_000
PROMPT_HARD = 125_000
MILESTONES = {
    "2aa634a67030bc5c1fe7244ae1a1ae230c01880c": "2026-12-29T12:47:19-03:00",
    "49b612677adde95a8639ea2941bfa899283242cd": "2026-12-29T17:28:30-03:00",
}


def coordinator_replay(rows):
    metric_monitor = Observer(Policy(
        metrics={"prompt_tokens": Metric(above=PROMPT_CHECKPOINT - 1, max_increase=20_000),
                 "estimated_tool_context": Metric(above=100_000),
                 "result_chars_per_step": Metric(above=25_000)},
        window_seconds=120, window_samples=3,
    ))
    retry_monitor = Observer(Policy(criteria=frozenset(MILESTONES), repeat_attempts=3,
                                    window_seconds=120, window_samples=3))
    hard_monitor = Observer()
    metrics, retries = Counter(), Counter()
    tool_roots = {}
    counts = Counter()
    pending = dict(MILESTONES)
    milestones = []
    first_hard = last_prompt = last_tool_estimate = None
    for row in sorted(rows, key=lambda row: row["session_step"]):
        step = row["session_step"]
        at = row["started_ms"] // 1000
        prompt = row["context"]["prompt_tokens"]
        components = row["context"]["components_estimated_from_last_raw_index"]
        values = {}
        if prompt is None:
            counts["steps_without_prompt"] += 1
        else:
            values["prompt_tokens"] = last_prompt = prompt
            if first_hard is None and prompt >= PROMPT_HARD:
                decisions = hard_monitor.observe(Observation(at, violations=(Violation.HARD_CONTEXT,)))
                if any(f.action == "contain" for f in decisions):
                    first_hard = step
        if components is not None:
            last_tool_estimate = sum(value for name, value in components.items()
                                     if name.startswith("history.tool."))
            values["estimated_tool_context"] = last_tool_estimate
        chars = [tool["result_text_chars"] for tool in row["tools"]]
        if all(value is not None for value in chars):
            values["result_chars_per_step"] = sum(chars)
        # This monitor spends an offline diagnostic budget. It never admits
        # an attempt that would have crossed the simulated hard limit.
        for finding in metric_monitor.observe(Observation(at, metrics=values, headroom=True)):
            metrics[f"{finding.code}:{finding.action}"] += 1

        accepted = frozenset(commit for commit, stamp in pending.items()
                             if datetime.fromisoformat(row["started"]) >= datetime.fromisoformat(stamp))
        if accepted:
            milestones.append(step)
            for commit in accepted:
                del pending[commit]
        for finding in retry_monitor.observe(Observation(at, accepted=accepted, headroom=True)):
            retries[f"{finding.code}:{finding.action}"] += 1
        for tool in row["tools"]:
            key = (row["message_id"], tool["id"])
            prior = tool["same_input_and_result_prior"]
            counts["tool_operations"] += 1
            root = key
            if prior:
                counts["exact_repeat_links"] += 1
                root = tool_roots.get((prior["message"], prior["tool"]))
                counts["unresolved_repeat_links"] += root is None
            tool_roots[key] = root
            result_ref = json.dumps(root) if root is not None else None
            for finding in retry_monitor.observe(
                Observation(at, accepted=frozenset(), operation=(tool["name"], result_ref), headroom=True)
            ):
                retries[f"{finding.code}:{finding.action}"] += 1

    for monitor, counter in ((metric_monitor, metrics), (retry_monitor, retries)):
        for finding in monitor.finish():
            counter[f"{finding.code}:{finding.action}"] += 1
    return {
        "inference_steps": len(rows),
        **{key: counts[key] for key in
           ("steps_without_prompt", "tool_operations", "exact_repeat_links", "unresolved_repeat_links")},
        "first_simulated_hard_step": first_hard,
        "last_measured_prompt_tokens": last_prompt,
        "last_tool_context_estimate_tokens": last_tool_estimate,
        "verified_milestone_steps": milestones,
        "metric_findings": dict(metrics),
        "retry_findings": dict(retries),
    }


def terminal_boundary(session):
    idle = session.get("time", {}).get("idle")
    last = session.get("last_inference")
    if idle and last and session.get("outcome") == "succeeded":
        return max(datetime.fromisoformat(idle), datetime.fromisoformat(last))
    return None


def replay(root):
    hashes = {}
    for name in ("sessions.json", "inference_events.jsonl"):
        with (root / name).open("rb") as source:
            hashes[name] = file_digest(source, "sha256").hexdigest()
    meta = json.loads((root / "sessions.json").read_text(encoding="utf-8"))
    boundaries = {session["id"]: terminal_boundary(session) for session in meta["sessions"]}
    unexpected = sum(
        len(Observer().observe(Observation(0, violations=(Violation.SESSION,))))
        for session in meta["sessions"] if session["primary_scope"] == "arena18_auxiliary"
    )
    rows, kinds, post_terminal = [], Counter(), Counter()
    with (root / "inference_events.jsonl").open(encoding="utf-8") as source:
        for line in source:
            event = json.loads(line)
            kind = event["type"]
            kinds[kind] += 1
            if kind == "inference" and event["session_id"] == meta["target_session_id"]:
                rows.append(event)
            if kind not in ("cache_warming_started", "cache_warming_failed"):
                continue
            terminal = boundaries[event["session_id"]]
            at = datetime.fromisoformat(event["started"]) if event.get("started") else None
            if terminal is None or at is None or at <= terminal:
                continue
            observer = Observer()
            observer.observe(Observation(int(terminal.timestamp()), terminal=True))
            decisions = observer.observe(Observation(int(at.timestamp()), provider_activity=True))
            if any(f.code == "post_terminal_provider" for f in decisions):
                post_terminal[kind.removeprefix("cache_warming_")] += 1
    return {
        "sha256": hashes,
        "event_count": sum(kinds.values()),
        "row_kinds": dict(kinds),
        "post_terminal_warming_rows": dict(post_terminal),
        "unexpected_session_findings": unexpected,
        "provider_billing": "unverified",
        "coordinator": coordinator_replay(rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit_dir", type=Path)
    print(json.dumps(replay(parser.parse_args().audit_dir), indent=2, sort_keys=True))
