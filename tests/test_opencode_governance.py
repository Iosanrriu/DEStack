import json
import tempfile
import unittest
from pathlib import Path

from controls.context_governance import Blocked, ExecutionBudget, ModelWindow, Occupancy, Receipt, Run, coordinator_key
from controls.opencode_governance import OpenCodeGovernance


class SessionAPI:
    scope = "private-loopback-fixture"
    directory = "/fixture"

    def __init__(self):
        self.sessions = {}
        self.inbox = {}
        self.calls = []
        self.lose = None

    def request(self, method, path, body=None):
        self.calls.append((method, path))
        if path == "/api/session":
            identifier = body["id"]
            result = self.sessions.setdefault(identifier, {**body, "time": {}})
        else:
            identifier = path.split("/")[3]
            if path.endswith("/synthetic"):
                result = self.inbox.setdefault(body["id"], {
                    "id": body["id"], "sessionID": identifier, "type": "synthetic", "delivery": body["delivery"],
                    "payload": {"text": body["text"]},
                })
                if body["resume"] is not False:
                    raise AssertionError("seed cannot start inference")
            elif path.endswith("/context"):
                result = []
            elif path.endswith("/inbox"):
                result = [item for item in self.inbox.values() if item["sessionID"] == identifier]
            elif method == "PATCH":
                self.sessions[identifier]["time"]["archived"] = 123
                result = self.sessions[identifier]
            else:
                result = self.sessions[identifier]
        if self.lose == method + " " + path:
            self.lose = None
            raise ConnectionError("response lost after application")
        return result


class NativeGovernanceTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "run.sqlite"
        self.key = coordinator_key()
        self.api = SessionAPI()
        self.run = Run.create(self.path, self.key, "Deliver", ["Verify"], {"first": "Do first", "last": "Do last"},
                              native_scope=self.api.scope, budget=ExecutionBudget(attempts=3))
        self.window = ModelWindow("script", 1000, 1200, 200, "fixture")
        self.sends = []
        self.adapter = self.reopen()

    def reopen(self):
        return OpenCodeGovernance(Run(self.path), self.api, self.window, measure=self.measure, send=self.send)

    def measure(self, wire, window):
        return Occupancy(200, json.loads(wire)["max_completion_tokens"], "exact", "fixture")

    def send(self, wire, attempt):
        self.sends.append((wire, attempt))
        return Receipt("completed")

    def dispatch(self, native, attempt, *, kind="primary", path="/v1/chat/completions", wire=None):
        if wire is None:
            wire = (b'{"model":"script","messages":[{"role":"user","content":"old raw conversation"}],'
                    b'"max_completion_tokens":10}')
        return self.adapter.dispatch(native, attempt, kind, path, wire)

    def test_proactive_rotation_seeds_evidence_only_and_blocks_retired_or_terminal_sends(self):
        old = self.adapter.open(self.key, "coordinator")
        local_id = old.removeprefix("ses_")
        self.run.claim(local_id, "first")
        artifact = self.run.record_artifact(b"private artifact content")
        self.run.complete(local_id, "first", artifact, verification="test:ok")
        self.dispatch(old, "proactive")
        self.assertEqual(self.run.latest_checkpoint(local_id)["reason"], "proactive")
        new = self.adapter.open(self.key, "coordinator", replace=old)
        self.assertNotEqual(new, old)
        self.assertNotIn("parentID", self.api.sessions[new])
        item, = self.api.inbox.values()
        seed = json.loads(item["payload"]["text"])
        self.assertEqual(seed["completed"]["first"], {"artifact": artifact, "verification": "test:ok"})
        self.assertEqual(seed["next_action"], "Do last")
        self.assertEqual(self.run.checkpoint_at(seed["checkpoint"])["completed"], seed["completed"])
        self.assertNotIn("private artifact content", item["payload"]["text"])
        self.assertNotIn("old raw conversation", item["payload"]["text"])
        self.assertNotIn("allocation", seed)
        self.assertIn("archived", self.api.sessions[old]["time"])
        with self.assertRaises(Blocked):
            self.dispatch(old, "retired")
        self.dispatch(new, "continued")
        self.adapter.finish(self.key, new)
        with self.assertRaises(Blocked):
            self.dispatch(new, "terminal")
        with self.assertRaises(Blocked):
            self.adapter.prompt(self.key, new, "msg_fixture", "after finish")
        self.assertEqual([attempt for _, attempt in self.sends], ["proactive", "continued"])

    def test_unauthorized_or_unmeasured_routes_have_no_side_effect(self):
        with self.assertRaises(PermissionError):
            self.adapter.open(coordinator_key(), "coordinator")
        self.assertEqual(self.api.calls, [])
        native = self.adapter.open(self.key, "coordinator")
        for options in (
            {"kind": "compaction"}, {"kind": "title"}, {"kind": "generate"}, {"kind": "warming"},
            {"path": "/v1/responses"}, {"wire": b'{"model":"script"}'},
            {"wire": b'{"model":"wrong","messages":[],"max_completion_tokens":10}'},
            {"wire": b'{"model":"script","messages":[],"max_completion_tokens":10,"max_completion_tokens":20}'},
            {"wire": b'{"model":"script","messages":[],"max_tokens":10,"max_completion_tokens":200}'},
        ):
            with self.subTest(options=options), self.assertRaises(Blocked):
                self.dispatch(native, "blocked", **options)
        with self.assertRaises(Blocked):
            self.dispatch("ses_" + "f" * 32, "unregistered")
        with self.assertRaises(Blocked):
            self.run.dispatch(native.removeprefix("ses_"), "unbound", "task", b"bytes", self.window,
                              measure=self.measure, send=self.send)
        self.assertEqual(self.sends, [])
        self.assertEqual(self.run.execution_accounting()["attempts"], 0)

    def test_historical_compaction_allowance_cannot_stand_in_for_wire_cap(self):
        native = self.adapter.open(self.key, "coordinator")
        self.adapter = OpenCodeGovernance(self.run, self.api, self.window, send=self.send,
                                         measure=lambda *_: Occupancy(200, 75_000, "exact", "wrong reserve"))
        with self.assertRaises(Blocked):
            self.dispatch(native, "wrong-reserve")
        self.assertEqual(self.sends, [])

    def test_recovery_after_create_and_seed_responses_are_lost(self):
        old = self.adapter.open(self.key, "coordinator")
        self.dispatch(old, "initial")
        self.api.lose = "POST /api/session"
        with self.assertRaises(ConnectionError):
            self.adapter.open(self.key, "coordinator", replace=old)
        new, = set(self.api.sessions) - {old}
        with self.assertRaises(Blocked):
            self.dispatch(new, "not-provisioned")
        self.api.lose = f"POST /api/session/{new}/synthetic"
        with self.assertRaises(ConnectionError):
            self.reopen().open(self.key, "coordinator", replace=old)
        self.assertEqual(len(self.api.inbox), 1)
        self.assertEqual(self.reopen().open(self.key, "coordinator", replace=old), new)
        self.assertEqual(self.reopen().open(self.key, "coordinator", replace=old), new)
        self.assertEqual(len(self.api.sessions), 2)
        self.assertEqual(len(self.api.inbox), 1)
        self.dispatch(new, "after-restart")
        self.assertEqual(len(self.sends), 2)
