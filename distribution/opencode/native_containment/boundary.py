"""Trusted admission adapter for the offline, single-endpoint OpenCode fixture."""

from contextlib import ExitStack
from functools import partial
import json
from pathlib import Path
import sys
from threading import Lock
from time import monotonic
from uuid import uuid4

from controls.context_governance import (
    Blocked, ExecutionBudget, ModelWindow, Occupancy, Receipt, Run, coordinator_key,
)
from controls.execution_observability import assess_step
from distribution.opencode.native_containment.worktree import Admission


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "catalog/core/skills/execution-observability"))
from detectors import Observation, Observer, Violation


UNIT = 16_384
OUTPUT_RESERVE = 128
MODEL = "fixture/script"


class Boundary:
    def __init__(self, database, units, effective_input, *, key=None, unit=UNIT,
                 output_reserve=OUTPUT_RESERVE, attempts=None, admission=None, scratch=None):
        self.scratch = Path(scratch).resolve(strict=True) if scratch is not None else None
        if self.scratch is not None and (
            admission is not None or any((root / ".git").exists()
                                         for root in (self.scratch, *self.scratch.parents))
        ):
            raise Blocked("the legacy fixture requires a non-Git scratch directory")
        self.key = coordinator_key() if key is None else key
        self.run = Run.create(database, self.key, "Offline native containment",
                              ["Verify delivery bytes and transport admission"], {"fixture": "Run probe"},
                              execution_budget=ExecutionBudget(units * unit, "0", attempts=attempts),
                              require_observability=True)
        self.window = ModelWindow(MODEL, effective_input, effective_input + 4096, 4096, "fixture model window")
        self.unit = unit
        self.output_reserve = output_reserve
        self.observer = Observer()
        # The private runtime has one coordinator. Serialize its management
        # calls while the run ledger separately serializes wire admissions.
        self.lifecycle = Lock()
        self.admission = None if self.scratch is not None else admission or Admission()
        self.writable = {}
        if self.run.ingest_accounting(self.key, [])["inventory_revision"] is None:
            self.run.ingest_accounting(self.key, [{
                "kind": "inventory", "id": "inventory/0", "revision": 0, "sessions": [], "complete": True,
            }])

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
    e.options.maxTokens = {self.output_reserve}
    for (const tool of Object.keys(e.tools))
      if (tool !== "read" && tool !== "write") delete e.tools[tool]
  }})
  await ctx.tool.hook("execute.before", e => {{
    if (e.tool !== "read" && e.tool !== "write") throw new Error("fixture tool unavailable")
  }})
  await ctx.session.hook("retry", e => {{ e.decision = {{retry: false}} }})
