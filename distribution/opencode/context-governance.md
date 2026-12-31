# Context governance

Use the [local dispatch control](../../controls/context_governance.py) from a
trusted task host. OpenCode's native warming setting applies independently.
See the [OpenCode integration evidence](../../reports/context-governance/integration.md)
and the [original boundary](../../reports/context-governance/harness-limits.md).

## Before dispatch

The hard budget is `min(floor(effective_input × role_percentage), 300000)` by
default. Workers receive 15%, coordinators 25%. The proactive checkpoint starts
at `ceil(0.80 × assigned_budget)`. These comparisons are inclusive. `Policy`
sets the percentages, proactive threshold, tool-result cap and an optional
lower absolute ceiling. The run pins its policy in SQLite.

- Give `dispatch` the final immutable wire bytes. The trusted adapter must pin
  the route/model identity and effective *input*, combined, and output limits
  to runtime evidence. `ModelWindow.evidence` records that source. A catalog's
  combined window alone is insufficient.
- `measure(wire, window)` must count the complete input or return a verified
  upper bound **for that wire and route**: system and repository instructions,
  message history, tool inputs/results/definitions, framing, and cached or
  provider-reconstructed input. Cache hits occupy context even when discounted
  in usage. Record the maximum generation the **same request** can produce as
  `reserve`. `prompt + reserve` is compared to the assigned budget and combined
  cap; the input and output limits are also checked separately.
- If you cannot establish the full input or reserve, fail the measurement.
  Neither byte length for an undocumented tokenizer nor a previous response's
  usage is proof. The control does not infer effective capacity, inspect hidden
  provider context, estimate media, or turn a self-reported count into proof.
  Verify the counter and transport together before enabling the route.
- `send(wire, attempt_id)` sends the unchanged request at most once and returns
  a `Receipt`; capture any application response at that boundary. Disable
  implicit SDK retries/redirects or use a transport that exposes each physical
  attempt to the gate. Do not grant the model a second transport. An explicit
  retry has a new stable ID and links to a known rejected attempt. A retry is
  checked again; a replay of the same attempt or its retry link is blocked.

## Store evidence and pick up

1. Keep one database per run in a restricted directory outside the checkout.
   Generate a `coordinator_key()` once and keep it in the trusted host's
   credential store, outside the model/tool environment. `Run.create` pins the
   objective, acceptance criteria, stable task IDs, and executable actions.
   `open_session` is coordinator-only; use a stable lane for each worker. New
   local session identities have no inherited message store. The host binds
   them to fresh conversation state and does not give workers writable access
   to the ledger or provider/session APIs.
2. Claim a task before executing it. Store immutable artifact bytes or
   verification output with `record_artifact`, then attach the reference and
   verification to `complete`. A completed task is never claimable again.
   Use `notes` for short decisions and unresolved issues.
3. Present `tool_result` instead of the raw text. The default 2,048-byte
   envelope includes a deterministic excerpt, omitted-byte count, and SHA-256
   reference. `select` starts at a requested literal (for example, a test
   failure marker). Identical results within one session show a pointer; an
   unchanged read with identical arguments is flagged. Reads with different
   ranges or changed contents remain eligible for an excerpt. Use `evidence`
   for bounded byte pages; select only needed ranges. Artifacts or evidence
   with binary content must be decoded or handled outside the prompt.
   `tool_totals` compares raw UTF-8 bytes with actual returned envelope bytes.
4. The gate saves a structured checkpoint before a proactive dispatch and
   before a hard-limit rejection; neither calls a model for compaction.
   `checkpoint` also supports a manual pause. To rotate, stop work in the old
   session and use `open_session(key, role, replace=old_id)`. Retirement and
   creation are atomic, and retrying the rotation returns the same new ID.
   Seed the new conversation with `handoff_text` and selected evidence. For a
   large checkpoint the seed includes an index and a pointer; the full
   structured checkpoint remains accessible through `latest_checkpoint`.
5. If a process dies after recording dispatch intent, settle it through
   `reconcile_attempt` only after the old sender has stopped. Use usage from
   an identified receipt; otherwise record an unknown outcome. Never resend
   an uncertain attempt. A task claimed before interruption also stays
   claimed; verify its existing artifact and settle it, or requeue only after
   verifying that the old action stopped and replay is safe. The ledger
   cannot provide exactly-once semantics for an arbitrary external action.
6. `finish_session` closes admission. Warming is disabled inside the
   controlled dispatcher, and terminal sessions cannot submit new requests.
   For native OpenCode sessions, use the checkout's `warming: false` and
   archive completed sessions when appropriate (`PATCH /api/session/{sessionID}`
   with `{"archived":true}` on an authorized runtime). Archiving is documented
   to stop warming; verify any provider/model overrides in the effective
   native config.

`consumption` sums recorded receipts across all sessions. Prompt volume is
`input + cache_read + cache_write` if those categories are disjoint for the
adapter. Output and reasoning are separate counters and are not assumed
additive. Unknown or unavailable usage is counted separately; none of these
totals are subscription quota. The checkpoint records occupancy and allocation
separately from receipt totals. `audit` pages the local decision trail without
returning raw request payloads.

