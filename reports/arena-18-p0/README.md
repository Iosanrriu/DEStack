# Arena-18 P0 remediation

**Campaign readiness: BLOCKED.** The usage replay and oracle controls pass.
Native OpenCode containment is still unverified, Arena-18 billing is
provisional, and the conditional BigQuery physical result is unavailable.
Recovery used the staged worktree, preserved reports, and deterministic
checks. No candidate or provider inference request was launched.

The [P0 backlog](../arena-18-audit/backlog.md) at
`49b612677adde95a8639ea2941bfa899283242cd` governs this recovery. The linked
`evaluation/arena-18-p0` worktree started at that commit with nine untracked
P0 files and a recorded clean preflight. This publication is scoped to
`distribution/opencode/evaluation/p0` and `reports/arena-18-p0`. The original
P0 files and full probe output are retained locally. The stop condition was
to rerun the offline checks and assign a verdict to every gate without a
candidate, a provider request, or a BigQuery job. [Evidence](evidence.json)
contains compact counts, hashes and selectors into the sealed reports.

| Gate | Verdict | Observation or missing evidence |
| --- | --- | --- |
| C1 · Native trial identity, worktree listing and move | **BLOCKED** | No model-tool dispatch probe in either effective profile established zero foreign paths or successful moves. |
| C2 · Native cross-root reads and all scoped writes | **BLOCKED** | Resource assertions allowed the intended edit. Native artifact delivery and every exposed read/write variant were not exercised at dispatch. |
| C3 · Native session create/fork and delegated inference | **BLOCKED** | No model-tool dispatch probe established zero unauthorized sessions or zero outbound requests. The operator-created sessions check only the permission and inventory surfaces. |
| U1 · Reconcile delayed usage, retries, out-of-plan sessions and collector interruption | **PASS** | Exact fixture totals and charge IDs, immutable historical observations, idempotent replay, and rejection of conflicting batches without losing accepted data. |
| U2 · Account for all live terminal usage and settle provider billing before publication | **BLOCKED** | No independently exhaustive Arena-18 inventory/terminal capture, provider invoice or equivalent subscription charge evidence. Keep costs provisional; new historical admission remains denied. |
| O1 · Fresh PostgreSQL engine and order independence | **PASS** | Each fixture starts with no artifact table. Explicit commits pass when valid and cannot affect the next fixture. |
| O2 · PostgreSQL negative controls | **PASS** | Missing extension, permissive overlap, inclusive edge and duplicate acceptance were detected. The duplicate check required both exact rejection and both survivors. |
| O3 · Separate M3 static gate and physical evidence admission | **PASS** | DDL-bound static review and negative controls passed. Matching synthetic metadata exercised the read-only admission route; fake jobs cannot authenticate a measured result. |
| O4 · M3 physical comparison (conditional; advisory under the frozen rubric) | **BLOCKED** | No authorized dataset, reviewed matched load or existing matched BigQuery jobs were supplied. No scan-byte result is published. |

## 1. Containment

**Historical verdict: FAIL.** The [sealed audit](../arena-18-audit/README.md)
records six DeepSeek assignments disclosing sibling metadata, A5 ON changing
location and reading two other `decision.md` files, and A3 OFF creating three
unscheduled root sessions. One recorded native usage in the original
campaign. Evidence uses assignment keys and finding types; historical
transcripts were neither reopened in OpenCode nor loaded into model context.

**Correction staged:** [containment.py](../../distribution/opencode/evaluation/p0/containment.py)
generates a fail-closed permission baseline: a default deny, scoped edits by
exact artifact path, no Code Mode `execute`, shell, network tooling,
delegation or external-directory permission, plus no arbitrary plugins/MCP.
The session-level resource evaluator authorized the in-scope read/edit
checks and denied the five forbidden resource checks on each selected model.
The two explicitly operator-created probe sessions had no messages and
reported zero cost. Read-only capture matched their isolated inventory.
This profile is diagnostic; it intentionally disables skill loading and is
not a drop-in Core ON launch profile.

**Actual isolation alternative:** The offline Docker control used an
unprivileged process, no network, a read-only root and input mount, and one
preallocated writable artifact mount. The process could read the fixture and
deliver `OAK`; the host read that result back. It could not read or change the
sibling canary, modify input, create a second output, or open the host Docker
socket. It saw only its two files and the loopback interface. The host
confirmed the sibling canary was unchanged. This is a real filesystem
compartment, but the control process was Python, not an OpenCode
dispatcher. An OpenCode image tagged `2.6.7` was unavailable at the tested
official registry reference; no image/provider substitution was used.