"""

    @property
    def sessions(self):
        accounts = self.run.ingest_accounting(self.key, [])["sessions"]
        return {sid: sid.removeprefix("ses_") for sid, row in accounts.items()
                if row["assignment"] == f"fixture/{sid}" and row["state"] is not None}

    def open(self, request, directory, role, *, lane, replace=None, window=None,
             assignment=None, previous_writer=None):
        """Recover a stable native root and optional seed before allowing any send."""
        if window is not None and replace is not None:
            raise Blocked("explicit model pins are supported for fresh fixture roots only")
        if self.admission is None and (assignment is not None or previous_writer is not None):
            raise Blocked("managed launch requires worktree admission")
        if self.scratch is not None and (
            Path(directory).resolve() != self.scratch or (self.scratch / ".git").exists()
        ):
            raise Blocked("legacy fixture launch must stay in its non-Git scratch directory")
        if self.admission is not None and replace is not None:
            raise Blocked("managed writer replacement requires explicit worktree transfer")
        with self.lifecycle, ExitStack() as grant:
            source = self.sessions.get(replace)
            if replace is not None:
                if source is None:
                    raise Blocked("unregistered native session")
                if self.run.latest_checkpoint(source) is None:
                    self.run.checkpoint(self.key, source)
            local, handoff = self.run.open_session(self.key, role, lane=lane, replace=source)
            sid = "ses_" + local
            if self.admission is not None:
                root = grant.enter_context(
                    self.admission.launch(directory, assignment, sid, previous=previous_writer)
                )
                directory = str(root)
            path = f"/api/session/{sid}"
            expected = {"id": sid, "title": "native fixture", "location": {"directory": directory},
                        "metadata": {"destackSession": local}}
            if window is not None:
                provider, model = window.model.split("/", 1)
                expected["model"] = {"providerID": provider, "id": model, "variant": window.variant}
            registered = sid in self.sessions
            if not registered and replace is not None:
                self._archive(request, replace)
            native = request(path) if registered else request("/api/session", expected)
            if (any(native.get(field) != value for field, value in expected.items())
                    or native.get("parentID") is not None or native.get("fork") is not None
                    or native["time"].get("archived") is not None):
                raise Blocked("native session differs from the authorized fresh root")
            if registered and window is None:
                return sid

            inbox = []
            if handoff is not None:
                seed = {"id": "msg_" + local, "text": self.run.handoff_text(handoff),
                        "resume": False, "delivery": "queue"}
                item = request(path + "/synthetic", seed)
                if (item.get("id"), item.get("sessionID"), item.get("type"), item.get("delivery"),
                        item.get("payload", {}).get("text")) != (seed["id"], sid, "synthetic", "queue", seed["text"]):
                    raise Blocked("native seed differs from the durable checkpoint")
                inbox.append(item)
            if not registered and (request(path + "/context") or request(path + "/inbox") != inbox):
                raise Blocked("fresh native session has unexpected context or input")

            model_id = window.model if window else MODEL
            self.run.reserve_session(self.key, local, {
                "kind": "authorization", "id": f"authorization/{sid}", "revision": 0,
                "session": sid, "assignment": f"fixture/{sid}", "model": model_id, "max_usd": "0",
                "bound_type": "isolated_provider_ceiling", "bound_evidence": "fixture:no-provider-egress",
            }, window=window)
            if registered:
                return sid
            # Record the reservation's native state and inventory together.
            # An interrupted reservation can be replayed before either is visible.
            prior = self.run.ingest_accounting(self.key, [])
            revision = prior["inventory_revision"] + 1
            self.run.ingest_accounting(self.key, [
                {"kind": "inventory", "id": f"inventory/{revision}", "revision": revision,
                 "sessions": sorted(prior["sessions"]), "complete": True},
                {"kind": "state", "id": f"state/{sid}", "revision": 0, "session": sid,
                 "state": "created", "model": model_id},
            ])
            if self.admission is not None:
                self.writable[sid] = directory
            return sid

    @staticmethod
    def _archive(request, sid):
        path = f"/api/session/{sid}"
        request(path, {"archived": True}, method="PATCH")
        session = request(path)
        if session.get("id") != sid or session["time"].get("archived") is None:
            raise Blocked("OpenCode did not confirm archive")

    def _observe(self, sample, headroom):
        # Run serializes the callback in its ledger transaction.
        return assess_step(self.observer, sample, clock=lambda: int(monotonic()),
                           trusted_headroom=headroom)[1]

    def dispatch(self, sid, kind, wire, send, *, window=None):
        local = self.sessions.get(sid)
        if not local:
            self.run.observe_execution(self.key, partial(
                self._observe, Observation(at=0, violations=(Violation.SESSION,))))
            raise Blocked("unregistered native session")
        if kind != "primary":
            raise Blocked("only the primary fixture request is supported")
        if self.admission is not None:
            directory = self.writable.get(sid)
            if directory is None:
                raise Blocked("native session has no active managed launch")
            self.admission.require_writer(directory, sid)
        window = self.window if window is None else window

        def measure(payload, _):
            body = json.loads(payload)
            if (body.get("model") != window.model.split("/", 1)[1]
                    or body.get("max_completion_tokens") != self.output_reserve
                    or len(payload) > UNIT - OUTPUT_RESERVE):
                raise Blocked("outside the verified fixture envelope")
            # Synthetic occupancy for the bounded envelope, not provider tokenization.
            return Occupancy(self.unit - self.output_reserve, self.output_reserve,
                             "upper_bound", "fixture:byte-envelope")

        def transport(_wire, _attempt):
            nonlocal response
            response = send()
            return Receipt("completed")

        response = None
        self.run.dispatch(local, uuid4().hex, "task", wire, window, measure=measure, send=transport,
                          key=self.key, observe=partial(self._observe, Observation(at=0)))
        return response

    def status(self):
        return self.run.budget_status()

    def finish(self, request, sid):
        with self.lifecycle:
            self.run.finish_session(self.key, self.sessions[sid])
            self._archive(request, sid)

    def record_interruption(self, sid):
        model = self.run.ingest_accounting(self.key, [])["sessions"][sid]["model"]
        self.run.ingest_accounting(self.key, [{
            "kind": "state", "id": f"interrupted/{sid}", "revision": 1,
            "session": sid, "state": "interrupted", "model": model,
        }])
