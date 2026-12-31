"""S17A observer, run only through native_containment/run.ps1 -S17A."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from functools import wraps
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from threading import Barrier, Event, Thread
from time import monotonic_ns
import unittest
from unittest.mock import patch
from uuid import uuid4

from controls.context_governance import Run
from controls.execution_observability import dispatch_block_event

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "distribution/opencode/native_containment"))
import probe
from boundary import Boundary


def emit(kind, **fields):
    print(json.dumps({"kind": kind, **fields}, sort_keys=True), flush=True)


def ledger(fixture):
    boundary = fixture.boundary
    run = Run(boundary.run.database)
    with run.transaction() as db:
        attempts = [dict(row) for row in db.execute("SELECT * FROM attempts ORDER BY rowid")]
        sessions = [dict(row) for row in db.execute("SELECT id, role, status FROM sessions ORDER BY rowid")]
    for row in attempts:
        row["occupancy"] = json.loads(row["occupancy"])
    trail = []
    while page := run.audit(after=trail[-1]["sequence"] if trail else 0):
        trail.extend(page)
    # Keep raw timing, accounting and decision evidence; omit checkpoint text.
    events = [row for row in trail if row["kind"] in {
        "checkpoint", "session_opened", "session_completed", "dispatch_blocked", "execution_contained",
    }]
    return dict(attempts=attempts, sessions=sessions, events=events, budget=run.budget_status(),
                accounting=run.ingest_accounting(boundary.key, []),
                arrivals=fixture.arrivals, sends=fixture.sends,
                wire_bytes=[len(wire) for wire in fixture.wires])


def counter(name):
    return int((Path("/sys/fs/cgroup") / name).read_text())


@contextmanager
def resources():
    def sample():
        disk = os.statvfs("/tmp")
        return dict(memory_bytes=counter("memory/memory.usage_in_bytes"),
                    scratch_bytes=(disk.f_blocks - disk.f_bfree) * disk.f_frsize,
                    cpu_ns=counter("cpuacct/cpuacct.usage"))

    samples = []
    done = Event()
    violation = []
    start = monotonic_ns()

    def timeout(*_):
        raise TimeoutError(violation[0] if violation else "fixture exceeded 120 seconds")

    def monitor():
        while not done.is_set():
            try:
                row = sample()
                samples.append({"at_ns": monotonic_ns() - start, **row})
                if row["memory_bytes"] >= 1536 * 2**20 or row["scratch_bytes"] >= 192 * 2**20:
                    violation.append("fixture exceeded a sampled memory or scratch limit")
            except OSError:
                violation.append("required resource counters unavailable")
            if violation:
                os.kill(os.getpid(), signal.SIGALRM)
                return
            done.wait(0.1)

    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(120)
    watcher = Thread(target=monitor, daemon=True)
    watcher.start()
    try:
        yield samples
    finally:
        done.set()
        watcher.join()
        signal.alarm(0)


def peak(intervals):
    now = high = 0
    for _, change in sorted(edge for start, end in intervals for edge in ((start, 1), (end, -1))):
        now += change
        high = max(high, now)
    return high


def timed_methods(timings, start, stack):
    for cls, method in ((Run, "_checkpoint"), (Boundary, "open")):
        original = getattr(cls, method)

        def wrap(original, method):
            @wraps(original)
            def observed(self, *args, **kwargs):
                begin = monotonic_ns() - start
                try:
                    return original(self, *args, **kwargs)
                finally:
                    timings.append(dict(method=method, start_ns=begin, end_ns=monotonic_ns() - start,
                                        rotation=kwargs.get("replace") is not None))
            return observed

        stack.enter_context(patch.object(cls, method, wrap(original, method)))


def normal(n, index):
    start = monotonic_ns()
    clock = lambda: monotonic_ns() - start
    rows, physical, methods, data, batch = [], {}, [], {}, {}
    verdict = "FAIL"
    with resources() as samples:
        try:
            with ExitStack() as stack:
                timed_methods(methods, start, stack)

                def boundary(*args, **kwargs):
                    kwargs["attempts"] = n
                    return Boundary(*args, **kwargs)

                with patch.object(probe, "Boundary", boundary):
                    fixture = probe.Fixture(stack.callback, units=n, mixed=True)
                stack.callback(lambda: data.update(ledger(fixture)))
                shared_release = Event()
                launch = Barrier(n + 1)
                model_specs = (("script", "fast", 1000), ("wide", "deep", 2000))
                for i in range(n):
                    model, variant, capacity = model_specs[i % 2]
                    ref = dict(providerID="fixture", id=model, variant=variant)
                    creation = clock()
                    sid = fixture.session(model=ref)
                    row = dict(sid=sid, model=ref, effective_input=capacity, hard=capacity * 15 // 100,
                               creation=[creation, clock()], outcome=None, terminal=None,
                               canary=f"s17a-worker-{i:02d}-{uuid4().hex}")
                    rows.append(row)
                    root = fixture.data(f"/api/session/{sid}")
                    assert root["model"] == ref and root.get("parentID") is None and root.get("fork") is None
                    assert not fixture.data(f"/api/session/{sid}/context")
                    assert not fixture.data(f"/api/session/{sid}/inbox")
                    fixture.delayed[sid] = Event(), shared_release
                assert set(fixture.inventory()) == {row["sid"] for row in rows}

                dispatch = fixture.boundary.dispatch

                def observed_dispatch(sid, kind, wire, send, **kwargs):
                    trace = dict(sid=sid, boundary_start_ns=clock(), wire_bytes=len(wire))
                    physical.setdefault(sid, []).append(trace)

                    def send_observed():
                        trace["send_start_ns"] = clock()
                        try:
                            return send()
                        finally:
                            trace["send_end_ns"] = clock()
                    try:
                        return dispatch(sid, kind, wire, send_observed, **kwargs)
                    finally:
                        trace["boundary_end_ns"] = clock()

                fixture.boundary.dispatch = observed_dispatch

                def turn(row):
                    launch.wait(4)
                    row["active_start_ns"] = clock()
                    try:
                        messages = fixture.turn(row["sid"], text=row["canary"])
                        row["outcome"] = messages[0]["outcome"]
                        return messages
                    finally:
                        row["active_end_ns"] = clock()

                with ThreadPoolExecutor(max_workers=n) as pool:
                    futures = [pool.submit(turn, row) for row in rows]
                    batch["launch_ns"] = clock()
                    try:
                        launch.wait(4)
                        deadline = monotonic_ns() + 4 * 10**9
                        for row in rows:
                            admitted, _ = fixture.delayed[row["sid"]]
                            assert admitted.wait(max(0, (deadline - monotonic_ns()) / 1e9)), "send rendezvous timed out"
                    finally:
                        batch["release_ns"] = clock()
                        shared_release.set()
                    messages_by_root = [future.result() for future in futures]
                assert len(fixture.wires) == n
                assert sorted(fixture.arrivals) == sorted(fixture.sends)
                assert sorted(fixture.sends) == sorted((row["sid"], "primary") for row in rows)
                # Concurrent appends in the stock fixture are separate operations.
                # Find the wire by its unique canary rather than by append order.
                for row, messages in zip(rows, messages_by_root):
                    verify = clock()
                    wire, = [wire for wire in fixture.wires if row["canary"].encode() in wire]
                    assert all(peer is row or peer["canary"].encode() not in wire for peer in rows)
                    assert row["outcome"] == "succeeded" and '"fixture finished"' in json.dumps(messages)
                    row["wire_sha256"] = sha256(wire).hexdigest()
                    row["artifact_sha256"] = sha256(b"fixture finished").hexdigest()
                    row["verified"] = [verify, clock()]
                    terminal = clock()
                    fixture.boundary.finish(fixture.data, row["sid"])
                    row["terminal"] = [terminal, clock()]
                batch["terminal_ns"] = clock()
                assert peak([(row["active_start_ns"], row["active_end_ns"]) for row in rows]) == n
                assert peak([(t["send_start_ns"], t["send_end_ns"]) for traces in physical.values() for t in traces]) == n
            verify_ledger(data, rows, n)
            verdict = "PASS"
        finally:
            emit("replicate", n=n, index=index, verdict=verdict, workers=rows, transport=physical,
                 methods=methods, ledger=data, batch=batch, resources=samples.copy())


def verify_ledger(data, rows, n):
    assert len(data["sessions"]) == n and all(row["status"] == "completed" for row in data["sessions"])
    assert data["budget"]["attempts"] == {"limit": n, "committed": n, "remaining": 0}
    assert data["budget"]["tokens"]["committed"] == 120 * n
    assert data["budget"]["usd"]["committed"] == "0"
    assert len(data["attempts"]) == n
    assert {"ses_" + row["session"] for row in data["attempts"]} == {row["sid"] for row in rows}
    by_sid = {row["sid"]: row for row in rows}
    for attempt in data["attempts"]:
        row = by_sid["ses_" + attempt["session"]]
        occupancy = attempt["occupancy"]
        assert attempt["status"] == "completed" and attempt["usage"] is None and attempt["retry_of"] is None
        assert attempt["request_sha"] == row["wire_sha256"]
        assert (occupancy["measurement"]["prompt"], occupancy["measurement"]["reserve"]) == (110, 10)
        assert occupancy["hard"] == row["hard"]
        model = row["model"]
        assert occupancy["model"]["model"] == f"{model['providerID']}/{model['id']}"
        assert occupancy["model"]["variant"] == model["variant"]
        assert occupancy["model"]["effective_input"] == row["effective_input"]
    accounts = data["accounting"]["sessions"]
    assert set(accounts) == set(by_sid)
    for account in accounts.values():
        assert not account["provider_final"] and not account["charge_ids"]
        assert all(account[field] is None for field in ("tokens", "native_usd", "provider_charges_usd"))
    assert not any(row["kind"] in ("dispatch_blocked", "execution_contained") for row in data["events"])
    assert sorted(row["session"] for row in data["events"] if row["kind"] == "checkpoint"
                  and row["detail"]["reason"] == "proactive") == sorted(
                      row["sid"].removeprefix("ses_") for row in rows if row["hard"] == 150)


class Controls(probe.Acceptance):
    def fixture(self, **kwargs):
        fixture = super().fixture(**kwargs)
        self.addCleanup(lambda: self.data.update(ledger(fixture)))
        return fixture

    def test_unregistered_and_reopen(self):
        fixture = self.fixture()
        healthy = fixture.session()
        assert fixture.turn(healthy)[0]["outcome"] == "succeeded"
        stranger = fixture.data("/api/session", {"title": "unregistered fixture"})["id"]
        assert fixture.turn(stranger)[0]["outcome"] == "failed"
        run = fixture.boundary.run
        seal, = [e for e in run.audit() if e["kind"] == "execution_contained"]
        assert seal["detail"]["reasons"] == ["unauthorized_session"]
        assert fixture.turn(healthy)[0]["outcome"] == "failed"
        reopened = Run(run.database)
        persisted, = [e for e in reopened.audit() if e["kind"] == "execution_contained"]
        assert persisted == seal
        event = dispatch_block_event(persisted, run_id="s17a-unregistered",
                                     evidence=f"fixture:decision/{persisted['sequence']}")
        result = subprocess.run([sys.executable, "-B", ROOT / "contracts/execution-event/validate.py", "-"],
                                input=json.dumps(event) + "\n", text=True, capture_output=True, timeout=10)
        assert result.returncode == 0, result.stderr
        self.data["validated_event"] = event
        assert fixture.arrivals == [(healthy, "primary"), (stranger, "primary"), (healthy, "primary")]
        assert fixture.sends == [(healthy, "primary")]
        assert reopened.budget_status()["tokens"]["committed"] == probe.UNIT


def control(method):
    start = monotonic_ns()
    case = Controls(method)
    case.data = {}
    timings = []
    with resources() as samples, ExitStack() as stack:
        timed_methods(timings, start, stack)
        result = case.run(unittest.TestResult())
    verdict = "PASS" if result.wasSuccessful() else "FAIL"
    emit("control", name=method, verdict=verdict, ledger=case.data,
         elapsed_ns=monotonic_ns() - start, methods=timings, resources=samples,
         failures=[text for _, text in result.errors + result.failures])
    assert result.wasSuccessful(), method


def main():
    assert os.getuid() == 0 and set(os.listdir("/sys/class/net")) == {"lo"}
    with open(probe.RUNTIME, "rb") as binary:
        assert file_digest(binary, "sha256").hexdigest() == probe.RUNTIME_SHA
    emit("environment", kernel=os.uname().release, runtime_sha256=probe.RUNTIME_SHA,
         memory_limit_bytes=counter("memory/memory.limit_in_bytes"),
         cpu_quota_us=counter("cpu/cpu.cfs_quota_us"), cpu_period_us=counter("cpu/cpu.cfs_period_us"),
         pids_limit=counter("pids/pids.max"), interfaces=["lo"])
    for n in (1, 2, 5, 10):
        for index in range(1, 6):
            normal(n, index)
        emit("stage", n=n, verdict="PASS")
    for method in (
        "test_mixed_model_roots_share_one_remaining_slot",
        "test_interrupt_preserves_admission_and_unsettled_accounting",
        "test_unregistered_and_reopen",
        "test_rotation_recovers_seed_and_accounts_for_handoff_and_continuation",
    ):
        control(method)


if __name__ == "__main__":
    main()
