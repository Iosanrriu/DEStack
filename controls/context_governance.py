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

from distribution.opencode.evaluation.p0 import accounting


COUNTERS = ("input", "cache_read", "cache_write", "output", "reasoning")
ROLES = ("worker", "coordinator")
CHECKPOINT_BYTES = 32_768
DEADLINE_EXHAUSTED = "execution deadline exhausted or clock unbounded"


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
    tokens: int
    usd: str
    attempts: int | None = None
    duration_ms: int | None = None

    def __post_init__(self):
        require(natural(self.tokens) and self.tokens > 0, "invalid cumulative token limit")
        require(self.attempts is None or natural(self.attempts) and self.attempts > 0, "invalid attempt limit")
        require(self.duration_ms is None or natural(self.duration_ms) and self.duration_ms > 0,
                "invalid elapsed execution limit")
        object.__setattr__(self, "usd", format(accounting.usd(self.usd).copy_abs(), "f"))


@dataclass(frozen=True)
class ModelWindow:
    model: str
    effective_input: int
    combined: int
    output: int
    evidence: str
    variant: str | None = None

    def __post_init__(self):
        require(text(self.model) and text(self.evidence), "model capacity needs a verification reference")
        require(self.variant is None or text(self.variant), "invalid model variant")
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

    def __post_init__(self):
        require(natural(self.prompt) and natural(self.reserve) and self.reserve > 0
                and self.method in ("exact", "upper_bound") and text(self.evidence),
                "need a verified full request measurement and generation cap")


@dataclass(frozen=True)
class Receipt:
    # Counters are disjoint on input; reasoning and output retain provider semantics.
    outcome: str
    usage: dict | None = None

    def __post_init__(self):
        require(self.outcome in ("completed", "rejected", "aborted", "unknown"), "invalid outcome")
        require(self.usage is None or set(self.usage) == set(COUNTERS)
                and all(natural(n) for n in self.usage.values()), "invalid usage counters")


class Blocked(RuntimeError):
    """The request did not reach the transport."""


@dataclass(frozen=True)
class ObservationDecision:
    """The host observer's readiness and mandatory reason codes for one sample."""

    ready: bool
    reasons: tuple[str, ...] = ()

    def __post_init__(self):
        require(type(self.ready) is bool and isinstance(self.reasons, tuple)
                and all(text(reason) and len(reason) <= 512 for reason in self.reasons),
                "invalid observation decision")


