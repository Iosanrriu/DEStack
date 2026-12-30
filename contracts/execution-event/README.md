# Execution event interchange v1

[`schema.v1.json`](schema.v1.json) defines one JSON object per UTF-8 NDJSON
line. This is an export and interchange contract for the observability pilot,
governance replay and authorized reviewers. The P0 ledger still decides spend
admission, the context dispatcher still owns attempt and checkpoint state, and
settled provider records still establish billing. Importing or validating an
event does not authorize action, authenticate evidence, or settle a charge.

## Envelope, identity and revisions

- `producer` identifies a stable, run-scoped source/authority (e.g.
  `p0/native-capture` or `context/dispatcher`), not the process ID of an
  exporter. `run_id` identifies the campaign or run across session changes
  and restarts. Assign it outside the model. Preserve source-specific
  identifiers; only a trusted crosswalk can join local and native sessions.
- `(producer, run_id, event_id)` identifies immutable content. Assign IDs
  from persisted source IDs or from persisted record keys and revisions.
  A repeated export must reproduce the same normalized record. For a
  source without an event ID, use a durable key, not a new timestamp or UUID
  at export.
- `(producer, run_id, kind, subject_id)` is a revision stream. Use source
  revisions where available, otherwise a persisted log sequence; start at
  zero if neither is prescribed. A correction is a new event ID and a higher
  revision. The highest revision is the current view; retain older revisions.
  Gaps and out-of-order delivery are supported. Distinct attempts, charges,
  checkpoint sequences and independent decisions are distinct subjects,
  not revisions of each other. Duplicate deliveries count once; conflicting
  IDs or stream revisions are invalid. There is no global revision clock.
- `session_id` identifies the subject's session where known, or is `null`
  for run-wide events and unknown attribution where permitted. For
  `session_lifecycle`, `subject_id` is the session identity. Keep native
  parentage, initiating session and pickup predecessor independent. A
  `known` relation carries `session_id`; `none` requires affirmative evidence;
  `unknown` carries neither. A lane name is never a session ID.
- `occurred_at` is the source event time; `observed_at` is the persisted
  collection time. Both use UTC `YYYY-MM-DDTHH:MM:SS[.ffffff]Z` or `null`
  when unavailable. Do not invent timestamps for legacy records. Ingestion
  time belongs to the consumer; neither timestamp orders revisions.
- `evidence` lists nonempty opaque references (e.g. an immutable artifact
  digest or a restricted ledger locator). References may include a snapshot
  ID and selector. Share only safe references, not provider secrets, raw
  requests, tool arguments, output bodies, checkpoint text, or invoice
  contents. Null measurements or links mean unknown/unavailable unless an
  event is run-wide by definition; zero means measured zero. A missing
  event means nothing about completeness. Counts are integer values; v1
  allows signed-64-bit nonnegative magnitudes, so consumers must parse integers
  losslessly. USD is an exact nonnegative decimal string: emit plain decimal
  notation and never round through a binary float.

Breaking changes (including required fields, event kinds and changed
accounting semantics) require a new schema version. A consumer must reject or
quarantine unsupported versions rather than guessing. Deploy trust and access
control separately from schema validation.

## Producers and compatibility mappings

