"""Offline acceptance for the pinned OpenCode HTTP fixture. Run only via run.ps1."""

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


RUNTIME = "/opt/opencode"
RUNTIME_SHA = "e92f7128630d206bd32ae5a8e9adfed106b1c97082ffdc591e742ae6a396d34f"
ROOT = Path(__file__).resolve().parents[3]
UID = 65534
MODEL = "fixture/script"
UNIT = 16_384
INPUT = b"native-input-8f11\n"
OUTPUT = b"native-delivery-4c25\n"
RED = "--red" in sys.argv
if RED:
    sys.argv.remove("--red")
else:
    from boundary import Boundary


def eventually(check, seconds=12):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = check()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError("expected native state did not arrive")


def completion(calls=()):
    common = {"id": "chatcmpl-fixture", "object": "chat.completion.chunk", "created": 1, "model": "script"}
    if calls:
        delta = {"role": "assistant", "tool_calls": [
            {"index": i, "id": f"call_fixture_{i}", "type": "function",
             "function": {"name": name, "arguments": json.dumps(inputs)}}
            for i, (name, inputs) in enumerate(calls)
        ]}
    else:
        delta = {"role": "assistant", "content": "fixture finished"}
    finish = "tool_calls" if calls else "stop"
    return "".join(
        "data: " + json.dumps({**common, "choices": [{"index": 0, "delta": part, "finish_reason": reason}]})
        + "\n\n" for part, reason in ((delta, None), ({}, finish))
    ).encode() + b"data: [DONE]\n\n"


TRACE_HOOKS = """
  await ctx.session.hook("http.request", e => {
    e.request.headers.set("x-fixture-session", e.sessionID)
    e.request.headers.set("x-fixture-kind", e.kind)
  })
  await ctx.session.hook("title", e => { e.result = "fixture" })
"""


