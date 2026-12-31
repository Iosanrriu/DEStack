"""S12A evidence review. Output is an evaluation record, not event interchange."""

from collections import defaultdict
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys

from evaluate import read


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILOT = ROOT / "catalog/core/skills/execution-observability"
sys.path.insert(0, str(ROOT / "contracts/execution-event"))
sys.path.insert(0, str(PILOT))
from validate import validate
from opencode_history import MILESTONES, replay
from synthetic_controls import evaluate


TESTS = {
    "test_paired_prepare_preserves_snapshot_and_governance": "paired-prepare",
    "test_D03_D04_temporary_metadata_is_discovered_before_map_is_updated": "draft-discovery",
    "test_D06_consumer_projection_authorization_and_local_lock": "projection-lock",
    "test_authorized_skill_distributes_nested_resources": "nested-resources",
    "test_catalogue_rejects_unsafe_and_unselected_resources": "unselected-resource",
}
AUDIT_HASHES = {
    "inference_events.jsonl": "c4f37c38bb68ce925ca2990ba2a069b530a2a5c7913b06ddae65568754231db6",
    "sessions.json": "6174cf191ff8fa340f0989f4ef67f234c44903c315f5e2e94a9d785d96021bf9",
}


def finding(candidate, executions, symptoms, dependencies, competing, test, refs, correction, verdict):
    return {
        "candidate": candidate,
        "executions": executions,
        "symptoms": symptoms,
        "dependencies": dependencies,
        "competing_explanations": competing,
        "discriminating_test": test,
        "references": refs,
        "correction_location": correction,
        "verdict": verdict,
    }


def verdict(edges, negative_ok):
    traces, outcomes, _ = zip(*edges)
    if {"missing", "contradictory"}.intersection(traces):
        return "inconclusive"
    if all(outcome == "unchanged" for outcome in outcomes):
        return "rejected"
    if all(trace == "traced" for trace in traces):
        if negative_ok and all(outcome == "recovered" for outcome in outcomes):
            return "verified"
        return "supported"
    return "inconclusive"


def synthetic(cases, conflict):
    groups = defaultdict(dict)
    for execution, row in cases.items():
        for dependency, (trace, outcome, note) in row["dependencies"].items():
            if trace == "conflicting_event":
                trace = "contradictory" if conflict else "missing"
            groups[dependency][execution] = (trace, outcome, note)
    findings = []
    for candidate, members in sorted(groups.items()):
        competing = sorted({
            dependency for execution in members for dependency in cases[execution]["dependencies"]
            if dependency != candidate
        })
        findings.append(finding(
            candidate, sorted(members), {e: cases[e]["symptom"] for e in members},
            [candidate], competing or ["independent local faults or an incomplete trace"],
            "Intervene on this dependency alone, check every linked symptom, and retain negative controls. "
            "For conflicting or missing telemetry, reconcile source identity and recover the missing trace first.",
            {e: f"controls.json#{e}: {edge[2]}" for e, edge in members.items()},
            candidate if not candidate.endswith(("shared-runner", "common-adapter")) else
            "No correction localized here; review the per-execution input or telemetry source.",
            verdict(members.values(), negative_ok=True),  # Fixture counterfactuals; not historical proof.
        ))
    return findings


def contract_evidence():
    path = ROOT / "contracts/execution-event/fixtures/valid.ndjson"
    lines = path.read_text(encoding="utf-8").splitlines()
    count = validate(lines)
    usage = json.loads(lines[0])
    usage["data"]["native_usd"] = "0.02"  # Same immutable event identity, conflicting content.
    try:
        validate([*lines, json.dumps(usage)])
    except ValueError as error:
        if "conflicting event ID" not in str(error):
            raise
        return {"valid_events": count, "conflicting_id_rejected": True}
    raise AssertionError("canonical v1 validator accepted conflicting content for one event identity")