Sources inspected: Arena-18 P0
[`f1ff6deb99f53e124cb01174fc12d6fba4ccb0c0`](https://github.com/Iosanrriu/DEStack/tree/f1ff6deb99f53e124cb01174fc12d6fba4ccb0c0)
(`distribution/opencode/evaluation/p0/{accounting,capture,history}.py`)
and context governance
[`9cffc559badcc8ebfef26ed00e119985532cf1cf`](https://github.com/Iosanrriu/DEStack/tree/9cffc559badcc8ebfef26ed00e119985532cf1cf)
(`controls/context_governance.py`).

| Event / authoritative producer | Legacy inputs and stable projection |
| --- | --- |
| `native_usage` / P0 capture or historical importer | `usage`: subject and session = `session`; copy `id`, `revision`, `native_usd`, `tokens`. These are cumulative native snapshots. Take the latest per session; do not sum revisions or combine with receipt counters. |
| `attempt_receipt` / trusted physical transport or reconciler | Context `attempts`: subject = attempt `id`; include `session`, `request_sha`, `retry_of`, `kind` → `purpose`, model from `occupancy.model.model`, terminal outcome and usage. Link provider request only if recorded. `blocked` is a decision; `in_flight` is intent, not a receipt. Reconciled `unknown` indicates an indeterminate send/outcome. For one immutable legacy receipt use revision 0. Distinct physical retries use distinct IDs. Preserve the producer's counter semantics; reasoning and output need not be disjoint. |
| `provider_charge` / trusted billing importer | P0 `charge`: subject = `charge`; copy `session`, `id`, `revision`, `billed_usd`, `provider_reference`. Link `attempt_id` only when correlated. These are distinct settled charge IDs; never derive from native estimates or token counts. |
| `billing_close` / trusted billing importer | P0 `billing_close`: subject and session = `session`; copy `charges` → `charge_ids`, `provider_reference`; copy P0 `revision` as `charge_cutoff_revision` as well as envelope revision. Only this explicit cutoff is on the same timeline as the corresponding P0 charges. |
| `reservation` / P0 accounting | P0 `authorization`: scope by session, subject = immutable authorization `id`, copy `assignment` → `assignment_id`, `model`, `max_usd`, `bound_type`; place `bound_evidence` in evidence when present. An unknown ceiling maps to null amount and bound type, never zero. Projection of authorization does not distinguish an ingestion from a successful admission; use a separately evidenced decision for that. |
| `execution_budget` / budget evaluator | P0 report: run-level subject for USD; limit from campaign policy; `reserved_upper_usd` → `committed`, `remaining_budget_usd` → `remaining`, preserving null on blockers. For token policy use a separate subject and the total admitted prompt bounds plus generation reserves. Legacy context `run_consumption` is receipt telemetry, not a budget; do not backfill a limit. Budget events are snapshots, not increments. |
| `context_occupancy` / trusted wire counter/dispatcher | `attempts.occupancy`: subject = attempt ID; map `.measurement.{prompt,reserve,method}` and `.model.{model,effective_input,combined,output}`, `.hard`, `.proactive`; cite measurement and window evidence when available. Missing measurement (e.g. warming denial) stays null. The occupancy includes cache and reserves context; it is neither billed usage nor a receipt. |
| `tool_execution` / tool dispatcher | Context `tool_results`: subject encodes `(session,id)` unambiguously, `id` → `call_id`, `name` → `tool`, `sha` → result digest, `raw_bytes`/`visible_bytes` → raw/returned bytes (includes the envelope). Hash the persisted UTF-8 `arguments` string if permitted; never export it. This row witnesses result return, not an independently observed tool start. |
| `task_progress` / verifier or trusted task host | `task_claimed`, `task_requeued`, `task_completed`: subject = task ID; revision = event `sequence`; copy `artifact` and `verification` from completion. Claim and requeue are progress states without proof of completion. A checkpoint's `completed` map references existing verified work; do not count it as new progress. |
| `session_lifecycle` / native capture or local dispatcher | P0 `state`: subject = `session`, copy state and model; source `parent` and `initiated_by` map to separate relations, with missing values unknown absent affirmative evidence. Context `sessions` and events: status maps directly; for replacement resolve stored `parent` to an actual prior session and put it in `replaces`; synthetic role/lane parents are not native parents. Use a persisted event sequence for observed transitions; do not fabricate a history from current state. |
| `session_inventory` / trusted inventory collector | P0 `inventory`: stable inventory subject, `session_id: null`; copy `sessions` and `complete`, include completeness attestation if available. The latest listing is not permission to erase previously observed sessions. |
| `checkpoint` / context dispatcher | `checkpoints`: subject = checkpoint sequence, revision 0 for immutable body, copy body `version`, `reason`, `in_flight_attempts`; export a restricted pointer to the full body. Do not copy plans, notes, task lists or receipt aggregates into interchange. |
| `governance_decision` / enforcement point | Context `events` such as `dispatch_blocked`, `unauthorized`, `inactive_session`, `notes_updated` or `checkpoint`: subject = decision sequence; use stable reason codes, reference the local trail, and name the target where known. This does not establish a transport attempt or a containment certification. |
| `containment_finding` / independent verifier | P0 C1–C3 and context harness limits: subject = stable boundary/check ID, cite the actual probe or the missing evidence. A permission check does not establish native model-tool or nested-dispatch enforcement; use `BLOCKED` when the required boundary has not been exercised. |

## Deterministic validation

```sh
python -m pip install -r contracts/execution-event/requirements.txt
python -B -m unittest discover -s contracts/execution-event
python -B contracts/execution-event/validate.py contracts/execution-event/fixtures/valid.ndjson
```

[`fixtures/valid.ndjson`](fixtures/valid.ndjson) covers every event kind;
each line in [`fixtures/invalid.ndjson`](fixtures/invalid.ndjson) is
independently invalid. The validator checks the schema, calendar timestamps,
duplicate JSON keys and stream conflicts without contacting any service.
It does not verify joins, completeness, or the truth of evidence.

TDD record: before the validator existed, the suite ran 4 tests and failed
10 assertions/subtests (CLI exit `2`: file absent instead of valid/invalid
contract verdicts). After the schema and validator were installed, all 4
tests passed against the same fixtures, including independent negative
lines and out-of-order replay. No provider calls were needed.