## Cumulative execution budgets

Set `budget=ExecutionBudget(prompt_tokens=…, attempts=…, duration_ms=…,
spend_microusd=…)` when calling `Run.create`. Each ceiling is optional; `None`
means that dimension has no ceiling. The ledger pins authorization at creation
and keeps it across lanes, rotations and restarts. Existing runs retain their
original policy; an old run cannot be retroactively given a fresh balance.

- **Prompt volume:** Each admitted attempt reserves the verified full-prompt
  count or upper bound, including cached input. A complete receipt replaces
  that commitment with observed input plus disjoint cache counters. Missing
  usage keeps its prior bound and is reported separately. Output reserve is
  used for context admission, not charged as processed prompt volume.
- **Attempts:** One slot per write-ahead intent, including explicit retries
  and attempts whose send or outcome could not be recovered. An admission
  refusal uses no slot. Counting the intent is deliberately conservative.
- **Duration:** This is total run wall-clock time from creation, including
  pauses and the gaps between sessions. A timed sender must accept the
  absolute UTC `deadline_ms` and use it to bound the complete transport.
  Admission denies an expired or unbounded clock; a deadline violation seals
  the run. The coordinator must supply a reliable host clock. A local
  transport timeout does not establish provider-side cancellation.
- **Spend:** Optional upper bounds and observed charges are integers in
  millionths of a US dollar. The trusted measurement attaches a worst-case
  `Occupancy.spend_limit_microusd` for the same wire, including applicable
  input, generation, tool or other charges. Missing or in-flight receipts
  retain the bound. A spending-limited run denies dispatch when a bound is
  missing; an observed charge above the bound seals further admission.

`execution_accounting()` shows known usage, attempts with unknown usage,
committed totals (`None` when unbounded), elapsed time where configured, and
ceilings. The budget comparison and write-ahead intent use one SQLite
transaction, so competing lanes cannot spend the same remaining balance.

## OpenCode V2 integration

The [coordinator bridge](../../controls/opencode_governance.py) uses a private
loopback OpenCode management API. Create `OpenCodeAPI(port, project_directory,
password)` and pin its `scope` with `Run.create(..., native_scope=api.scope)`.
The ledger and the native state store must survive together. Keep the API
credential, ledger, bridge and any upstream credential out of model/tool reach.
Provisioning and archiving work without a measurement or sender configured.

1. `OpenCodeGovernance.open(key, role)` provisions a fresh native root at the
   repository location. For rotation, use `open(key, role, replace=old_native_id)`
   after a durable checkpoint. This retires the idle local identity, archives
   the old native session and reserves a deterministic new identity. It verifies
   the fresh context and queues a single compact structured handoff with
   `resume:false`. Session and message IDs are stable for recovery after an
   uncertain response. The replacement cannot dispatch until verified.
2. The native seed carries the objective, acceptance, decisions, unresolved
   issues, next action and completed-work references. Large seeds fall back to
   a checkpoint reference and essentials. The coordinator can retrieve the
   full structured record with `Run.checkpoint_at()` and page artifacts with
   `Run.evidence()`. Raw history and artifact bytes are never copied. The new
   session still gets the repository and runtime instructions independently.
3. Use the coordinator bridge's `prompt(key, native_id, message_id, text)`
   for authorized input. It uses queued delivery so that the handoff precedes
   the next operator input. OpenCode may process them in separate attempts;
   each must go through provider admission. `finish` closes local admission
   before archiving native state. Retry a failed archive with the same ID.
4. For a contained OpenAI-compatible HTTP route, point `settings.baseURL` at
   a coordinator-owned ingress and set HTTP transport. Bind session identity
   and request kind at the native HTTP hook inside the trusted runtime so
   the ingress can call `dispatch(native_id, attempt_id, kind, path, wire)`.
   This bridge admits only `primary` on `/v1/chat/completions` with an
   unambiguous, positive final `max_completion_tokens` and the pinned wire
   model. It checks that the trusted measurement uses that exact cap, then
   delegates the final bytes and every admission to the ledger. Supply a
   verified provider-specific measurement and single-attempt sender before
   enabling any provider egress. The checked-in ingress is a mock fixture.

Running a plugin or setting a `baseURL` alone does not contain native
execution. A deployment must restrict alternate provider/protocol egress,
management API access, configuration changes and tools capable of bypassing
the ingress. The native test proves a bounded HTTP path; it does not enable
an unrestricted OpenCode installation.

The workflow adapts Guard the Context Window (references, not bulk context),
Show Me Your Work (one append-only decision trail), Session Pickup/Pause Safely
(persist the stop point, validate artifacts, continue from pending work), and
Orchestrate (persistent task IDs, verified handoffs and explicit recovery).
The source paths and pin are listed in the [validation report](../../reports/context-governance/validation.md).
