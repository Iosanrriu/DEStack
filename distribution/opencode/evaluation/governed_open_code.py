"""Deterministic OpenCode V2 acceptance, restricted to a networkless container."""

from contextlib import suppress
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import unittest
from uuid import uuid4

from controls.context_governance import (
    Blocked, ExecutionBudget, ModelWindow, Occupancy, Policy, Receipt, Run, coordinator_key,
)
from controls.opencode_governance import OpenCodeAPI, OpenCodeGovernance


BINARY = Path("/opt/opencode")
BINARY_SHA = "e92f7128630d206bd32ae5a8e9adfed106b1c97082ffdc591e742ae6a396d34f"
CAP = 128
PREVIOUS_HISTORY = "old-session-only canary"
ARTIFACT = b"artifact bytes remain local"


def eventually(get):
    deadline = monotonic() + 20
    while monotonic() < deadline:
        result = get()
        if result:
            return result
        sleep(0.05)
    raise AssertionError("expected native state did not arrive")


def completion(tool_path=None):
    choices = [({"role": "assistant", "content": "fixture completed"}, None), ({}, "stop")]
    if tool_path is not None:
        call = {"index": 0, "id": "call_fixture_read", "type": "function",
                "function": {"name": "read", "arguments": json.dumps({"path": str(tool_path)})}}
        choices = [({"role": "assistant", "tool_calls": [call]}, None), ({}, "tool_calls")]
    common = {"id": "chatcmpl-fixture", "object": "chat.completion.chunk", "created": 1, "model": "script"}
    return "".join(
        f"data: {json.dumps({**common, 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]})}\n\n"
        for delta, finish in choices
    ).encode() + b"data: [DONE]\n\n"