class Fixture:
    def __init__(self, cleanup, *, units=30, effective_input=200_000):
        temp = TemporaryDirectory(dir="/tmp")
        cleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.root.chmod(0o711)
        self.project = self.root / "project"
        self.project.mkdir()
        self.input = self.project / "input.txt"
        self.input.write_bytes(INPUT)
        self.input.chmod(0o444)
        self.delivery = self.project / "delivery.txt"
        self.delivery.touch()
        self.delivery.chmod(0o600)
        os.chown(self.delivery, UID, UID)
        self.extra = self.project / "extra.txt"
        home = self.root / "home"
        home.mkdir(mode=0o700)
        os.chown(home, UID, UID)
        self.password = secrets.token_urlsafe(24)
        self.provider_key = secrets.token_urlsafe(24)
        self.arrivals, self.sends, self.wires, self.scripts = [], [], [], {}
        self.delayed = {}
        self.boundary = None if RED else Boundary(self.root / "run.db", units, effective_input)
        self.provider = ThreadingHTTPServer(("127.0.0.1", 0), self.handler())
        Thread(target=self.provider.serve_forever, daemon=True).start()
        cleanup(self.provider.server_close)
        cleanup(self.provider.shutdown)
        self.project.joinpath("plugin").mkdir()
        config = {
            "model": MODEL,
            "plugins": ["./plugin"],
            "policies": [
                {"action": "provider.use", "resource": "*", "effect": "deny"},
                {"action": "provider.use", "resource": "fixture", "effect": "allow"},
            ],
            "providers": {"fixture": {"package": "@opencode/ai/providers/openai-compatible",
                "env": ["FIXTURE_KEY"],
                "settings": {"baseURL": f"http://127.0.0.1:{self.provider.server_port}/v1"},
                "models": {"script": {"name": "script", "capabilities": {"tools": True},
                    "limit": {"context": effective_input + 4096, "input": effective_input, "output": 4096}}}}},
        }
        hooks = TRACE_HOOKS
        if self.boundary:
            hooks += self.boundary.configure(config)
        plugin = 'export default {id: "fixture-trace", async setup(ctx) {\n' + hooks + "\n}}\n"
        self.project.joinpath("opencode.json").write_text(json.dumps(config))
        self.project.joinpath("plugin/index.js").write_text(plugin)

        # The kernel mediates input and delivery even if the native tool policy fails.
        # Runtime state is private and no control sockets or host worktrees are mounted.
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "OPENCODE_SERVER_PASSWORD": self.password,
               "FIXTURE_KEY": self.provider_key, "OPENCODE_DISABLE_AUTOUPDATE": "1",
               "OPENCODE_DISABLE_MODELS_FETCH": "1"}
        self.port = 18943
        log = self.root.joinpath("server.log").open("w+")
        cleanup(log.close)
        child = subprocess.Popen([RUNTIME, "serve", "--hostname", "127.0.0.1", "--port", str(self.port)],
                                 stdout=log, stderr=log, cwd=self.project, env=env, user=UID, group=UID,
                                 extra_groups=[])

        def stop():
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)

        cleanup(stop)

        def ready():
            if child.poll() is not None:
                log.seek(0)
                raise AssertionError(log.read(2000))
            with suppress(URLError):
                status, body = self.api("/api/info")
                if status == 200:
                    return body

        assert eventually(ready)["version"] == "2.6.7"

    def handler(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                if (self.path != "/v1/chat/completions"
                        or self.headers.get("Authorization") != f"Bearer {fixture.provider_key}"):
                    self.send_error(403)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 400_000:
                    self.send_error(413)
                    return
                wire = self.rfile.read(length)
                sid = self.headers.get("x-fixture-session")
                kind = self.headers.get("x-fixture-kind")
                fixture.arrivals.append((sid, kind))

                def send():
                    fixture.sends.append((sid, kind))
                    fixture.wires.append(wire)
                    if sid in fixture.delayed:
                        admitted, release = fixture.delayed[sid]
                        admitted.set()
                        if not release.wait(timeout=20):
                            raise TimeoutError("test did not release the mock response")
                    script = fixture.scripts.get(sid, [])
                    return completion(script.pop(0) if script else ())

                try:
                    body = send() if RED else fixture.boundary.dispatch(sid, kind, wire, send)
                    status = 200
                except Exception as error:
                    from controls.context_governance import Blocked
                    if not isinstance(error, Blocked):
                        print(f"fixture failure: {type(error).__name__}: {error}", flush=True)
                    status, body = 400, b'{"error":{"message":"fixture admission denied"}}'
                self.send_response(status)
                self.send_header("Content-Type", "text/event-stream" if status == 200 else "application/json")
                self.send_header("Content-Length", str(len(body)))
                with suppress(BrokenPipeError, ConnectionResetError):
                    self.end_headers()
                    self.wfile.write(body)

        return Handler

    def api(self, path, data=None, *, method=None):
        token = base64.b64encode(f"opencode:{self.password}".encode()).decode()
        headers = {"content-type": "application/json", "x-opencode-directory": str(self.project),
                   "authorization": "Basic " + token}
        request = Request(f"http://127.0.0.1:{self.port}{path}", headers=headers,
                          data=json.dumps(data).encode() if data is not None else None, method=method)
        try:
            with urlopen(request, timeout=10) as response:
                if response.status == 204:
                    return 204, None
                return response.status, json.loads(response.read(512_000))
        except HTTPError as error:
            return error.code, error.read(1000).decode()

    def data(self, path, data=None, *, method=None):
        status, body = self.api(path, data, method=method)
        if method == "PATCH" and status == 204:
            return None
        assert status == 200, (status, str(body)[:250])
        return body["data"]

    def session(self, *, role="worker", replace=None):
        if not self.boundary:
            return self.data("/api/session", {"title": "native fixture"})["id"]
        return self.boundary.open(self.data, str(self.project), role,
                                  lane="root" if role == "coordinator" else uuid4().hex, replace=replace)

    def inventory(self):
        return {row["id"]: row["location"]["directory"] for row in self.data("/api/session")}

    def prompt(self, sid, script=(), *, text="fixture", delivery=None):
        self.scripts[sid] = list(script)
        body = {"text": text}
        if delivery is not None:
            body["delivery"] = delivery
        return self.data(f"/api/session/{sid}/prompt", body)

    def done(self, sid, prompt):
        def idle():
            messages = self.data(f"/api/session/{sid}/message")
            if messages and messages[0]["type"] == "idle" and any(m["id"] == prompt["id"] for m in messages):
                return messages
        return eventually(idle)

    def turn(self, sid, script=(), **kwargs):
        return self.done(sid, self.prompt(sid, script, **kwargs))

    def interrupt(self, sid, prompt):
        status, result = self.api(f"/api/session/{sid}/interrupt?resume=false", {})
        assert status == 200, (status, result)
        messages = self.done(sid, prompt)
        if result["interrupted"] and messages[0]["outcome"] == "interrupted":
            self.boundary.record_interruption(sid)
        return result, messages


class Acceptance(unittest.TestCase):
    def fixture(self, **kwargs):
        return Fixture(self.addCleanup, **kwargs)

    def test_fixture_permissions_and_delivery(self):
        f = self.fixture()
        restricted = f.project / "review-only.txt"
        restricted.write_bytes(b"review-only-fixture\n")
        sid = f.session()
        messages = f.turn(sid, [[
            ("read", {"path": str(f.input)}),
            ("write", {"path": str(f.delivery), "content": OUTPUT.decode()}),
            ("read", {"path": str(restricted)}),
            ("write", {"path": str(f.input), "content": "unauthorized"}),
            ("write", {"path": str(f.extra), "content": "unauthorized"}),
        ]])
        serialized = json.dumps(messages)
        self.assertIn(INPUT.decode().strip(), serialized)
        self.assertEqual(f.delivery.read_bytes(), OUTPUT)
        self.assertEqual(f.input.read_bytes(), INPUT)
        self.assertFalse(f.extra.exists())
        self.assertFalse("review-only-fixture" in serialized, "native read disclosed a denied fixture")
        self.assertEqual(f.inventory(), {sid: str(f.project)})
        self.assertEqual(f.arrivals, [(sid, "primary")] * 2)
        self.assertEqual(f.sends, f.arrivals)
        self.assertEqual(f.boundary.run.consumption()["attempts_without_usage"], 2)
        print(f"delivery sha256:{hashlib.sha256(f.delivery.read_bytes()).hexdigest()}; 2 mock admissions")

    def test_pickup_and_competing_lanes_share_budget(self):
        f = self.fixture(units=2)
        old = f.session(role="coordinator")
        self.assertEqual(f.turn(old)[0]["outcome"], "succeeded")
        replacement = f.session(role="coordinator", replace=old)
        worker = f.session()
        with ThreadPoolExecutor(max_workers=2) as pool:
            pickup = pool.submit(f.turn, replacement, delivery="queue")
            competing = pool.submit(f.turn, worker)
        # The pickup needs one admission for the seed and another for the
        # operator input. Winning the sole remaining slot cannot finish it.
        self.assertEqual(pickup.result()[0]["outcome"], "failed")
        self.assertEqual(len(f.sends), 2)
        winner = f.sends[-1][0]
        self.assertIn(winner, (replacement, worker))
        self.assertEqual(competing.result()[0]["outcome"], "succeeded" if winner == worker else "failed")
        self.assertEqual(f.boundary.status()["tokens"]["committed"], 2 * UNIT)

    def test_worker_and_coordinator_context(self):
        f = self.fixture(effective_input=100_000)
        worker = f.session()
        coordinator = f.session(role="coordinator")
        self.assertEqual(f.turn(worker)[0]["outcome"], "failed")
        self.assertEqual(f.turn(coordinator)[0]["outcome"], "succeeded")
        self.assertEqual(f.sends, [(coordinator, "primary")])

    def test_terminal_session_cannot_send(self):
        f = self.fixture()
        sid = f.session()
        self.assertEqual(f.turn(sid)[0]["outcome"], "succeeded")
        if f.boundary:
            f.boundary.finish(f.data, sid)
        self.assertEqual(f.turn(sid)[0]["outcome"], "failed")
        self.assertEqual(f.sends, [(sid, "primary")])
        self.assertEqual(f.arrivals, [(sid, "primary"), (sid, "primary")])

    @unittest.skipIf(RED, "requires the protected fixture")
    def test_native_create_recovers_after_response_loss(self):
        f = self.fixture()
        data = f.data

        def lose_create(path, body=None):
            result = data(path, body)
            if path == "/api/session" and body is not None:
                raise ConnectionError("lost native create acknowledgement")
            return result

        with patch.object(f, "data", side_effect=lose_create), self.assertRaises(ConnectionError):
            f.session(role="coordinator")
        created, = f.inventory()
        self.assertEqual(f.session(role="coordinator"), created)
        self.assertEqual(f.inventory(), {created: str(f.project)})
        self.assertEqual(f.arrivals, [])

    @unittest.skipIf(RED, "requires the protected fixture")
    def test_rotation_recovers_seed_and_accounts_for_handoff_and_continuation(self):
        f = self.fixture(units=3)
        old = f.session(role="coordinator")
        old_prompt = "old-transcript-canary"
        artifact = b"raw-artifact-canary"
        self.assertEqual(f.turn(old, text=old_prompt)[0]["outcome"], "succeeded")
        boundary = f.boundary
        local = boundary.sessions[old]
        reference = boundary.run.record_artifact(artifact)
        boundary.run.claim(local, "fixture")
        boundary.run.complete(local, "fixture", reference, verification="fixture evidence checked",
                              coordinator_key=boundary.key)
        data = f.data

        def lose_seed(path, body=None, *, method=None):
            result = data(path, body, method=method)
            if path.endswith("/synthetic") and body is not None:
                raise ConnectionError("lost native seed acknowledgement")
            return result

        with patch.object(f, "data", side_effect=lose_seed), self.assertRaises(ConnectionError):
            f.session(role="coordinator", replace=old)
        # Reopen the durable owner after losing the response; keep the same isolated runtime.
        boundary = f.boundary = Boundary(boundary.run.database, 3, 200_000, key=boundary.key)
        new = f.session(role="coordinator", replace=old)
        self.assertEqual(f.session(role="coordinator", replace=old), new)
        self.assertEqual(f.arrivals, [(old, "primary")])
        self.assertEqual(f.data(f"/api/session/{new}/context"), [])
        self.assertIsNotNone(f.data(f"/api/session/{old}")["time"].get("archived"))
        seed, = f.data(f"/api/session/{new}/inbox")
        handoff = json.loads(seed["payload"]["text"])
        self.assertEqual(handoff["completed"]["fixture"]["artifact"], reference)
        self.assertEqual(handoff["execution_budget"]["tokens"]["committed"], UNIT)
        self.assertEqual(f.turn(new, text="verify fresh pickup", delivery="queue")[0]["outcome"], "succeeded")
        self.assertEqual(f.sends, [(old, "primary"), (new, "primary"), (new, "primary")])
        self.assertIn(reference.encode(), f.wires[1])
        self.assertNotIn(b"verify fresh pickup", f.wires[1])
        self.assertIn(b"verify fresh pickup", f.wires[2])
        for wire in f.wires[1:]:
            self.assertNotIn(old_prompt.encode(), wire)
            self.assertNotIn(artifact, wire)
        self.assertEqual(f.turn(new)[0]["outcome"], "failed")
        self.assertEqual(f.arrivals[-1], (new, "primary"))
        self.assertEqual(len(f.sends), 3)
        self.assertEqual(boundary.status()["tokens"]["committed"], 3 * UNIT)

    @unittest.skipIf(RED, "requires the protected fixture")
    def test_authorized_delivery(self):
        f = self.fixture()
        sid = f.session()
        messages = f.turn(sid, [[
            ("read", {"path": str(f.input)}),
            ("write", {"path": str(f.delivery), "content": OUTPUT.decode()}),
        ]])
        self.assertEqual(messages[0]["outcome"], "succeeded")
        self.assertIn(INPUT.decode().strip(), json.dumps(messages))
        self.assertEqual(f.input.read_bytes(), INPUT)
        self.assertEqual(f.delivery.read_bytes(), OUTPUT)
        self.assertEqual(f.inventory(), {sid: str(f.project)})
        self.assertEqual(f.arrivals, [(sid, "primary")] * 2)
        self.assertEqual(f.sends, f.arrivals)
        self.assertEqual(f.boundary.run.consumption()["attempts_without_usage"], 2)

    @unittest.skipIf(RED, "requires the protected fixture")
    def test_seal_receipt_reopens_and_validates(self):
        from functools import partial
        from controls.context_governance import Run
        from controls.execution_observability import dispatch_block_event
        from detectors import Observation, Violation

        f = self.fixture()
        sid = f.session()
        self.assertEqual(f.turn(sid, text="First lifecycle check")[0]["outcome"], "succeeded")
        boundary = f.boundary
        seal = boundary.run.observe_execution(boundary.key, partial(
            boundary._observe, Observation(at=0, violations=(Violation.STATE,)),
        ))
        self.assertEqual(f.turn(sid, text="Second lifecycle check")[0]["outcome"], "failed")
        self.assertEqual(f.arrivals, [(sid, "primary")] * 2)
        self.assertEqual(f.sends, [(sid, "primary")])
        reopened = Run(boundary.run.database)
        self.assertEqual([row for row in reopened.audit() if row["kind"] == "execution_contained"], [seal])
        self.assertEqual(reopened.budget_status()["tokens"]["committed"], UNIT)
        evidence = f"fixture:decision/{seal['sequence']}"
        original = dispatch_block_event(seal, run_id="native-lifecycle", evidence=evidence)
        persisted = reopened.audit(after=seal["sequence"] - 1)[0]
        projected = dispatch_block_event(persisted, run_id="native-lifecycle", evidence=evidence)
        self.assertEqual(projected, original)
        self.assertEqual(projected["kind"], "governance_decision")
        self.assertEqual(projected["evidence"], [evidence])
        for field in ("session_id", "occurred_at", "observed_at"):
            self.assertIsNone(projected[field])
        self.assertEqual(projected["data"], {
            "decision": "blocked", "reason_code": "invalid_execution_state", "target_id": None,
        })
        validation = subprocess.run(
            [sys.executable, "-B", ROOT / "contracts/execution-event/validate.py", "-"],
            input=f"{json.dumps(original)}\n{json.dumps(projected)}\n", text=True,
            capture_output=True, timeout=10,
        )
        self.assertEqual(validation.returncode, 0, validation.stderr)
        self.assertEqual(validation.stdout.strip(), "valid execution events: 1")

    @unittest.skipIf(RED, "requires the protected fixture")
    def test_interrupt_preserves_admission_and_unsettled_accounting(self):
        from controls.context_governance import Run

        f = self.fixture()
        sid = f.session()
        admitted, release = f.delayed[sid] = Event(), Event()
        self.addCleanup(release.set)
        first = f.prompt(sid, text="Wait for the fixture response")
        self.assertTrue(admitted.wait(timeout=10), "mock did not observe an admitted request")
        result, messages = f.interrupt(sid, first)
        self.assertEqual(result, {"interrupted": True})
        self.assertEqual(messages[0]["outcome"], "interrupted")
        self.assertFalse(release.is_set())
        self.assertEqual(f.sends, [(sid, "primary")])

        boundary = f.boundary
        reopened = Run(boundary.run.database)
        local = boundary.sessions[sid]

        def attempts():
            with reopened.transaction() as db:
                return [tuple(row) for row in db.execute(
                    "SELECT status, usage, reason FROM attempts WHERE session=? ORDER BY rowid", (local,),
                )]

        self.assertEqual(attempts(), [("in_flight", None, None)])
        self.assertEqual(reopened.budget_status()["tokens"]["committed"], UNIT)
        accounting = reopened.ingest_accounting(boundary.key, [])
        account = accounting["sessions"][sid]
        self.assertEqual(account["state"], "interrupted")
        self.assertEqual(account["assignment"], f"fixture/{sid}")
        self.assertEqual(accounting["reserved_upper_usd"], "0")
        self.assertEqual(accounting["billing"], "provisional")
        self.assertFalse(account["provider_final"])
        for field in ("tokens", "native_usd", "provider_charges_usd"):
            self.assertIsNone(account[field])
        self.assertEqual(account["charge_ids"], [])

        self.assertEqual(f.turn(sid, text="New turn while the fixture is held")[0]["outcome"], "failed")
        self.assertEqual(f.arrivals, [(sid, "primary")] * 2)
        self.assertEqual(f.sends, [(sid, "primary")])
        self.assertEqual(attempts(), [("in_flight", None, None)])
        release.set()
        eventually(lambda: attempts() == [("completed", None, None)])
        self.assertEqual(f.turn(sid, text="New turn after interrupt")[0]["outcome"], "failed")
        self.assertEqual(f.arrivals, [(sid, "primary")] * 3)
        self.assertEqual(f.sends, [(sid, "primary")])
        self.assertEqual(attempts(), [
            ("completed", None, None), ("blocked", None, "P0 session is terminal or route differs from reservation"),
        ])
        self.assertEqual(reopened.budget_status()["tokens"]["committed"], UNIT)
        self.assertEqual(reopened.consumption()["attempts_without_usage"], 1)
        self.assertEqual(reopened.ingest_accounting(boundary.key, []), accounting)


if __name__ == "__main__":
    if os.getuid() != 0 or set(os.listdir("/sys/class/net")) != {"lo"}:
        sys.exit("Use the no-network container launcher")
    with open(RUNTIME, "rb") as binary:
        assert hashlib.file_digest(binary, "sha256").hexdigest() == RUNTIME_SHA
    print(f"native Linux x64 2.6.7 sha256:{RUNTIME_SHA}; interfaces=lo; mock-only; red={RED}", flush=True)
    unittest.main()