class Run:
    """One run per SQLite file; permission and counting adapters run in the trusted host.

    `dispatch` takes final immutable bytes, a trusted `measure(bytes, window)`
    and a single-attempt `send(bytes, attempt_id) -> Receipt`. The sender may
    wrap a response to its caller, but sends only these bytes and never retries.
    A duration-bound sender must accept and enforce the absolute `deadline_ms`
    on its transport. A deadline does not establish upstream settlement.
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
    def create(cls, database, key, objective, acceptance, tasks, policy=Policy(), *,
               execution_budget=None, require_observability=False):
        require(isinstance(key, str) and len(key) >= 32, "use a host-owned random coordinator key")
        require(text(objective) and isinstance(acceptance, list) and acceptance
                and all(map(text, acceptance)), "provide objective and acceptance criteria")
        require(isinstance(tasks, dict) and tasks and all(text(k) and text(v) for k, v in tasks.items()),
                "map stable task IDs to executable actions")
        plan = {"objective": objective, "acceptance": acceptance, "tasks": tasks}
        require(len(encode(plan).encode()) <= 8192, "keep the plan concise")
        require(execution_budget is None or isinstance(execution_budget, ExecutionBudget),
                "invalid execution budget")
        require(type(require_observability) is bool and (not require_observability or execution_budget is not None),
                "protected observability requires a pinned execution budget")
        policy_data = asdict(policy)
        if execution_budget is not None:
            policy_data["execution_budget"] = {k: v for k, v in asdict(execution_budget).items() if v is not None}
        if require_observability:
            policy_data["require_observability"] = True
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
            if execution_budget is not None and execution_budget.duration_ms is not None:
                started = (now_ms() if prior is None else
                           json.loads(prior["policy"]).get("execution_budget", {}).get("started_at_ms"))
                policy_data["execution_budget"]["started_at_ms"] = started
            values = (digest(key.encode()), encode(plan), encode(policy_data))
            if prior:
                require(tuple(prior) == values, "this run already has a different identity or plan")
            else:
                db.execute("INSERT INTO plan VALUES (1,?,?,?,?)", (*values, '{"decisions":[],"unresolved":[]}'))
                db.executemany("INSERT INTO work VALUES (?,?,'pending',NULL,NULL)", sorted(tasks.items()))
            if execution_budget is not None:
                accounting.initialize(db)
                db.execute("""CREATE TABLE IF NOT EXISTS execution_reservations (
                    session TEXT PRIMARY KEY, billing_session TEXT NOT NULL UNIQUE, authorization TEXT NOT NULL UNIQUE,
                    model_window TEXT
                )""")
            if require_observability:
                db.execute("CREATE INDEX IF NOT EXISTS containment_receipt ON events(sequence) "
                           "WHERE kind='execution_contained'")
        return run

    @staticmethod
    def _event(db, kind, session, detail=None):
        return db.execute("INSERT INTO events(kind,session,detail) VALUES (?,?,?)",
                          (kind, session, encode(detail))).lastrowid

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
    def _execution_limit(db):
        return json.loads(db.execute("SELECT policy FROM plan").fetchone()[0]).get("execution_budget")

    def reserve_session(self, key, session, authorization, *, window=None):
        """Bind a fresh P0 reservation and optional verified window to one local session."""
        with self.transaction() as db:
            self._authorize(db, key, "reserve_session", session)
            self._active(db, session)
            limit = self._execution_limit(db)
            require(limit is not None, "this run has no execution budget")
            require(authorization["kind"] == "authorization", "expected P0 authorization")
            require(window is None or isinstance(window, ModelWindow) and window.model == authorization["model"],
                    "model window must match the P0 authorization")
            columns = db.execute("PRAGMA table_info(execution_reservations)")
            if not any(column["name"] == "model_window" for column in columns):
                db.execute("ALTER TABLE execution_reservations ADD COLUMN model_window TEXT")
            binding = (authorization["session"], authorization["id"], encode(asdict(window)) if window else None)
            prior = db.execute(
                "SELECT billing_session,authorization,model_window FROM execution_reservations WHERE session=?",
                (session,),
            ).fetchone()
            if prior is not None and tuple(prior) != binding:
                raise Blocked("session already bound to a different reservation")
            if db.execute("SELECT 1 FROM execution_reservations WHERE billing_session=? AND session<>?",
                          (binding[0], session)).fetchone():
                raise Blocked("reservation belongs to another session")
            try:
                created = accounting.reserve_locked(db, authorization, accounting.usd(limit["usd"]))
            except ValueError as exc:
                raise Blocked(str(exc)) from exc
            if not created:
                if prior is None:
                    raise Blocked("previous P0 observation is not a reservation for this session")
                return False
            db.execute("INSERT INTO execution_reservations (session,billing_session,authorization,model_window) "
                       "VALUES (?,?,?,?)", (session, *binding))
            self._event(db, "session_reserved", session, {"billing_session": binding[0], "authorization": binding[1]})
            return True

    def ingest_accounting(self, key, observations):
        """Reconcile trusted P0 observations against the pinned run limit."""
        with self.transaction() as db:
            self._authorize(db, key, "ingest_accounting", None)
            limit = self._execution_limit(db)
            require(limit is not None, "this run has no execution budget")
            accounting.append(db, observations)
            return accounting.reports(db, accounting.usd(limit["usd"]))

    @staticmethod
    def _committed_tokens(db):
        # A write-ahead attempt keeps its upper bound even when usage or outcome is unknown.
        return sum(json.loads(row[0])["occupied"] for row in db.execute(
            "SELECT occupancy FROM attempts WHERE status<>'blocked'"))

    @staticmethod
    def _committed_attempts(db):
        return db.execute("SELECT count(*) FROM attempts WHERE status<>'blocked'").fetchone()[0]

    def _budget_status(self, db):
        limit = self._execution_limit(db)
        if limit is None:
            return None
        committed = self._committed_tokens(db)
        spend = accounting.reports(db, accounting.usd(limit["usd"]))
        status = {
            "tokens": {"unit": "tokens", "basis": "admitted_prompt_plus_generation_reserve",
                       "limit": limit["tokens"], "committed": committed, "remaining": limit["tokens"] - committed},
            "usd": {"unit": "USD", "basis": "p0_bounded_exposure", "limit": limit["usd"],
                    "committed": spend["reserved_upper_usd"], "remaining": spend["remaining_budget_usd"]},
        }
        if "attempts" in limit:
            attempts = self._committed_attempts(db)
            status["attempts"] = {"limit": limit["attempts"], "committed": attempts,
                                  "remaining": limit["attempts"] - attempts}
        if "duration_ms" in limit:
            status["elapsed"] = {"limit_ms": limit["duration_ms"],
                                 "deadline_ms": limit["started_at_ms"] + limit["duration_ms"]}
        return status

    def budget_status(self):
        """Return cumulative admission snapshots, separate from receipt consumption."""
        with self.transaction() as db:
            return self._budget_status(db)

    @staticmethod
    def _containment(db):
        row = db.execute("SELECT * FROM events WHERE kind='execution_contained' ORDER BY sequence LIMIT 1").fetchone()
        return {**dict(row), "detail": json.loads(row["detail"])} if row else None

    def _observe_execution(self, db, observe, *, session=None, attempt=None, occupied=0):
        if not callable(observe):
            raise Blocked("required observation unavailable")
        budget = self._budget_status(db) if occupied is not None else None
        headroom = (budget is not None and budget["tokens"]["remaining"] > occupied
                    and budget["usd"]["remaining"] is not None)
        if headroom and "attempts" in budget:
            headroom = budget["attempts"]["remaining"] > int(attempt is not None)
        if headroom and "elapsed" in budget:
            headroom = self._clock_window(db, self._execution_limit(db)) is not None
        try:
            decision = observe(headroom)
        except ValueError as exc:
            raise Blocked("invalid required observation") from exc
        if not isinstance(decision, ObservationDecision):
            raise Blocked("required observation did not return a verdict")
        if decision.reasons:
            kind = "execution_contained"
            detail = {"reasons": list(decision.reasons), "attempt": attempt}
            sequence = self._event(db, kind, session, detail)
            return {"sequence": sequence, "kind": kind, "session": session, "detail": detail}
        if not decision.ready:
            raise Blocked("required observation telemetry unavailable")
        return None

    def observe_execution(self, key, observe):
        """Process a trusted heartbeat or independent event; return the durable stop receipt."""
        with self.transaction() as db:
            self._authorize(db, key, "observe_execution", None)
            policy = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            require(policy.get("require_observability") is True, "this run is not protected by observability")
            receipt = self._containment(db)
            if receipt is None:
                receipt = self._observe_execution(db, observe)
            return receipt

    def _budget_blocker(self, db, binding, model, occupied, limit):
        if occupied > limit["tokens"] - self._committed_tokens(db):
            return "cumulative token budget exceeded"
        if "attempts" in limit and self._committed_attempts(db) >= limit["attempts"]:
            return "physical attempt budget exhausted"
        if binding is None:
            return "no P0 reservation for session"
        spend = accounting.reports(db, accounting.usd(limit["usd"]))
        if not spend["accept_new"]:
            return "P0 accounting unresolved"
        row = spend["sessions"][binding["billing_session"]]
        if row["state"] not in {"created", "running"} or row["model"] != model:
            return "P0 session is terminal or route differs from reservation"
        return None

    @staticmethod
    def _clock_window(db, limit):
        started = limit["started_at_ms"]
        deadline = started + limit["duration_ms"]
        last = db.execute(
            "SELECT occupancy FROM attempts WHERE status<>'blocked' ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        previous = json.loads(last[0])["admitted_at_ms"] if last else started
        now = now_ms()
        if (not previous <= now < deadline or
                db.execute("SELECT 1 FROM attempts WHERE reason=? LIMIT 1", (DEADLINE_EXHAUSTED,)).fetchone()):
            return None
        return {"admitted_at_ms": now, "deadline_ms": deadline}

    def open_session(self, key, role, *, lane="root", replace=None):
        """Create an isolated local identity, or return the existing creation on retry."""
        require(role in ROLES and text(lane) and len(lane) <= 100, "invalid session role or lane")
        require(replace is not None or (role == "coordinator") == (lane == "root"), "invalid root lane")
        with self.transaction() as db:
            self._authorize(db, key, "open_session", replace)
            if self._containment(db) is not None:
                raise Blocked("execution contained")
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
            db.execute("INSERT INTO sessions VALUES (?,?,'active',?,?)", (session, role, parent, encode(handoff)))
            self._event(db, "session_opened", session, {"role": role, "parent": parent})
            return session, handoff

    def finish_session(self, key, session):
        with self.transaction() as db:
            self._authorize(db, key, "finish_session", session)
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
    def _consumption(db, session=None):
        sql = "SELECT usage FROM attempts WHERE status NOT IN ('blocked','in_flight')"
        rows = db.execute(sql) if session is None else db.execute(sql + " AND session=?", (session,))
        totals = Counter(dict.fromkeys(COUNTERS, 0))
        missing = 0
        for (usage,) in rows:
            if usage is None:
                missing += 1
            else:
                totals.update(json.loads(usage))
        return {**totals, "prompt_total": sum(totals[k] for k in COUNTERS[:3]), "attempts_without_usage": missing}

    def consumption(self):
        with self.transaction() as db:
            return self._consumption(db)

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
        budget = self._budget_status(db)
        if budget is not None:
            body["execution_budget"] = budget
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
        optional = {"execution_budget": handoff["execution_budget"]} if "execution_budget" in handoff else {}
        serialized = encode({**{key: handoff[key] for key in fields}, **optional})
        if len(serialized.encode()) <= CHECKPOINT_BYTES:
            return serialized
        fields = ("checkpoint", "objective", "acceptance", "next_action", "allocation", "run_consumption")
        return encode({**{key: handoff[key] for key in fields}, **optional})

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

    def dispatch(self, session, attempt, kind, wire, window, *, measure, send, retry_of=None,
                 key=None, observe=None):
        """Gate every physical attempt; no automatic retry or replay after uncertainty."""
        require(text(attempt) and isinstance(wire, bytes) and isinstance(window, ModelWindow), "invalid dispatch")
        require(kind in ("task", "cache_maintenance"), "invalid request kind")
        sha = digest(wire)
        with self.transaction() as db:
            if self._containment(db) is not None:
                raise Blocked("execution contained")
            stored_policy = json.loads(db.execute("SELECT policy FROM plan").fetchone()[0])
            protected = stored_policy.pop("require_observability", False)
            if protected or observe is not None:
                require(protected, "this run is not protected by observability")
                self._authorize(db, key, "dispatch_observation", session)
                if not callable(observe):
                    raise Blocked("required observation unavailable")
                if not callable(measure) or not callable(send):
                    raise Blocked("required measurement or transport unavailable")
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
            limit = stored_policy.pop("execution_budget", None)
            binding = (db.execute("SELECT * FROM execution_reservations WHERE session=?", (session,)).fetchone()
                       if limit is not None else None)
            # An older run can be reopened for dispatch without a reservation write.
            pinned = binding["model_window"] if binding and "model_window" in binding.keys() else None
            model = asdict(window)
            mismatched = pinned is not None and pinned != encode(model)
            if window.variant is None:
                del model["variant"]
            allocation = {"model": model, "measurement": None}
            reason = None
            checkpoint_after_admission = False
            if mismatched:
                reason = "model window differs from reservation"
            elif limit is not None and window.variant is not None and pinned is None:
                reason = "model variant needs a pinned reservation"
            else:
                proactive, hard = Policy(**stored_policy).limits(actor["role"], window.effective_input)
                allocation.update(hard=hard, proactive=proactive)
            if kind == "cache_maintenance":
                reason = "cache warming disabled"
            elif reason is None:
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
                    if limit is not None:
                        reason = self._budget_blocker(db, binding, window.model, total, limit)
                    if reason is None and total >= proactive:
                        if limit is None:
                            self._checkpoint(db, session, "proactive", allocation)
                        else:
                            checkpoint_after_admission = True
            if protected:
                try:
                    receipt = self._observe_execution(db, observe, session=session, attempt=attempt,
                                                      occupied=total if reason is None else None)
                except Blocked:
                    # A telemetry gap must not erase an independent preflight refusal.
                    if reason is None:
                        raise
                else:
                    if receipt is not None:
                        # Commit the admission seal and receipt before returning the refusal.
                        db.commit()
                        raise Blocked("execution contained")
            if reason is None and limit is not None and "duration_ms" in limit:
                clock_window = self._clock_window(db, limit)
                if clock_window is None:
                    reason = DEADLINE_EXHAUSTED
                else:
                    allocation.update(clock_window)
            status = "blocked" if reason else "in_flight"
            db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?,?)",
                       (attempt, session, sha, kind, retry_of, encode(allocation), status, None, reason))
            if reason:
                self._event(db, "dispatch_blocked", session, {"attempt": attempt, "reason": reason, "kind": kind})
            if checkpoint_after_admission and not reason:
                self._checkpoint(db, session, "proactive", allocation)
        if reason:
            raise Blocked(reason)
        # Write-ahead intent is committed before crossing into the transport.
        deadline = allocation.get("deadline_ms")
        if deadline is None:
            receipt = send(wire, attempt)
        else:
            if not allocation["admitted_at_ms"] <= now_ms() < deadline:
                self._record_receipt(attempt, Receipt("aborted"), reason=DEADLINE_EXHAUSTED)
                raise Blocked(DEADLINE_EXHAUSTED)
            receipt = send(wire, attempt, deadline_ms=deadline)
        self._record_receipt(attempt, receipt)
        return receipt

    def reconcile_attempt(self, key, attempt, receipt):
        """Settle a crash gap from evidence, or explicitly record unknown usage."""
        self._record_receipt(attempt, receipt, key=key, reconcile=True)

    def _record_receipt(self, attempt, receipt, *, key=None, reconcile=False, reason=None):
        require(isinstance(receipt, Receipt), "transport must return a receipt")
        usage = encode(receipt.usage) if receipt.usage is not None else None
        with self.transaction() as db:
            if reconcile:
                self._authorize(db, key, "reconcile_attempt", None)
            row = db.execute("SELECT status,usage,session,kind FROM attempts WHERE id=?", (attempt,)).fetchone()
            require(row and row["status"] != "blocked", "no dispatched attempt")
            if row["status"] != "in_flight":
                require((row["status"], row["usage"]) == (receipt.outcome, usage),
                        "attempt already has a different receipt")
                return
            db.execute("UPDATE attempts SET status=?,usage=?,reason=? WHERE id=?", (receipt.outcome, usage, reason, attempt))
            if reason is not None:
                self._event(db, "dispatch_blocked", row["session"],
                            {"attempt": attempt, "reason": reason, "kind": row["kind"]})


def coordinator_key():
    return secrets.token_urlsafe(32)