class NativeAcceptance(unittest.TestCase):
    def test_governed_native_http_and_fresh_pickup(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        root.chmod(0o711)
        project = root / "project"
        project.mkdir()
        source = project / "fixture.txt"
        source.write_text("fixture read canary")
        home = root / "home"
        home.mkdir()
        os.chown(home, 65534, 65534)
        password, provider_key = token_urlsafe(32), token_urlsafe(32)
        api = OpenCodeAPI(18943, project, password)
        operator = coordinator_key()
        database = root / "run.sqlite"
        run = Run.create(database, operator, "Verify native handoff", ["Check fixture"], {"read": "Check canary"},
                         Policy(proactive=1), budget=ExecutionBudget(attempts=4), native_scope=api.scope)
        window = ModelWindow("script", 500_000, 510_000, 10_000, "fixture configuration")
        arrivals, sends, denials, errors = [], [], [], []

        def measure(wire, _):
            # This endpoint is itself the fixture. Its input units are defined as
            # serialized bytes and do not represent a provider tokenizer.
            return Occupancy(len(wire), json.loads(wire)["max_completion_tokens"], "exact", "fixture byte units")

        def send(wire, attempt):
            sends.append((wire, attempt))
            return Receipt("completed")

        bridge = OpenCodeGovernance(run, api, window, measure=measure, send=send)

        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                if self.headers.get("Authorization") != f"Bearer {provider_key}":
                    self.send_error(403)
                    return
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 200_000:
                    self.send_error(413)
                    return
                wire = self.rfile.read(size)
                identity = self.headers.get("x-fixture-session")
                kind = self.headers.get("x-fixture-kind")
                arrivals.append((identity, kind))
                try:
                    bridge.dispatch(identity, uuid4().hex, kind, self.path, wire)
                except Blocked as error:
                    body = json.loads(wire)
                    denials.append((str(error), sorted(body), {key: body[key] for key in
                                    ("model", "max_tokens", "max_completion_tokens", "n") if key in body}))
                    self.send_error(400, "fixture admission refused")
                    return
                except Exception as error:
                    errors.append(repr(error))
                    self.send_error(500)
                    return
                payload = completion(source if len(sends) == 1 else None)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        provider = ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
        self.addCleanup(provider.server_close)
        Thread(target=provider.serve_forever, daemon=True).start()
        self.addCleanup(provider.shutdown)
        config = {
            "model": "fixture/script", "plugins": ["./plugin"], "warming": False, "formatter": False, "lsp": False,
            "policies": [
                {"action": "provider.use", "resource": "*", "effect": "deny"},
                {"action": "provider.use", "resource": "fixture", "effect": "allow"},
            ],
            "permissions": [
                {"action": "*", "resource": "*", "effect": "deny"},
                {"action": "read", "resource": "fixture.txt", "effect": "allow"},
            ],
            "providers": {"fixture": {
                "package": "@opencode/ai/providers/openai-compatible", "env": ["FIXTURE_KEY"],
                "settings": {"baseURL": f"http://127.0.0.1:{provider.server_port}/v1", "transport": "http"},
                "models": {"script": {"name": "script", "capabilities": {"tools": True},
                                      "limit": {"context": 510_000, "input": 500_000, "output": 10_000}}},
            }},
        }
        (project / "opencode.json").write_text(json.dumps(config))
        (project / "plugin").mkdir()
        (project / "plugin/index.js").write_text(f"""
export default {{id: "offline-governance-fixture", async setup(ctx) {{
  await ctx.session.hook("context", e => {{
    e.options.maxTokens = {CAP}
    for (const name of Object.keys(e.tools)) if (name !== "read") delete e.tools[name]
  }})
  await ctx.session.hook("http.request", e => {{
    e.request.headers.set("x-fixture-session", e.sessionID)
    e.request.headers.set("x-fixture-kind", e.kind)
  }})
  await ctx.session.hook("retry", e => {{ e.decision = {{retry: false}} }})
  await ctx.session.hook("title", e => {{ e.result = "fixture" }})
}}}}
""")
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "FIXTURE_KEY": provider_key,
               "OPENCODE_SERVER_PASSWORD": password, "OPENCODE_DISABLE_AUTOUPDATE": "1",
               "OPENCODE_DISABLE_MODELS_FETCH": "1"}
        log = self.enterContext((root / "server.log").open("w+"))
        child = subprocess.Popen([str(BINARY), "serve", "--hostname", "127.0.0.1", "--port", str(api.port)],
                                 stdout=log, stderr=log, cwd=project, env=env, user=65534, group=65534, extra_groups=[])

        def stop():
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)

        self.addCleanup(stop)

        def readiness():
            if child.poll() is not None:
                log.seek(0)
                self.fail(log.read(2000))
            with suppress(OSError):
                return self.server_info(api)

        self.assertEqual(eventually(readiness)["version"], "2.6.7")
        def fixture_models():
            return [item for item in api.request("GET", "/api/model") if item["id"] == "script"]

        model, = eventually(fixture_models)
        self.assertEqual(model["limit"], {"context": 510_000, "input": 500_000, "output": 10_000})
        with self.assertRaises(PermissionError):
            bridge.open(coordinator_key(), "coordinator")
        self.assertEqual(self.unauthenticated_post(api, "/api/session"), 401)
        self.assertEqual(api.request("GET", "/api/session"), [])
        old = bridge.open(operator, "coordinator")
        self.assertEqual(self.unauthenticated_post(api, f"/api/session/{old}/fork"), 401)
        self.assertEqual([item["id"] for item in api.request("GET", "/api/session")], [old])
        local = old.removeprefix("ses_")
        self.assertEqual(self.turn(api, old, PREVIOUS_HISTORY * 100, bridge=bridge, key=operator), "succeeded",
                         (arrivals, denials, errors))
        self.assertEqual(arrivals, [(old, "primary")] * 2)
        self.assertIn(b"fixture read canary", sends[1][0])
        self.assertEqual(run.latest_checkpoint(local)["reason"], "proactive")
        self.assertEqual(run.latest_checkpoint(local)["allocation"]["measurement"]["reserve"], CAP)
        run.claim(local, "read")
        artifact = run.record_artifact(ARTIFACT)
        run.complete(local, "read", artifact, verification="native fixture read")

        patch = api.request

        def lose_response(method, path, body=None):
            data = patch(method, path, body)
            if method == "POST" and path.endswith("/synthetic"):
                raise ConnectionError("fixture lost the accepted seed response")
            return data

        api.request = lose_response
        try:
            with self.assertRaises(ConnectionError):
                bridge.open(operator, "coordinator", replace=old)
        finally:
            api.request = patch
        bridge = OpenCodeGovernance(Run(database), api, window, measure=measure, send=send)
        new = bridge.open(operator, "coordinator", replace=old)
        self.assertEqual(bridge.open(operator, "coordinator", replace=old), new)
        self.assertEqual(arrivals, [(old, "primary")] * 2, "session rotation must not start inference")
        self.assertEqual(api.request("GET", f"/api/session/{new}/context"), [])
        self.assertEqual(len(api.request("GET", f"/api/session/{new}/inbox")), 1)
        outcome = self.turn(api, new, "Verify pickup", bridge=bridge, key=operator)
        self.assertEqual(outcome, "succeeded",
                         (arrivals, denials, errors, [item.get("error", {}).get("type") for item in
                                                     api.request("GET", f"/api/session/{new}/context")]))
        fresh = sends[2][0]
        self.assertTrue(artifact.encode() in fresh, "first fresh request must include the evidence reference")
        for wire, _ in sends[2:]:
            self.assertFalse(PREVIOUS_HISTORY.encode() in wire, "old history crossed the session boundary")
            self.assertFalse(ARTIFACT in wire, "raw artifact crossed the session boundary")
        self.assertEqual({json.loads(wire)["max_completion_tokens"] for wire, _ in sends}, {CAP})
        self.assertEqual(self.turn(api, new, "Exhausted"), "failed", errors)
        with self.assertRaisesRegex(RuntimeError, r"HTTP 50[23]"):
            api.request("POST", f"/api/session/{new}/generate", {"prompt": "Rejected transient generation"})
        self.assertEqual(arrivals[-1], (new, "generate"))
        bridge.finish(operator, new)
        self.assertTrue(api.request("GET", f"/api/session/{new}")["time"]["archived"])
        self.assertEqual(self.turn(api, new, "Terminal"), "failed", errors)
        unbound = "ses_" + uuid4().hex
        api.request("POST", "/api/session", {"id": unbound, "title": "operator-only bypass fixture"})
        self.assertEqual(self.turn(api, unbound, "Unbound"), "failed", errors)
        self.assertEqual(arrivals[-1], (unbound, "primary"))
        self.assertEqual(len(arrivals), 8)
        self.assertEqual(len(sends), 4)
        self.assertEqual(run.execution_accounting()["attempts"], 4)
        self.assertEqual(run.consumption()["attempts_without_usage"], 4)
        self.assertEqual([entry[0] for entry in denials],
                         ["execution budget exhausted: attempts", "unsupported OpenCode request kind or HTTP route",
                          "session is unknown, at its hard limit, or terminal",
                          "session is unknown, at its hard limit, or terminal"])
        self.assertEqual(errors, [])
        print("Native: 7 primary and 1 transient loopback arrivals; 4 admitted mock sends; cap 128 on each send; "
              "one seed after recovery; no provider usage claims.")

    @staticmethod
    def unauthenticated_post(api, path):
        connection = HTTPConnection("127.0.0.1", api.port, timeout=5)
        try:
            connection.request("POST", path, b"{}", {"Content-Type": "application/json"})
            return connection.getresponse().status
        finally:
            connection.close()

    @staticmethod
    def server_info(api):
        connection = HTTPConnection("127.0.0.1", api.port, timeout=5)
        try:
            connection.request("GET", "/api/info", headers=api.headers)
            response = connection.getresponse()
            if response.status == 200:
                return json.loads(response.read())
        finally:
            connection.close()

    @staticmethod
    def turn(api, session, text, *, bridge=None, key=None):
        path = f"/api/session/{session}"
        if bridge is None:
            prompt = api.request("POST", path + "/prompt", {"text": text, "delivery": "queue"})
        else:
            prompt = bridge.prompt(key, session, "msg_" + uuid4().hex, text)

        def idle():
            messages = api.request("GET", path + "/message")
            if messages and messages[0]["type"] == "idle" and any(m["id"] == prompt["id"] for m in messages):
                return messages[0]

        return eventually(idle)["outcome"]


if __name__ == "__main__":
    if os.getuid() != 0 or set(os.listdir("/sys/class/net")) != {"lo"}:
        raise SystemExit("run only inside a root-owned, networkless container")
    if sha256(BINARY.read_bytes()).hexdigest() != BINARY_SHA:
        raise SystemExit("unexpected OpenCode binary")
    unittest.main()
