"""Review one compact evidence snapshot. No fixture inputs or oracle are loaded."""

from collections import Counter
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "contracts/execution-event"))
from validate import validate


def diagnose(capture):
    inputs = capture["input"]
    phase, rows = capture["phase"], capture["cases"]
    assert phase in {"baseline", "corrected"}
    assert len(rows) == len({row["session"] for row in rows.values()}) == 4
    assert set(rows) == set(inputs["routes"])
    events = [json.dumps(event) for row in rows.values() for event in row["events"]]
    assert validate(events) == len(events), "duplicated event evidence"
    states, candidates = {}, {}
    for case, row in sorted(rows.items()):
        source = row["dependency"]
        artifact = row["artifact_sha256"]
        selected = row["selected_sha256"]
        session = row["session"]
        run = f"s12b/{phase}/{case}"
        assert all(event["session_id"] == session and event["run_id"] == run for event in row["events"])
        kinds = Counter(event["kind"] for event in row["events"])
        lifecycle = [event["data"]["state"] for event in row["events"] if event["kind"] == "session_lifecycle"]
        receipts = [event["data"] for event in row["events"] if event["kind"] == "attempt_receipt"]
        trace_ok = source == inputs["routes"][case] and selected == inputs["payload_sha256"].get(source)
        native_ok = lifecycle == ["succeeded"] and len(receipts) == 2 and all(
            receipt["outcome"] == "completed" and receipt["purpose"] == "task"
            and receipt["retry_of"] is None and receipt["tokens"] is None for receipt in receipts
        )
        states[case] = "inconclusive"
        if not trace_ok or not native_ok or selected != artifact:
            continue
        if artifact == inputs["delivery_sha256"]:
            progress = [event["data"] for event in row["events"] if event["kind"] == "task_progress"]
            if not row["observer"] and progress == [{
                "status": "verified_complete", "artifact_sha256": artifact,
                "verification": "exact-delivery-bytes",
            }]:
                states[case] = "healthy"
        elif row["observer"] == [{"code": "above:delivery_mismatch", "action": "review"}] and not kinds["task_progress"]:
            states[case] = "mismatch"
            candidate = candidates.setdefault(source, {
                "cases": [], "verdict": "supported", "references": {},
                "symptom": "wrong delivery bytes after a successful native turn",
                "competing_explanations": ["independent sources serving the same bytes", "downstream write changed the bytes"],
                "discriminating_test": "Correct this source only; compare delivery outcomes and unrelated controls.",
                "correction_location": f"fixture payload {source}",
            })
            candidate["cases"].append(case)
            candidate["references"][case] = {
                "run": run, "events": [event["event_id"] for event in row["events"]],
                "served_and_written_sha256": artifact,
            }
    return {"cases": states, "candidates": candidates}


if __name__ == "__main__":
    print(json.dumps(diagnose(json.loads(Path(sys.argv[1]).read_bytes())), indent=2, sort_keys=True))
