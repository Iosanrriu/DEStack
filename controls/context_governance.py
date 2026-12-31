"""Local dispatch and recovery boundary. Only trusted host code holds the transport."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
from time import time_ns
from uuid import uuid4


COUNTERS = ("input", "cache_read", "cache_write", "output", "reasoning")
ROLES = ("worker", "coordinator")
CHECKPOINT_BYTES = 32_768


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def natural(value):
    return type(value) is int and 0 <= value < 2**63


def text(value):
    return isinstance(value, str) and bool(value.strip())


def now_ms():
    return time_ns() // 1_000_000


@dataclass(frozen=True)
class Policy:
    worker: int = 15
    coordinator: int = 25
    ceiling: int = 300_000
    proactive: int = 80
    result_bytes: int = 2048

    def __post_init__(self):
        require(all(type(pct) is int and 1 <= pct <= 100
                    for pct in (self.worker, self.coordinator, self.proactive)), "invalid percentage")
        require(type(self.ceiling) is int and 1 <= self.ceiling <= 300_000, "invalid ceiling")
        require(type(self.result_bytes) is int and 512 <= self.result_bytes <= 8192, "invalid result limit")

    def limits(self, role, effective_input):
        require(role in ROLES and natural(effective_input) and effective_input > 0, "invalid role or capacity")
        hard = min(self.ceiling, effective_input * getattr(self, role) // 100)
        require(hard > 0, "assigned budget is zero")
        return (hard * self.proactive + 99) // 100, hard


@dataclass(frozen=True)
class ExecutionBudget:
    """Run-wide ceilings. An unset dimension is reported but has no ceiling."""
    prompt_tokens: int | None = None
    attempts: int | None = None
    duration_ms: int | None = None
    spend_microusd: int | None = None

    def __post_init__(self):
        require(all(value is None or natural(value) for value in asdict(self).values()),
                "budget ceilings must be nonnegative integers or unset")


@dataclass(frozen=True)
class ModelWindow:
    model: str
    effective_input: int
    combined: int
    output: int
    evidence: str

    def __post_init__(self):
        require(text(self.model) and text(self.evidence), "model capacity needs a verification reference")
        require(all(natural(n) and n > 0 for n in (self.effective_input, self.combined, self.output))
                and max(self.effective_input, self.output) <= self.combined, "invalid model window")


@dataclass(frozen=True)
class Occupancy:
    # The prompt count includes cached input, all messages, tools, instructions,
    # and framing. Reserve is the enforced generation cap on this same request.
    prompt: int
    reserve: int
    method: str
    evidence: str
    spend_limit_microusd: int | None = None

    def __post_init__(self):
        require(natural(self.prompt) and natural(self.reserve) and self.reserve > 0
                and self.method in ("exact", "upper_bound") and text(self.evidence),
                "need a verified full request measurement and generation cap")
        require(self.spend_limit_microusd is None or natural(self.spend_limit_microusd), "invalid spend bound")


@dataclass(frozen=True)
class Receipt:
    # Counters are disjoint on input; reasoning and output retain provider semantics.
    outcome: str
    usage: dict | None = None
    spend_microusd: int | None = None

    def __post_init__(self):
        require(self.outcome in ("completed", "rejected", "aborted", "unknown"), "invalid outcome")
        require(self.usage is None or set(self.usage) == set(COUNTERS)
                and all(natural(n) for n in self.usage.values()), "invalid usage counters")
        require(self.spend_microusd is None or natural(self.spend_microusd), "invalid measured spend")


class Blocked(RuntimeError):
    """The request did not reach the transport."""


class Run:
    """One run per SQLite file; permission and counting adapters run in the trusted host.

    `dispatch` takes final immutable bytes, a trusted `measure(bytes, window)`
    and a single-attempt `send(bytes, attempt_id) -> Receipt`. The sender may
    wrap a response to its caller, but sends only these bytes and never retries.
    """

    def __init__(self, database):
        self.database = Path(database)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.database, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    @classmethod
    def create(cls, database, key, objective, acceptance, tasks, policy=Policy(), *, budget=ExecutionBudget(),
               native_scope=None):
        require(isinstance(key, str) and len(key) >= 32, "use a host-owned random coordinator key")
        require(text(objective) and isinstance(acceptance, list) and acceptance
                and all(map(text, acceptance)), "provide objective and acceptance criteria")
        require(isinstance(tasks, dict) and tasks and all(text(k) and text(v) for k, v in tasks.items()),
                "map stable task IDs to executable actions")
        plan = {"objective": objective, "acceptance": acceptance, "tasks": tasks}
        require(len(encode(plan).encode()) <= 8192, "keep the plan concise")
        require(isinstance(budget, ExecutionBudget), "invalid execution budget")
        require(native_scope is None or text(native_scope), "invalid native runtime scope")
        settings = asdict(policy)
        if native_scope is not None:
            settings["native_scope"] = native_scope
        if budget != ExecutionBudget():
            settings["execution_budget"] = asdict(budget)
        run = cls(database)
        # Each DDL is transactional, including when initial setup is interrupted.
        with run.transaction() as db:
            for statement in (
                "CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK (id=1), key, body, policy, notes)",
                "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, role, status, parent UNIQUE, handoff)",
                "CREATE TABLE IF NOT EXISTS work (id TEXT PRIMARY KEY, action, status, owner, evidence)",
                "CREATE TABLE IF NOT EXISTS blobs (sha TEXT PRIMARY KEY, data BLOB NOT NULL)",
                """CREATE TABLE IF NOT EXISTS tool_results (
                    session, id, name, arguments, sha, raw_bytes, visible_bytes, result, PRIMARY KEY(session,id)
                )""",
                "CREATE INDEX IF NOT EXISTS tool_repeat ON tool_results(session,sha,name,arguments)",
                """CREATE TABLE IF NOT EXISTS attempts (
                    id TEXT PRIMARY KEY, session, request_sha, kind, retry_of UNIQUE, occupancy, status, usage, reason
                )""",
                "CREATE INDEX IF NOT EXISTS session_attempt ON attempts(session,status)",
                "CREATE TABLE IF NOT EXISTS events (sequence INTEGER PRIMARY KEY, kind, session, detail)",
                """CREATE TABLE IF NOT EXISTS checkpoints (
                    sequence INTEGER PRIMARY KEY, session, body
                )""",
            ):
                db.execute(statement)
            prior = db.execute("SELECT key,body,policy FROM plan").fetchone()
            identity = (digest(key.encode()), encode(plan))
            if prior:
                previous = json.loads(prior["policy"])
                previous.pop("started_at_ms", None)
                require(tuple(prior)[:2] == identity and previous == settings,
                        "this run already has a different identity, plan or policy")
            else:
                if budget.duration_ms is not None:
                    settings["started_at_ms"] = now_ms()
                db.execute("INSERT INTO plan VALUES (1,?,?,?,?)",
                           (*identity, encode(settings), '{"decisions":[],"unresolved":[]}'))
                db.executemany("INSERT INTO work VALUES (?,?,'pending',NULL,NULL)", sorted(tasks.items()))
        return run

    @staticmethod
    def _event(db, kind, session, detail=None):
        db.execute("INSERT INTO events(kind,session,detail) VALUES (?,?,?)", (kind, session, encode(detail)))

    def _authorize(self, db, key, operation, session):
        expected = db.execute("SELECT key FROM plan").fetchone()[0]
        if isinstance(key, str) and hmac.compare_digest(digest(key.encode()), expected):
            return
        self._event(db, "unauthorized", session, operation)
        db.commit()
        raise PermissionError(operation)

    def _active(self, db, session):
        row = db.execute("SELECT * FROM sessions WHERE id=?", (session,)).fetchone()
        if row is not None and row["status"] == "active":
            return row
        self._event(db, "unregistered_session" if row is None else "inactive_session", session)
        db.commit()
        raise Blocked("session is unknown, at its hard limit, or terminal")

    @staticmethod
    def _idle(db, session):
        if db.execute("SELECT 1 FROM attempts WHERE session=? AND status='in_flight'", (session,)).fetchone():
            raise Blocked("reconcile the in-flight attempt before continuing")

    @staticmethod
    def _check_binding(settings, binding):
        if settings.get("native_scope") != binding:
            raise Blocked("session must use the run's pinned execution route")

    def open_session(self, key, role, *, lane="root", replace=None, binding=None):
        """Create an isolated local identity, or return the existing creation on retry."""
        require(role in ROLES and text(lane) and len(lane) <= 100, "invalid session role or lane")
        require(replace is not None or (role == "coordinator") == (lane == "root"), "invalid root lane")
        with self.transaction() as db:
            self._authorize(db, key, "open_session", replace)
            settings = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            self._check_binding(settings, binding)
            parent = replace or f"{role}:{lane}"
            existing = db.execute("SELECT id,role,handoff FROM sessions WHERE parent=?", (parent,)).fetchone()
            if existing:
                require(existing["role"] == role, "cannot change role on pickup")
                return existing["id"], json.loads(existing["handoff"])
            handoff = None
            if replace:
                old = db.execute("SELECT role,status FROM sessions WHERE id=?", (replace,)).fetchone()
                require(old and old["role"] == role and old["status"] in ("active", "limited"),
                        "replacement needs an eligible session of the same role")
                self._idle(db, replace)
                row = db.execute("SELECT body FROM checkpoints WHERE session=? ORDER BY sequence DESC LIMIT 1",
                                 (replace,)).fetchone()
                require(row is not None, "persist a checkpoint first")
                prior = json.loads(row["body"])
                handoff = self._checkpoint(db, replace, "pickup", prior["allocation"])
                db.execute("UPDATE sessions SET status='retired' WHERE id=?", (replace,))
            session = uuid4().hex
            status = "provisioning" if binding is not None else "active"
            db.execute("INSERT INTO sessions VALUES (?,?,?,?,?)", (session, role, status, parent, encode(handoff)))
            self._event(db, "session_opened", session, {"role": role, "parent": parent})
            return session, handoff

    def native_session(self, key, session, binding, *, activate=False):
        """A new bound identity remains inert until the coordinator verifies its native seed."""
        with self.transaction() as db:
            self._authorize(db, key, "native_session", session)
            settings = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            require(text(binding), "missing native runtime scope")
            self._check_binding(settings, binding)
            row = db.execute("SELECT status FROM sessions WHERE id=?", (session,)).fetchone()
            if not row or row["status"] not in ("provisioning", "active"):
                raise Blocked("native session is not eligible for provisioning")
            if activate and row["status"] == "provisioning":
                db.execute("UPDATE sessions SET status='active' WHERE id=?", (session,))
                self._event(db, "native_session_ready", session)
                return "active"
            return row["status"]

    def finish_session(self, key, session, *, binding=None):
        with self.transaction() as db:
            self._authorize(db, key, "finish_session", session)
            settings = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            self._check_binding(settings, binding)
            row = db.execute("SELECT status FROM sessions WHERE id=?", (session,)).fetchone()
            if row and row["status"] == "completed":
                return
            self._active(db, session)
            self._idle(db, session)
            require(not db.execute("SELECT 1 FROM work WHERE owner=? AND status='running'", (session,)).fetchone(),
                    "resolve running work before completing the session")
            db.execute("UPDATE sessions SET status='completed' WHERE id=?", (session,))
            self._event(db, "session_completed", session)

    def claim(self, session, task):
        with self.transaction() as db:
            self._active(db, session)
            row = db.execute("SELECT * FROM work WHERE id=?", (task,)).fetchone()
            require(row is not None, "unknown task")
            if row["status"] != "pending":
                return None
            db.execute("UPDATE work SET owner=?,status='running' WHERE id=?", (session, task))
            self._event(db, "task_claimed", session, task)
            return row["action"]

    def complete(self, session, task, artifact, *, coordinator_key=None, verification):
        """Persist an independently checkable work receipt; coordinator may reconcile a retired owner."""
        require(text(verification) and len(verification.encode()) <= 256, "provide a short verification reference")
        with self.transaction() as db:
            if coordinator_key is None:
                self._active(db, session)
            else:
                self._authorize(db, coordinator_key, "reconcile_task", session)
            row = db.execute("SELECT owner,status,evidence FROM work WHERE id=?", (task,)).fetchone()
            require(row and row["owner"] == session, "task belongs to a different session")
            require(text(artifact) and len(artifact) == 64
                    and db.execute("SELECT 1 FROM blobs WHERE sha=?", (artifact,)).fetchone(),
                    "record the artifact or verification output before completing")
            evidence = encode({"artifact": artifact, "verification": verification})
            if row["status"] == "done":
                require(row["evidence"] == evidence, "completed work receipt is immutable")
                return
            require(row["status"] == "running", "task is not claimed")
            db.execute("UPDATE work SET status='done',evidence=? WHERE id=?", (evidence, task))
            self._event(db, "task_completed", session, {"task": task, **json.loads(evidence)})

    def requeue(self, key, session, task, *, verified_safe):
        """Release a stranded task only after checking that replay is safe."""
        require(text(verified_safe), "record why replay is safe")
        with self.transaction() as db:
            self._authorize(db, key, "requeue", session)
            row = db.execute("SELECT status FROM sessions WHERE id=?", (session,)).fetchone()
            require(row and row["status"] in ("retired", "limited"), "stop the old session before requeue")
            self._idle(db, session)
            changed = db.execute("UPDATE work SET status='pending',owner=NULL WHERE id=? AND owner=? AND status='running'",
                                 (task, session)).rowcount
            if changed:
                self._event(db, "task_requeued", session, {"task": task, "verification": verified_safe})
            return bool(changed)

    def notes(self, key, decisions, unresolved):
        body = {"decisions": decisions, "unresolved": unresolved}
        require(all(isinstance(items, list) and all(map(text, items)) for items in body.values())
                and len(encode(body).encode()) <= 4096, "keep structured decision and issue lists concise")
        with self.transaction() as db:
            self._authorize(db, key, "notes", None)
            db.execute("UPDATE plan SET notes=?", (encode(body),))
            self._event(db, "notes_updated", None, body)

    @staticmethod
    def _usage(usage):
        """Read original flat counters and receipts with separately measured spend."""
        if usage is None:
            return None, None
        data = json.loads(usage)
        if "spend_microusd" in data:
            return data["counters"], data["spend_microusd"]
        return data, None

    @staticmethod
    def _consumption(db, session=None):
        sql = "SELECT usage FROM attempts WHERE status NOT IN ('blocked','in_flight')"
        rows = db.execute(sql) if session is None else db.execute(sql + " AND session=?", (session,))
        totals = Counter(dict.fromkeys(COUNTERS, 0))
        missing = 0
        for (encoded_usage,) in rows:
            usage, _ = Run._usage(encoded_usage)
            if usage is None:
                missing += 1
            else:
                totals.update(usage)
        return {**totals, "prompt_total": sum(totals[k] for k in COUNTERS[:3]), "attempts_without_usage": missing}

    def consumption(self):
        with self.transaction() as db:
            return self._consumption(db)

    @staticmethod
    def _execution_accounting(db, settings):
        totals = {metric: {"known": 0, "unknown_attempts": 0, "committed": 0}
                  for metric in ("prompt_tokens", "spend_microusd")}
        attempts = 0
        last_clock = started = settings.get("started_at_ms")
        for row in db.execute("SELECT occupancy,usage FROM attempts WHERE status != 'blocked'"):
            attempts += 1
            allocation = json.loads(row["occupancy"])
            usage, spend = Run._usage(row["usage"])
            measurement = allocation["measurement"]
            prompt = sum(usage[key] for key in COUNTERS[:3]) if usage is not None else None
            for metric, actual, bound in (
                ("prompt_tokens", prompt, measurement["prompt"]),
                ("spend_microusd", spend, measurement.get("spend_limit_microusd")),
            ):
                total = totals[metric]
                if actual is not None:
                    total["known"] += actual
                else:
                    total["unknown_attempts"] += 1
                charge = actual if actual is not None else bound
                if charge is None:
                    total["committed"] = None
                elif total["committed"] is not None:
                    total["committed"] += charge
            if started is not None:
                last_clock = max(last_clock, allocation["admitted_at_ms"])
        elapsed = None
        if started is not None:
            clock = now_ms()
            if clock >= last_clock:
                elapsed = clock - started
        return {**totals, "attempts": attempts, "elapsed_ms": elapsed,
                "limits": settings.get("execution_budget", {})}

    def execution_accounting(self):
        with self.transaction() as db:
            settings = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            return self._execution_accounting(db, settings)

    def _admit_execution(self, db, settings, measured, allocation):
        budget = settings.get("execution_budget")
        if budget is None:
            return None
        if db.execute("SELECT 1 FROM events WHERE kind='execution_budget_sealed' LIMIT 1").fetchone():
            return "execution budget sealed"
        totals = self._execution_accounting(db, settings)
        duration = budget["duration_ms"]
        if duration is not None:
            elapsed = totals["elapsed_ms"]
            if elapsed is None or elapsed >= duration:
                reason = "execution deadline exhausted or clock unbounded"
                self._event(db, "execution_budget_sealed", None, reason)
                return reason
            allocation["admitted_at_ms"] = settings["started_at_ms"] + elapsed
            allocation["deadline_ms"] = settings["started_at_ms"] + duration
        for metric, requested in (("attempts", 1), ("prompt_tokens", measured.prompt),
                                  ("spend_microusd", measured.spend_limit_microusd)):
            limit = budget[metric]
            if limit is None:
                continue
            committed = totals[metric] if metric == "attempts" else totals[metric]["committed"]
            if committed is None or requested is None:
                return f"unbounded execution budget: {metric}"
            if committed + requested > limit:
                return f"execution budget exhausted: {metric}"
        return None

    def audit(self, *, after=0):
        """Page the decision trail off-context."""
        require(natural(after), "invalid audit cursor")
        with self.transaction() as db:
            return [{**dict(row), "detail": json.loads(row["detail"])} for row in db.execute(
                "SELECT * FROM events WHERE sequence>? ORDER BY sequence LIMIT 100", (after,))]

    def latest_checkpoint(self, session):
        with self.transaction() as db:
            row = db.execute("SELECT sequence,body FROM checkpoints WHERE session=? ORDER BY sequence DESC LIMIT 1",
                             (session,)).fetchone()
            return {**json.loads(row["body"]), "checkpoint": row["sequence"]} if row else None

    def checkpoint_at(self, sequence):
        require(natural(sequence) and sequence > 0, "invalid checkpoint reference")
        with self.transaction() as db:
            row = db.execute("SELECT body FROM checkpoints WHERE sequence=?", (sequence,)).fetchone()
            return {**json.loads(row["body"]), "checkpoint": sequence} if row else None

    def tool_totals(self):
        with self.transaction() as db:
            row = db.execute(
                "SELECT count(*),coalesce(sum(raw_bytes),0),coalesce(sum(visible_bytes),0) FROM tool_results"
            ).fetchone()
            return dict(zip(("results", "raw_bytes", "returned_bytes"), row))

    def _checkpoint(self, db, session, reason, allocation):
        plan, notes = map(json.loads, db.execute("SELECT body,notes FROM plan").fetchone())
        work = [dict(row) for row in db.execute(
            "SELECT work.*,sessions.status AS owner_status FROM work LEFT JOIN sessions ON owner=sessions.id "
            "ORDER BY work.id")]
        done = {row["id"]: json.loads(row["evidence"]) for row in work if row["status"] == "done"}
        pending = {row["id"]: row["action"] for row in work if row["status"] == "pending"}
        running = {row["id"]: row["owner"] for row in work if row["status"] == "running"}
        reconcile = {row["id"]: row["owner"] for row in work if row["status"] == "running"
                     and (row["owner_status"] in ("retired", "limited") or
                          row["owner"] == session and reason in ("pickup", "hard_limit"))}
        in_flight = [row[0] for row in db.execute(
            "SELECT id FROM attempts WHERE session=? AND status='in_flight' ORDER BY id", (session,))]
        body = {"version": 1, "session": session, "reason": reason, "objective": plan["objective"],
                "acceptance": plan["acceptance"], **notes, "completed": done, "pending": pending,
                "running": running, "running_requires_reconciliation": reconcile,
                "in_flight_attempts": in_flight,
                "next_action": ("Reconcile the in-flight attempt" if in_flight else
                                f"Verify or reconcile task {next(iter(reconcile))}" if reconcile else
                                next(iter(pending.values()), "Verify and close remaining work")),
                "allocation": allocation, "session_consumption": self._consumption(db, session),
                "run_consumption": self._consumption(db)}
        serialized = encode(body)
        cursor = db.execute("INSERT INTO checkpoints(session,body) VALUES (?,?)", (session, serialized))
        self._event(db, "checkpoint", session, {"reason": reason, "checkpoint": cursor.lastrowid})
        return {**body, "checkpoint": cursor.lastrowid}

    def checkpoint(self, key, session):
        with self.transaction() as db:
            self._authorize(db, key, "checkpoint", session)
            self._active(db, session)
            latest = db.execute("SELECT occupancy FROM attempts WHERE session=? ORDER BY rowid DESC LIMIT 1",
                                (session,)).fetchone()
            return self._checkpoint(db, session, "pause", json.loads(latest[0]) if latest else None)

    def handoff_text(self, handoff):
        """Bound the fresh-session seed; references address the complete local checkpoint."""
        fields = ("version", "session", "reason", "objective", "acceptance", "decisions", "unresolved",
                  "completed", "pending", "running", "running_requires_reconciliation", "in_flight_attempts",
                  "next_action", "allocation", "session_consumption", "run_consumption", "checkpoint")
        serialized = encode({key: handoff[key] for key in fields})
        if len(serialized.encode()) <= CHECKPOINT_BYTES:
            return serialized
        return encode({key: handoff[key] for key in
                       ("checkpoint", "objective", "acceptance", "next_action", "allocation", "run_consumption")})

    def record_artifact(self, data):
        require(isinstance(data, bytes), "artifact must be bytes")
        reference = digest(data)
        with self.transaction() as db:
            db.execute("INSERT OR IGNORE INTO blobs VALUES (?,?)", (reference, data))
        return reference

    def tool_result(self, session, call, name, arguments, raw, *, select=None):
        """Store text before returning a byte-bounded excerpt or a duplicate reference."""
        require(text(call) and text(name) and isinstance(raw, str)
                and (select is None or text(select)), "invalid tool result")
        data = raw.encode()
        sha = digest(data)
        request = encode(arguments)
        with self.transaction() as db:
            self._active(db, session)
            limit = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])["result_bytes"]
            old = db.execute("SELECT * FROM tool_results WHERE session=? AND id=?", (session, call)).fetchone()
            if old:
                require((old["name"], old["arguments"], old["sha"]) == (name, request, sha), "tool call ID reused")
                return old["result"]
            duplicate = db.execute("SELECT 1 FROM tool_results WHERE session=? AND sha=?", (session, sha)).fetchone()
            repeated = db.execute("SELECT 1 FROM tool_results WHERE session=? AND name=? AND arguments=? AND sha=?",
                                  (session, name, request, sha)).fetchone()
            label = ("unchanged repeated read" if repeated and name == "read" else
                     "duplicate result" if duplicate else "tool result")
            header = f"{label} | sha256:{sha} | original bytes: {len(data)}"
            start = 0
            if select:
                match = raw.find(select)
                if match >= 0:
                    start = len(raw[:match].encode())
            excerpt = "" if duplicate and select is None else data[start:start + limit - 256].decode(
                "utf-8", errors="ignore")
            visible = len(excerpt.encode())
            result = f"{header} | shown: {visible} bytes from {start} | omitted: {len(data) - visible}\n{excerpt}"
            db.execute("INSERT OR IGNORE INTO blobs VALUES (?,?)", (sha, data))
            db.execute("INSERT INTO tool_results VALUES (?,?,?,?,?,?,?,?)",
                       (session, call, name, request, sha, len(data), len(result.encode()), result))
            return result

    def evidence(self, sha, *, offset=0):
        """Return one bounded raw byte page and its continuation offset."""
        require(natural(offset) and offset < 2**63 - 1, "invalid evidence offset")
        with self.transaction() as db:
            limit = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])["result_bytes"]
            row = db.execute("SELECT substr(data,?,?),length(data) FROM blobs WHERE sha=?",
                             (offset + 1, limit, sha)).fetchone()
            require(row is not None and offset <= row[1], "unknown evidence or offset")
            next_offset = offset + len(row[0])
            return row[0], next_offset if next_offset < row[1] else None

    def dispatch(self, session, attempt, kind, wire, window, *, measure, send, retry_of=None, binding=None):
        """Gate every physical attempt; no automatic retry or replay after uncertainty."""
        require(text(attempt) and isinstance(wire, bytes) and isinstance(window, ModelWindow), "invalid dispatch")
        require(kind in ("task", "cache_maintenance"), "invalid request kind")
        sha = digest(wire)
        with self.transaction() as db:
            settings = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            self._check_binding(settings, binding)
            actor = self._active(db, session)
            if db.execute("SELECT 1 FROM attempts WHERE id=?", (attempt,)).fetchone():
                raise Blocked("attempt already recorded")
            self._idle(db, session)
            if retry_of is not None:
                prior = db.execute("SELECT session,request_sha,kind,status FROM attempts WHERE id=?",
                                   (retry_of,)).fetchone()
                require(prior and tuple(prior) == (session, sha, kind, "rejected"), "retry requires a known rejection")
                if db.execute("SELECT 1 FROM attempts WHERE retry_of=?", (retry_of,)).fetchone():
                    raise Blocked("retry already recorded for this attempt")
            policy = Policy(**{name: settings[name] for name in Policy.__dataclass_fields__})
            proactive, hard = policy.limits(actor["role"], window.effective_input)
            allocation = {"model": asdict(window), "hard": hard, "proactive": proactive, "measurement": None}
            reason = None
            if kind == "cache_maintenance":
                reason = "cache warming disabled"
            else:
                measured = measure(wire, window)
                require(isinstance(measured, Occupancy), "no verified full request measurement")
                total = measured.prompt + measured.reserve
                allocation.update(measurement=asdict(measured), occupied=total)
                if (total >= hard or measured.prompt > window.effective_input
                        or total > window.combined or measured.reserve > window.output):
                    reason = "context or model limit"
                    db.execute("UPDATE sessions SET status='limited' WHERE id=?", (session,))
                    self._checkpoint(db, session, "hard_limit", allocation)
                else:
                    reason = self._admit_execution(db, settings, measured, allocation)
                    if not reason and total >= proactive:
                        self._checkpoint(db, session, "proactive", allocation)
            status = "blocked" if reason else "in_flight"
            db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?,?)",
                       (attempt, session, sha, kind, retry_of, encode(allocation), status, None, reason))
            if reason:
                self._event(db, "dispatch_blocked", session, {"attempt": attempt, "reason": reason, "kind": kind})
        if reason:
            raise Blocked(reason)
        # Write-ahead intent is committed before crossing into the transport.
        deadline = allocation.get("deadline_ms")
        if deadline is None:
            receipt = send(wire, attempt)
        else:
            if not allocation["admitted_at_ms"] <= now_ms() < deadline:
                self._record_receipt(attempt, Receipt("aborted", dict.fromkeys(COUNTERS, 0), 0))
                raise Blocked("execution clock did not authorize the send")
            receipt = send(wire, attempt, deadline_ms=deadline)
        self._record_receipt(attempt, receipt)
        return receipt

    def reconcile_attempt(self, key, attempt, receipt):
        """Settle a crash gap from evidence, or explicitly record unknown usage."""
        self._record_receipt(attempt, receipt, key=key, reconcile=True)

    def _record_receipt(self, attempt, receipt, *, key=None, reconcile=False):
        require(isinstance(receipt, Receipt), "transport must return a receipt")
        usage = receipt.usage
        if receipt.spend_microusd is not None:
            usage = {"counters": usage, "spend_microusd": receipt.spend_microusd}
        usage = encode(usage) if usage is not None else None
        with self.transaction() as db:
            if reconcile:
                self._authorize(db, key, "reconcile_attempt", None)
            row = db.execute("SELECT status,usage,occupancy FROM attempts WHERE id=?", (attempt,)).fetchone()
            require(row and row["status"] != "blocked", "no dispatched attempt")
            if row["status"] != "in_flight":
                require(tuple(row)[:2] == (receipt.outcome, usage), "attempt already has a different receipt")
                return
            db.execute("UPDATE attempts SET status=?,usage=? WHERE id=?", (receipt.outcome, usage, attempt))
            policy = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            budget = policy.get("execution_budget")
            if budget is not None:
                allocation = json.loads(row["occupancy"])
                measured = allocation["measurement"]
                violations = []
                if (budget["prompt_tokens"] is not None and receipt.usage is not None
                        and sum(receipt.usage[key] for key in COUNTERS[:3]) > measured["prompt"]):
                    violations.append("prompt_tokens")
                if (budget["spend_microusd"] is not None and receipt.spend_microusd is not None
                        and receipt.spend_microusd > measured["spend_limit_microusd"]):
                    violations.append("spend_microusd")
                if budget["duration_ms"] is not None and not (
                    allocation["admitted_at_ms"] <= now_ms() < allocation["deadline_ms"]
                ):
                    violations.append("duration_ms")
                if violations:
                    self._event(db, "execution_budget_sealed", None, {"attempt": attempt, "violations": violations})


def coordinator_key():
    return secrets.token_urlsafe(32)