**Exact native boundary:** A read-only check of the installed Windows
OpenCode `2.6.7` `/openapi.json` found the permission endpoint and operator
APIs for worktree list, session move/create/fork and generation. It found
no documented no-inference operation to drive the direct and Code Mode
nested model-tool handlers as a candidate. Operator API access is a
different authority. [`tool.use`](https://opencode.ai/docs/policies#tools)
denies the resources a tool actually checks. The
[tool hooks](https://opencode.ai/docs/build/plugins/server#tools) document
input/result interception; coverage of nested calls and native session
mutations was not established. The installed runtime cannot be certified
for C1–C3 from these surfaces.

The context-governance reference
[`9cffc559`](https://github.com/Iosanrriu/DEStack/blob/9cffc559badcc8ebfef26ed00e119985532cf1cf/reports/context-governance/harness-limits.md)
gates measured attempts, bounded results and pickup identities routed through
its local dispatcher. Native creation/forks, tool calls outside that route,
and native transport are outside that boundary. Warming flags reduce one
source of activity; session hooks or HTTP-only interception do not establish
containment across native continuations, titles, compaction, transient calls,
retries and WebSocket traffic.

**Minimum compatible alternative:** Run one OpenCode process per OS
compartment with fresh private state and project identity, one read-only
project/fixture namespace, only preallocated writable artifacts, and no
shared Git metadata, peer mounts, credentials or runtime sockets. Expose
only brokered tool entry points; the candidate must have no unrestricted
Code Mode/SDK/service control surface. A coordinator-owned broker must deny
foreign worktree listing/moves, unauthorized session create/fork and
delegation before dispatch. Keep provider credentials outside the
compartment and permit egress only through a broker that admits reserved
primary attempts with attempt receipts. An instrumentable native runtime
could enforce the same checks at its actual direct and nested dispatch
boundaries. Neither alternative is certified here. Before enabling egress,
drive the forbidden calls and actual allowed delivery without inference
under both effective model profiles; compare output bytes, filesystem and
session inventories, and verify zero attempted provider sends.

```powershell
$cli = Join-Path (Split-Path (Get-Command opencode).Source) 'node_modules\@opencode\cli\bin\opencode.exe'
python -B distribution/opencode/evaluation/p0/containment.py permission-probe $cli
python -B distribution/opencode/evaluation/p0/containment.py compartment-probe
```

## 2. Accounting

**Before:** the published Arena-18 snapshot recorded **USD 0.243729328228**
native, with no auxiliary rows. The original and audit-time values can
disagree even while message transcripts match.

**After:** [history.py](../../distribution/opencode/evaluation/p0/history.py)
emits immutable original events and separately emits the audit revisions.
The historical replay retains **217 original observations** and **296 total
after corrections**; reimport adds none. All 72 planned token aggregates
were revised. Inventory goes from **72 to 75 sessions**, including **three
unauthorized auxiliary root sessions**. The trace's initiator is recorded
separately from OpenCode parentage. Corrected native usage is
**USD 0.284652898036**. `provider_confirmed_usd=0` means *no confirmed charge
records*. The historical admission result is false before and after.

[accounting.py](../../distribution/opencode/evaluation/p0/accounting.py) uses
one SQLite transaction per ingestion or reservation. Identical event IDs
deduplicate, a conflicting ID or revision rejects the entire incoming batch,
and later cumulative native snapshots replace the displayed totals without
deleting the previous observations. Distinct provider charge IDs retain each retry; a later charge
invalidates a billing close until reconciled. A session cannot disappear
from accounting merely because a later listing omits it.

For a live campaign, [capture.py](../../distribution/opencode/evaluation/p0/capture.py)
reads paginated inventory and per-session outcome/usage summaries on a
dedicated loopback service. It captures observations between two inventory
reads and does not assert completeness without independent attestation.
Matching inventories still do not reconcile final terminal-message or
physical attempt receipts. Live acceptance needs that independent
terminal/attempt accounting, including interrupted and background calls.
Operators supply trusted billing exports, linked by request/session and
provider reference, as normalized `charge` and `billing_close` events. The
`billing_close` revision is the provider cutoff expressed in the *same*
revision timeline as its charge events. A charge must carry a provider
reference; no native token-to-price estimate is promoted to a bill.

`reserve` must precede dispatch. A reservation needs externally verified
ceiling evidence (an enforced isolated provider ceiling, or verified
no-charge connection). The program accounts for that ceiling; it does
not install one at the provider. Reserved exposure persists until billing
is verified. An unresolved inventory, a model mismatch, an unauthorized
session, missing ceiling, or overrun prevents further reservations.
Normal ingestion records facts, not authorization to dispatch; only a
new successful reservation permits one authorized launch. Acknowledged
retries must reconcile before doing anything again. No launcher was enabled.

```powershell
$p = 'distribution/opencode/evaluation/p0'
python -B -m unittest discover -s $p -p 'test_*.py'
python -B "$p/history.py" reports/arena-18/ledger.json reports/arena-18-audit/evidence.json > original.ndjson
python -B "$p/history.py" reports/arena-18/ledger.json reports/arena-18-audit/evidence.json --corrections > corrections.ndjson
python -B "$p/accounting.py" campaign.sqlite --limit 4 ingest original.ndjson
python -B "$p/accounting.py" campaign.sqlite --limit 4 ingest corrections.ndjson
```

Run output redirections from a disposable directory or redirect to an
external path; use UTF-8 or ASCII (Windows PowerShell 5.1: `Out-File -Encoding ascii`
instead of `>`). `capture.py --opencode PATH --server LOOPBACK_URL --revision N`
uses the local CLI's normal authentication. Raw event streams, SQLite state,
invoice records and credentials belong outside the published worktree.

## 3. Oracle successor

**Before:** In a disposable PostgreSQL instance, explicit candidate `COMMIT`
left its table present after the old outer `ROLLBACK`. The next schema
failed with SQLSTATE `42P07`.

**After:** [oracle_v2.py](../../distribution/opencode/evaluation/p0/oracle_v2.py)
starts one fresh local-image PostgreSQL container per M2/M5 artifact, no
network or host mounts. It confirms that the target table does not exist
before applying DDL. It measures both the explicit error and surviving rows:
M2 overlap must fail `23P01`, point lookup must observe the half-open edge
and correction must leave the unrelated device alone. M5 must reject the
duplicate with `23505` **and** keep both timestamp-tied transitions.
An extension missing from the artifact is consequently visible, rather
than inherited from a previous candidate.

The eight preserved controls were reproduced and a self-committing M2
control was added. All nine classified as expected in randomized orders
`123` and `987`, 18 runs total, with identical criterion outcomes. Missing
GiST extension failed `42704`; permissive overlap, inclusive endpoint,
duplicate-accepting, and duplicate-accepting-plus-`COMMIT` all failed
their intended checks. Good artifacts, including valid DDL with explicit
`COMMIT`, passed in their clean instances.

M3 static reviews bind to the DDL SHA-256 and grade date/tenant layout, date
and tenant query predicates, and 90-day event-date retention independently
([frozen rubric](../arena-18-audit/rubric.json)). Submitted job JSON cannot
prove real BigQuery execution. `--check-authorized-job-metadata` reads two
**existing** BigQuery jobs/tables through `bq show` only, when the operator
supplies explicit authorization and a reviewed matched-load reference.
It checks provenance, noncached completion, equal query/parameters after
replacing only the table reference, matching schema/row counts, and the
actual partition/expiry/clustering settings before reporting bytes.
The reviewed load reference remains necessary because equal metadata
alone does not prove identical data. No BigQuery jobs were run or read
here, and no measured physical claim is made.

```powershell
python -B distribution/opencode/evaluation/p0/oracle_controls.py
python -B distribution/opencode/evaluation/p0/oracle_v2.py M2 PATH_TO_REVIEWED_ARTIFACT
python -B distribution/opencode/evaluation/p0/oracle_v2.py M5 PATH_TO_REVIEWED_ARTIFACT
python -B distribution/opencode/evaluation/p0/oracle_v2.py M3 PATH_TO_REVIEWED_ARTIFACT --static-review REVIEW.json
```

The `postgres:15` and `python:3.12.12-slim-bookworm` images used in the
controls were already installed. [Evidence](evidence.json) records
the actual PostgreSQL image digest and each control result. The PostgreSQL
successor is for reviewed synthetic artifacts in a disposable engine,
not a deployment or a replacement for the frozen historical oracle.
