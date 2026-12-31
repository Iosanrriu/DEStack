"""Capture compact evidence from one four-session arm in the native fixture."""

from contextlib import ExitStack
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import sys
from time import monotonic


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "distribution/opencode/native_containment"))
sys.path.insert(0, str(ROOT / "contracts/execution-event"))
import probe
from controls.execution_observability import observe_step
from detectors import Metric, Observation, Observer, Policy
from validate import validate


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ScriptTrace(dict):
    """Witness the payload selected by the existing HTTP handler after admission."""

    def __init__(self, sid, dependency):
        super().__init__()
        self.sid = sid
        self.dependency = dependency
        self.served = []

    def get(self, key, default=None):
        script = super().get(key, default)
        if script:
            assert key == self.sid
            [(tool, arguments)] = script[0]
            assert tool == "write"
            self.served.append(sha(arguments["content"].encode("utf-8")))
        return script


def event(run, session, producer, kind, subject, reference, data):
    return {
        "version": 1, "producer": producer, "run_id": run,
        "event_id": subject, "kind": kind, "subject_id": subject, "session_id": session,
        "revision": 0, "occurred_at": None, "observed_at": None,
        "evidence": [f"{run}/{reference}"], "data": data,
    }


def collect(phase, case, dependency, content, contract):
    with ExitStack() as stack:
        fixture = probe.Fixture(stack.callback)
        sid = fixture.session()
        trace = fixture.scripts = ScriptTrace(sid, dependency)
        messages = fixture.turn(sid, [[
            ("write", {"path": str(fixture.delivery), "content": content}),
        ]], text="Deliver the fixture text to the designated artifact.")
        assert fixture.inventory() == {sid: str(fixture.project)}
        assert fixture.arrivals == fixture.sends == [(sid, "primary")] * 2
        assert len(trace.served) == 1
        artifact = fixture.delivery.read_bytes()

        boundary = fixture.boundary
        with boundary.run.transaction() as db:
            receipts = list(db.execute(
                "SELECT request_sha, kind, status, retry_of, usage FROM attempts "
                "WHERE session=? ORDER BY rowid", (boundary.sessions[sid],),
            ))
        assert len(receipts) == 2
        session = f"session/{sha(sid.encode('utf-8'))}"
        run = f"s12b/{phase}/{case}"
        make_event = partial(event, run, session)
        events = [make_event(
            "s12b/mock-ledger", "attempt_receipt", f"mock/{n}", f"ledger/attempt/{n}",
            {"request_sha256": request, "model": probe.MODEL, "purpose": purpose,
             "outcome": status, "retry_of": retry, "tokens": usage, "provider_request_id": None},
        ) for n, (request, purpose, status, retry, usage) in enumerate(receipts, 1)]
        events.append(make_event(
            "s12b/native-idle", "session_lifecycle", session, "native/idle",
            {"state": messages[0]["outcome"], "model": probe.MODEL,
             "parent": {"status": "none"}, "initiator": {"status": "unknown"},
             "replaces": {"status": "none"}},
        ))

        match = artifact == contract
        observer = Observer(Policy(metrics={"delivery_mismatch": Metric(above=0)}))
        findings = observe_step(
            observer, Observation(at=0, metrics={"delivery_mismatch": int(not match)}),
            clock=lambda: int(monotonic()), trusted_headroom=False,
        )
        if match:
            events.append(make_event(
                "s12b/artifact-verifier", "task_progress", "delivery", "artifact/bytes",
                {"status": "verified_complete", "artifact_sha256": sha(artifact),
                 "verification": "exact-delivery-bytes"},
            ))
        return {
            "session": session, "dependency": trace.dependency,
            "selected_sha256": trace.served[0], "artifact_sha256": sha(artifact),
            "observer": [{"code": finding.code, "action": finding.action} for finding in findings],
            "events": events,
        }


if __name__ == "__main__":
    phase, input_path = sys.argv[1:]
    assert phase in {"baseline", "corrected"}
    assert not probe.RED and os.getuid() == 0 and set(os.listdir("/sys/class/net")) == {"lo"}
    assert sha(Path(probe.RUNTIME).read_bytes()) == probe.RUNTIME_SHA
    config = json.loads(Path(input_path).read_bytes())
    routes, payloads = config["routes"], config["payloads"]
    assert len(routes) == 4 and set(routes.values()) == set(payloads)
    contract = (HERE / "delivery-contract.txt").read_text(encoding="utf-8").encode("utf-8")
    rows = {
        case: collect(phase, case, source, payloads[source], contract)
        for case, source in sorted(routes.items())
    }
    events = [json.dumps(event) for row in rows.values() for event in row["events"]]
    assert validate(events) == len(events)
    print(json.dumps({
        "phase": phase, "isolation": {"interfaces": ["lo"], "native_sha256": probe.RUNTIME_SHA},
        "input": {
            "routes": routes, "delivery_sha256": sha(contract),
            "payload_sha256": {source: sha(value.encode("utf-8")) for source, value in payloads.items()},
        },
        "cases": rows,
    }, indent=2, sort_keys=True))