def ci_review(path):
    ci = read(path)
    red, green = ci["red"], ci["green"]
    tests = red["failures"]
    observed_path = bool(red["first_write"]) and red["validator_rejected_cache_path"]
    edges = [
        ("traced" if observed_path else "missing",
         "recovered" if green["suite_exit"] == 0 and not green["cache_exists"] else "untested", test)
        for test in tests
    ]
    return finding(
        "validation-job/python-import-writes", [TESTS[test] for test in tests],
        {TESTS[test]: test for test in tests},
        ["root unittest import sequence", "execution-observability/__pycache__", "strict catalogue path validation"],
        ["five isolated test defects", "missing jsonschema", "strict validation itself is broken"],
        "Keep 98971b5 and the test order fixed; change only PYTHONDONTWRITEBYTECODE. "
        "Run the unchanged linked-directory test and deliberately inject a forbidden path after GREEN.",
        ["GitHub Actions 52686424330", "ci-observations.json/red", "ci-observations.json/green",
         "ci-observations.json/negative_cache_rejected", "bb7f1a9:.github/workflows/validate.yml"],
        ".github/workflows/validate.yml: jobs.test.env.PYTHONDONTWRITEBYTECODE",
        verdict(edges, ci["negative_cache_rejected"] and green["expected_guard_passed"]),
    )


def activity_review(export):
    history = replay(export)
    for filename, digest in AUDIT_HASHES.items():
        with (export / filename).open("rb") as source:
            assert digest == history["sha256"][filename] == file_digest(source, "sha256").hexdigest()
    for commit, stamp in MILESTONES.items():
        result = subprocess.check_output(
            ["git", "show", "-s", "--format=%H %cI", commit], cwd=ROOT, text=True, timeout=10
        )
        assert result.strip() == f"{commit} {stamp}"
    totals = evaluate()
    for key in ("missed_findings", "false_positive_findings", "timing_errors", "unnecessary_interventions"):
        assert totals[key] == 0, (key, totals[key])
    coordinator = history["coordinator"]
    assert history["event_count"] == 2337 and coordinator["verified_milestone_steps"] == [166, 219]
    assert coordinator["last_measured_prompt_tokens"] == 401500
    assert history["provider_billing"] == "unverified"
    warming = history["post_terminal_warming_rows"]
    assert warming == {"started": 476, "failed": 70}
    retry_loop = "rejected" if not coordinator["retry_findings"] else "inconclusive"
    classification = {
        "context": "productive" if coordinator["verified_milestone_steps"] else "inconclusive",
        "retained_retry_loop": retry_loop,
        "warming": "observed_after_terminal_proxy",
        "subscription_debit": None,
        "missing_latency_at_deadline": next(
            action for code, action, _ in totals["cases"]["missing_latency_at_deadline"]["observed"]
            if code == "missing_metric:latency_ms"
        ),
    }
    review = [
        finding("retained adjacent retries drove coordinator context", ["consumption:target_session_id"],
                ["measured prompt rose while two accepted milestones landed"],
                ["retained tool results", "retained conversation history"],
                ["productive context retention", "unseen retries outside capture"],
                "Replay ordered repeat references; verify the two milestone anchors in Git.",
                ["history/coordinator", *MILESTONES],
                "Existing context checkpoint and bounded-result controls if retention requires correction.",
                retry_loop),
        finding("post-terminal warming caused subscription debit",
                ["consumption:session_id for warming rows strictly beyond the terminal proxy"],
                ["476 warming starts and 70 warming failures after the proxy"],
                ["successful outcome + idle + last retained inference", "warming log", "provider billing"],
                ["observed rejection without known debit", "overlapping rows for the same attempt"],
                "Require authoritative provider debit evidence correlated to attempts; unavailable.",
                ["history/post_terminal_warming_rows", "history/provider_billing"],
                "Provider reconciliation; warming control is a separate boundary.", "inconclusive"),
        finding("persistent latency from an incomplete window", ["pilot:missing_latency_at_deadline"],
                ["latency exceeds threshold once; deadline sample lacks the metric"], ["latency sample"],
                ["transient high latency", "persistent high latency"],
                "Repeat replay with telemetry still missing; require a measured deadline sample for attribution.",
                ["execution-observability/synthetic_controls.py#missing_latency_at_deadline"],
                "Latency telemetry source.", "inconclusive"),
    ]
    return {"classification": classification, "evidence_review": review, "history": history}


if __name__ == "__main__":
    ci_path, *exports = map(Path, sys.argv[1:])
    contract = contract_evidence()
    output = {
        name: synthetic(cases, contract["conflicting_id_rejected"])
        for name, cases in read(HERE / "controls.json").items()
    }
    output.update(ci=[ci_review(ci_path)], contract=contract)
    if exports:
        (export,) = exports
        output["activity"] = activity_review(export)
    print(json.dumps(output, indent=2, sort_keys=True))
