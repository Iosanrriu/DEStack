"""Trusted admission adapter for the offline, single-endpoint OpenCode fixture."""

from functools import partial
import json
from pathlib import Path
import sys
from time import monotonic
from uuid import uuid4

from controls.context_governance import (
    Blocked, ExecutionBudget, ModelWindow, Occupancy, Receipt, Run, coordinator_key,
)
from controls.execution_observability import assess_step


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "catalog/core/skills/execution-observability"))
from detectors import Observation, Observer, Violation


UNIT = 16_384
OUTPUT_RESERVE = 128
MODEL = "fixture/script"


class Boundary:
    def __init__(self, database, units, effective_input):
        self.key = coordinator_key()
        self.run = Run.create(database, self.key, "Offline native containment",
                              ["Verify delivery bytes and transport admission"], {"fixture": "Run probe"},
                              execution_budget=ExecutionBudget(units * UNIT, "0"),
                              require_observability=True)
        self.window = ModelWindow(MODEL, effective_input, effective_input + 4096, 4096, "fixture model window")
        self.observer = Observer()
        self.sessions = {}
        self._inventory()

    def configure(self, config):
        config["permissions"] = [
            {"action": "*", "resource": "*", "effect": "deny"},
            {"action": "read", "resource": "input.txt", "effect": "allow"},
            {"action": "edit", "resource": "delivery.txt", "effect": "allow"},
        ]
        config["policies"].extend({
            "action": action, "resource": "*", "effect": "deny",
        } for action in ("mcp.use", "skill.use", "websearch.use", "integration.connect", "experimental.server.pair"))
        config["formatter"] = False
        config["lsp"] = False
        return f"""
  await ctx.session.hook("context", e => {{
    e.options.maxTokens = {OUTPUT_RESERVE}
    for (const tool of Object.keys(e.tools))
      if (tool !== "read" && tool !== "write") delete e.tools[tool]
  }})
  await ctx.tool.hook("execute.before", e => {{
    if (e.tool !== "read" && e.tool !== "write") throw new Error("fixture tool unavailable")
  }})
  await ctx.session.hook("retry", e => {{ e.decision = {{retry: false}} }})
"""

    def _inventory(self, new_session=None):
        revision = len(self.sessions)
        observations = [{"kind": "inventory", "id": f"inventory/{revision}", "revision": revision,
                         "sessions": list(self.sessions), "complete": True}]
        if new_session:
            observations.append({"kind": "state", "id": f"state/{new_session}", "revision": 0,
                                 "session": new_session, "state": "created", "model": MODEL})
        self.run.ingest_accounting(self.key, observations)

    def register(self, sid, role, replace):
        if replace:
            self.run.checkpoint(self.key, self.sessions[replace])
        local, _ = self.run.open_session(self.key, role, lane="root" if role == "coordinator" else sid,
                                         replace=self.sessions[replace] if replace else None)
        self.run.reserve_session(self.key, local, {
            "kind": "authorization", "id": f"authorization/{sid}", "revision": 0,
            "session": sid, "assignment": f"fixture/{sid}", "model": MODEL, "max_usd": "0",
            "bound_type": "isolated_provider_ceiling", "bound_evidence": "fixture:no-provider-egress",
        })
        self.sessions[sid] = local
        self._inventory(sid)

    def _observe(self, sample, headroom):
        # Run serializes the callback in its ledger transaction.
        return assess_step(self.observer, sample, clock=lambda: int(monotonic()),
                           trusted_headroom=headroom)[1]

    def dispatch(self, sid, kind, wire, send):
        local = self.sessions.get(sid)
        if not local:
            self.run.observe_execution(self.key, partial(
                self._observe, Observation(at=0, violations=(Violation.SESSION,))))
            raise Blocked("unregistered native session")
        if kind != "primary":
            raise Blocked("only the primary fixture request is supported")

        def measure(payload, _):
            body = json.loads(payload)
            if (body.get("model") != "script" or body.get("max_completion_tokens") != OUTPUT_RESERVE
                    or len(payload) > UNIT - OUTPUT_RESERVE):
                raise Blocked("outside the verified fixture envelope")
            # The scripted peer defines prompt cost as wire bytes. Round up
            # conservatively; this is not a tokenizer for a real provider.
            return Occupancy(UNIT - OUTPUT_RESERVE, OUTPUT_RESERVE, "upper_bound", "fixture:byte-envelope")

        def transport(_wire, _attempt):
            nonlocal response
            response = send()
            return Receipt("completed")

        response = None
        self.run.dispatch(local, uuid4().hex, "task", wire, self.window, measure=measure, send=transport,
                          key=self.key, observe=partial(self._observe, Observation(at=0)))
        return response

    def status(self):
        return self.run.budget_status()

    def finish(self, sid):
        self.run.finish_session(self.key, self.sessions[sid])

    def record_interruption(self, sid):
        self.run.ingest_accounting(self.key, [{
            "kind": "state", "id": f"interrupted/{sid}", "revision": 1,
            "session": sid, "state": "interrupted", "model": MODEL,
        }])
