# Context governance

Use the [local dispatch control](../../controls/context_governance.py) from a
trusted task host. OpenCode's native warming setting applies independently.
See the [validated boundary and limitations](../../reports/context-governance/harness-limits.md).

## Cumulative run admission

Create a governed run with `execution_budget=ExecutionBudget(tokens, usd)`.
The limits are pinned when the run is created. The budgeted dispatcher and
P0 observations use one restricted SQLite file; an existing unbudgeted run
remains a legacy replay and cannot be silently upgraded or used as proof of
budget enforcement. No live transport is configured by this integration.

1. The trusted host records independently attested campaign inventory via
   `run.ingest_accounting(key, observations)`. A fresh campaign needs an
   attested empty inventory before its first reservation.
2. Create the local session and call `run.reserve_session(key, local_id,
   p0_authorization)` before establishing the corresponding execution
   identity. The P0 authorization uses a distinct, stable accounting
   session ID and assignment, a pinned model, and evidence of an externally
   enforced ceiling or verified no charge. The binding is one-to-one.
   Repeating the same successful reservation returns `False` and grants no
   additional dispatch. An ingested authorization cannot become a binding.
   For a pinned route, pass `window=ModelWindow(...)` at reservation. Its
   model must match the P0 authorization. The dispatcher checks the complete
   pin (including variant, limits and evidence reference) before measurement
   or transport; a variant-bearing request requires a pin. Supply the
   observed runtime window at dispatch. Existing model-only reservations
   remain usable with their original model checks.
3. Reconcile the corresponding identity into inventory and record its
   `created` or `running` state and model. `dispatch` rechecks P0 admission
   and that state/model under the same write transaction that records
   attempt intent. Unresolved inventory, accounting or model mismatches
   block sends. A native backend that cannot match pre-reserved identities
   needs an audited correlation adapter; this integration does not assume
   that a native ID and a local ID are interchangeable.
4. The cumulative token budget commits the verified full prompt upper bound
   plus the enforced generation reserve for each admitted physical attempt,
   using the existing attempt rows. Rejected, aborted, interrupted and
   reconciled-unknown attempts keep their commitments. Blocked attempts
   commit nothing. At exactly the remaining limit, dispatch may proceed
   if the per-request context limits also pass. Session pickup and parallel
   lanes share one budget, and pickup needs a new P0 binding.
5. USD exposure comes only from P0. Unsettled sessions retain their upper
   bound; actual charges replace it only on verified P0 settlement. Usage
   receipts and native cost snapshots are not added to settled charges.
   The host must continue to reconcile inventory and billing after pickup.

`budget_status()` and new checkpoints expose separate `tokens` and `usd`
snapshots, using the payload shapes in the
[execution-event v1 contract](../../contracts/execution-event/README.md).
They are cumulative admission measurements, not charges, receipt counters,
or provider quota. If P0 cannot establish exposure, USD `committed` and
`remaining` are null and governed dispatch fails closed. Write-ahead
admission guarantees apply to the trusted local dispatcher at the admission
transaction; a real provider ceiling and per-attempt single-send transport
remain prerequisites. See the
[integration evidence](../../reports/execution-integration/README.md).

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

The workflow adapts Guard the Context Window (references, not bulk context),
Show Me Your Work (one append-only decision trail), Session Pickup/Pause Safely
(persist the stop point, validate artifacts, continue from pending work), and
Orchestrate (persistent task IDs, verified handoffs and explicit recovery).
The source paths and pin are listed in the [validation report](../../reports/context-governance/validation.md).
