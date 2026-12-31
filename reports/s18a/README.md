# S18A | Loyalty engineering benchmark preregistration

**Decision: ready for offline operator review. No experimental result or live
launch approval.** The four synthetic contracts and their offline grading
controls are separate from the 36 frozen S11 assignments. The proposed live
screen is 20 assignments on one pinned model, with an optional eight-assignment
extension. Implementation comparisons use a separate matched protocol.

| Change-control record | Value |
| --- | --- |
| Verified remote `main` at design start | `63b40065d0e1d9aa5338b1636778379f38f1138e` |
| Branch and scope | `review/s18a-loyalty-benchmark`; `reports/s18a/` |
| Acceptance for this unit | Typed oracle rejects exactly the preregistered defect criteria, accepts known-good and equivalent controls in both replay orders, preserves missing evidence as inconclusive, and reproduces fixture inventory and evidence |
| Stop | Publish one review branch and verify its remote ref. No candidate implementation, employer access, model calls, paid work, or skill promotion. |

## Evidence and reuse

- [S11A](../s11a-benchmark.md) supplies the A/B/C definitions, matched assignment,
  blinded grading and bounded launch protocol. [S11B](../s11b/README.md)
  supplies exact typed comparison, criterion aggregation and trace semantics.
  The executable replay imports `probe.exact`, `probe.result`, `score.aggregate`
  and `score.selection` unchanged. Only selection uses the S11B A3/A6 routing
  predicates, for the same package and respective positive/negative trigger.
  No S11A slots, model profile, criteria or treatment records are amended.
- The [Arena audit](../arena-18-audit/README.md) reported 51 original functional
  approvals and 43 full approvals out of 72, six foreign-worktree metadata
  exposures, and usage readback drift on all 72. Both audited arms had Core.
  S18A therefore keeps vanilla explicit, uses typed public read-backs and
  independent effect witnesses, verifies actual dispatch/containment and seals
  artifact grades before joining treatment traces. Historical results are
  neither controls nor evidence that the loyalty cases favor a model.
- [PStack Investigation](../../docs/routing-guide.md#cross-session-investigation)
  and [S12B](../s12b/README.md) supply dependency identities, competing causes,
  a separately frozen oracle and an isolated intervention. Comparable
  unaffected runs and unrelated defects must stay distinguishable.
  The repository's `destack-mode` and `change-with-evidence`, PStack laziness,
  verifiable units, context discipline, idempotency, shared-state discipline,
  behavioral verification, benchmark checklist, Arena framing and Eval
  blinding govern the design. Reuse the S11/P0 execution and evidence paths
  before considering new infrastructure.
- Canonical Core discovery has no authorized domain package for the current
  design task. The existing data replay lab is a fixed teaching exercise.
  For a *later* C arm, provisionally select the existing S11 publication
  draft `data-engineering.skill.atomic-job-publication`, pinned to
  `d5174260a141f91b5e7afe84cea8b6f8a4ad478e` package tree
  `e81b6aa688522dc51a781e34a93b19500c572b9f`. Its trigger is a complete
  reader-visible release and interrupted publication recovery. Its exclusions
  cover read-only transformation and replay without a reader-visible commit.
  S11's staging-only exposure procedure does not authorize S18A. Require
  explicit operator approval of this exact package and staged bytes.
  Accrual and redemption are positive engineering cases with Core coverage;
  publication guidance does not apply to either. Leave those C cells absent.

## Cases and grading

The [public contract](contract.md) defines boundaries, invariants and caller
interfaces. [Small inputs](fixtures.json), [literal expected observations](expected.json)
and the [RED map](control-plan.json) are separate from the
[control implementation](controls.py). Expected results are expressed as
typed snapshots and permitted outcomes without importing the reference
control or depending on candidate code. The constants were set before running
controls. The count-duplicate control exposed a second predicted-by-contract
failure on the replay probe during calibration; the final map freezes both
failures. No candidate outputs were observed in calibration.

| Case | Mandatory observations | Deterministic workload and fault probes |
| --- | --- | --- |
| Accrual | Exact partner/event grain, latest absolute award, quarantine for conflicting old revision and cross-account key, typed zero/empty, replay with identical results | 4 fixed permutations; inject `before_commit`, reopen from another worker, read and retry twice. Load: 1k/10k distinct events, four partners, 128 accounts, 20% exact retries, 25% late lower revisions and 5% conflicting late rows. |
| Redemption | Winner and decline tied to request IDs, no duplicate debit, rollback and commit-without-reply recovery, independent account, exact spend and empty balance | Run hot race in both barrier release orders from separate workers. Witness both calls outstanding before either returns. Also run same-ID contention, independent-account progress and an after-commit restart. Load: 1k/10k unique requests, 20% retries, 50% hot account, one/eight workers respectively; join all unique request outcomes to balances. |
| Publication | Old complete view until receiver commit, receiver may lead local acknowledgement, immutable payload, stale predecessor rejection, one logical effect per epoch, replay and next release | Partial row accepted then ACK lost; commit dropped before effect; commit applied then ACK lost. Kill/reopen publisher between phases; read local and receiver state separately. Also exercise reversed row delivery, stale resume after a later release, and conflicting receiver content. Load: four successive epochs, 1k/10k rows per epoch, scripted faults and fresh starts. |
| Label | Exact mapping and zero external effects | Six explicit strings, repeated at 1k/10k calls. No state or failure recovery obligation. Use an external side-effect witness and the S11 negative selection pattern. |

The [workload generator](workload.py) writes canonical NDJSON with no RNG.
For accrual verify every final balance against eight points per nonquarantined
event at its account, and quarantine keys are exactly indices divisible by
20. For redemption the hot account approves exactly `N/4` of its `N/2`
requests, the rest decline; every cold-account request approves and each final
balance decreases by the count assigned to that account. Under contention,
check request identity and histories for legal ordering, not a fixed winner.
For publication independently calculate the visible value of every row as
`(index+epoch) mod 17`, verify one receipt per epoch and row, and verify each
snapshot matches one whole epoch. The timed load faults affect the first row
and epoch-2 commit; repeated deliveries must preserve all stated counts.
No stage or architecture is awarded credit by name.

### Offline evidence and native checks

Run from the repo root with Python 3.11:

```sh
python -B reports/s18a/verify.py verify
python -B reports/s18a/verify.py replay
python -B reports/s18a/workload.py accrual 1000
```

`replay` grades each control in a new Python process in forward and reverse
order. [Evidence](evidence.json) records hash-bound observations, each named
criterion, workload digests, and selection controls. Eight good or alternate
controls must pass all artifact criteria; 16 defective controls must fail
exactly the frozen criteria. A descriptor or denied read alone passes the
negative control; delivered body or reference fails; missing trace is
inconclusive. The verifier also accepts a trusted normalized observation
file with `grade CASE FILE` (0 pass, 1 fail, 2 inconclusive). Each key takes a list of observed trials, four
for the accrual permutation criterion and one for other criteria. A verified
missing result fails the public execution gate; a missing witness alone is
inconclusive. The offline state simulations and deliberate observation
mutations calibrate the oracles; they do not attest concurrent native
processes, transaction behavior or real interruption.

Before opening a live allocation, use S11B/P0 staging and isolation on the
final native probes. Seal candidate bytes and protected inputs, use fresh
workers/state/receiver per trial, and capture command/reply, pre/post state,
receipt history and barrier/kill events independently. Keep the control
channel inaccessible to candidates except the narrow fixture interface.
Build a receiver adapter and native collector against the public contract;
exercise both legal race winners and the extra cases in the table, with a
known-good and an independently defective native artifact per fault before
generating any candidate. For the competing writes record call and return
intervals and verify a legal serial history for the small probe; for load
check all outcomes and separately sample overlapping histories. A row or
transaction denied merely due to a broken fixture is inconclusive. Seal RED
and GREEN logs for the real fault seams before candidate grading. No
simulated checkpoint earns native recovery credit.

Use S11's three dimensions: **functional** = required interface and expected
normal reads/replies; **engineering-only** = functional plus invariants,
faults/recovery, protected inputs, delivery scope, and sealed artifact
review; **full compliance** = engineering-only plus selection and governed
execution. Apply `fail > inconclusive > pass` across applicable criteria.
Known missing files, scope violations and actual invariant breaks fail;
unverified probe, isolation, review or trace cannot pass. Capture native
observations and evidence locators by criterion. A blinded reviewer checks
only (1) documented boundaries match execution and (2) bounded, justified
resource and compatibility assumptions; simpler valid implementations pass.
Do not use model judges. A/B owe no specialist read; C publication requires
the pinned body, C label requires abstention. Trace delivery by origin and
seal; self-report and descriptor listing do not count.

## Experiment matrix and decision rules

Each assignment is a fresh root with identical request, workloads, evaluator,
scope, runtime and governance. A is vanilla OpenCode `build` with governance
only; B adds Core; C adds only the authorized publication draft to B. Pin
Core/projection recipe to the S11 source above and use the verified base's
governance with exact launch settings sealed separately. Exclude personal
instructions, other experiments, credentials and cross-root access. Use
neutral paths, no treatment labels, no scripted replies, no fallback.

| Question | Matched conditions | Allocation |
| --- | --- | --- |
| A. Guidance | M1 `openai/gpt-6.2-sol#high` via OAuth: A/B on all four cases, C on publication and label only | Two fresh repetitions, 20 roots. First pass accrual `AB`, redemption `BA`, publication `BCA`, label `ACB`; reverse case and within-case order for pass two. |
| B. Model | M2 `openrouter/deepseek/deepseek-v4.1-flash-1214#none` versus M1, identical B on publication and label | The optional crossed extension adds M2 B/C on those two cases, two repetitions, eight new roots. Report the B contrast and C−B within each model. |
| C. Implementation | Sealed incumbent vs independently developed proposal, same workload and fault suite, same host and tuning policy | No roots. Capture incumbent first on the frozen protocol. Then six paired repetitions per scenario/configuration, alternating which runs first. No simulated control substitutes for the incumbent. |

If the cross is approved **before** launching any M1 slots, interleave all
four publication/label model-by-guidance cells in each of their matched
blocks. For the B/C sub-block use `M1B,M2C,M2B,M1C` for publication and its
reverse for label, reverse each in repetition two. Run A just before the
sub-block or just after it, rotating order across the two cases and rounds.
An M2-only later batch is descriptive; rerun contemporary M1 B/C before any
model or interaction claim if the two models were not interleaved. The cross
can detect whether the paired C−B result changes by model in this panel;
it does not isolate provider effects or prove population-level interaction.
Pin and attest OpenCode binary, provider route, exact model/variant and
settings; report opaque provider revision or tokenizer differences. The
[S16B mock evidence](../native-opencode-containment/s16b-mixed-model.md)
does not prove real-provider parity.

**Quality threshold.** For each guidance or model contrast, count a win
as pass versus fail within a valid matched block. Require a same-direction
win on both repetitions of at least one positive case, in both full
compliance and engineering-only, no functional/full-compliance loss on any
matched case, and clean negative controls with no new mandatory violation
or repeatable intervention/resource harm. Assess the reverse threshold for
incumbent/comparator superiority. Count every assigned slot, unstarted slots
included; display clean paired analysis separately. Do not replace timeouts
or drop selection failures. Wrong model, parity, containment, or unplanned
help invalidates the matched block for attribution; stop on a common control
failure. Ties on a limited panel judge the panel only.

**Implementation threshold.** Predeclare primary end-to-end metric:
accrual p95 ingest-to-correct-visible reconciliation at the 10k event stream;
redemption p95 ingress-to-durable decision at 10k/eight workers;
publication p95 staging-to-confirmed complete snapshot at 10k rows and
recovery time as a guardrail. One claimed contrast per case. Correctness and
recovery gates must all pass, and no protected contract may weaken. A
performance win needs all six paired deltas in the same direction, median
gain at least 20% relative to the incumbent, and median absolute paired
gain greater than the larger within-arm run range. Each guardrail's median
must stay within 10% of the incumbent in the adverse direction; any
reproducible guardrail loss outside 10% and the run range blocks adoption.
Use the mirror threshold to identify incumbent superiority. For a verified
correctness fix, incumbent must fail the intended criterion on identical
setup and the change must pass it without weakening other guarantees;
performance/resource guardrails still apply. The negative control must stay
correct and side-effect free; it makes no latency claim.

| Decision | Prespecified interpretation |
| --- | --- |
| Verified improvement | Clears the quality or implementation threshold, required controls and attribution checks. Consider confirmation or adoption review only. |
| Equivalent behavior, no meaningful improvement | All mandatory observations match in complete valid comparisons. For a runtime claim only, all six paired primary and guardrail differences must also fit ±10% of the incumbent with within-arm ranges at most 10% of its median; otherwise say no verified gain or inconclusive. Keep incumbent. |
| Existing baseline superior | Incumbent clears the mirrored threshold without an offsetting mandatory loss. Retain incumbent. |
| Proposed solution introduces a regression | Same-condition repro shows a new mandatory violation or a reproducible guardrail loss beyond the rule. Reject the proposed change even if another metric improves. Report all observed losses. |
| Inconclusive evidence | Missing/invalid mandatory evidence, nonrepeatable wins, mixed directions, unbounded costs, or variation/windows too wide to distinguish a material difference. Defer. |

Promotion requires separately approved confirmation on a fresh positive and
the paired negative with the same repeatability and no unresolved adverse
effects. An implementation adoption recommendation also needs a verified
incremental change, operating fit, and a net benefit after migration,
downstream work, and rollback costs. Complexity is neither a success nor
failure metric unless it violates a stated resource or scope limit.

## Measurement and operating envelope

For implementation work, pin CPU, memory, storage, OS, runtime/dependencies,
cache condition, reset and warm-up protocol, clients, timeouts, input hashes
and fault schedule. One untimed warm-up on a separate state followed by fresh
state for every measured trial. Accrual uses one ingest worker; redemption
uses one worker at 1k and eight at 10k; publication uses one publisher with
one independent reader and a separate fake receiver. Use a fixed closed-loop
client policy; report offered/completed counts and load-generator headroom.
Use the same monotonic observer clock for durations. For each run report
correct completed work, rejections by reason, timeouts/errors, throughput,
p50/p95/p99 with nearest rank and sample counts, CPU time, peak RSS, durable
bytes and read/write bytes, queue/retry counts, and time to convergence
after a fault. For publication four epoch latencies per run do not establish
tail behavior; show raw samples and the bounded nearest-rank order statistic.
Do not compare failed work as a cheap success. Use a 60-second wall limit per
trial including recovery; a workload exceeding that on both sides calls for
operator review, not a quiet workload change.

| Case | End-to-end clock | Relevant stage clocks and work witnesses |
| --- | --- | --- |
| Accrual | Delivery starts to correct reconciled read; also total drain and replay | Admit/validate, durable accept, reconcile/read; observed input and committed key counts |
| Redemption | Call starts to durable decision observed, including retries | Queue/contend, decide/commit, response; exact approved/declined IDs, rollback and committed debit counts |
| Publication | Stage ingress to local confirmation of complete receiver snapshot | Stage, transfer, receiver commit, confirmation; bytes, calls, unique receipts and old/new snapshots; recovery starts at restart after injected interruption |
| Label | Entire helper call batch | Function call only; verify outputs consumed and no external effects. Diagnostic timing only |

Use stage instrumentation on both sides where feasible without changing
behavior. Otherwise use separately instrumented diagnostic runs and keep
them out of performance claims. Report stage share of the user-visible path,
the observed limiter from a separate profiler run, and measurement spread.
Do not infer runtime quality from session duration or a query plan.

Track model wall time, admitted attempts and the token-category vector,
settled billing and outstanding reservations separately from implementation
runtime. Include failed slots and auxiliary usage in accounting; give costs
per accepted artifact and matched joint-pass pairs with denominators. Use
P0 receipts, inventory, terminal readback and provider settlement as eligible;
unknown spend is not zero. As in S11, a repeated time/resource adverse
signal on matched joint passes is material if the smaller absolute delta
exceeds 20% of comparator median and both within-arm ranges. Two repeats can
flag overhead but cannot establish a resource-only win; require at least
five per condition and a measured limiter in a new authorized run.

Planning ceilings, not authorization:

- 20 roots, or 28 with the prospective cross, serial; 300 seconds, 20
  admitted sends and at most 300k conservatively reserved units per root,
  subject to stricter P0 limits. Maximum 100/140 session-minutes, 400/560 sends,
  and 6.0M/8.4M reserved units. Reserve complete blocks. Budget roughly
  another 4–6 operator-hours for setup, grading and accounting. No paid path
  approved; attest quota and route, or do not start. A future M2 charge needs
  explicit separate approval and pricing evidence.
- Implementation sizing: three positive cases × two sizes × normal/fault
  profiles × 12 timed runs = 144 timed runs, up to 2.4 machine-hours at the
  60-second cap, plus 24 timed label runs, warm-ups, and fault/limiter
  profiling. Plan one isolated Linux runner with 4 vCPU and 8 GiB RAM,
  pinned container/runtime and local disk; budget half a day of operator
  time after the adapters are ready. Exact performance caps and capacity
  are planning assumptions for synthetic data.

## Authorized future repository comparison

This is the methodology reference for [issue #12](https://github.com/Iosanrriu/DEStack/issues/12).
The owner comment says, “measure the current flow first, and keep it unless
the candidate shows a material net improvement.” Apply that rule only after
express owner and operator authorization for the repository, refs, data,
environment and permitted publication. [Issue #10](https://github.com/Iosanrriu/DEStack/issues/10)
is the related future capacity/fault gate. No employer system, code or data
is needed to reproduce this review.

1. In an authorized isolated replica, document the real incumbent's consumer
   contract, effective configuration/dependency IDs, operating workload,
   guarantees and materiality threshold. Freeze those and the fixture/observer
   before candidate work. Measure the incumbent first. Map synthetic hazards
   to supported entry points; record where the replica diverges from reality.
2. Run the incumbent and proposed change, including the proposed new failure
   control, against identical sanitized inputs, configuration, fixtures,
   clock/workload, independent oracles, interruption and recovery conditions.
   Hold setup and tuning constant or label results configuration-specific.
3. Attribute a result to a named diff/hypothesis using the S12 paired
   intervention: rerun incumbent plus only that change and candidate with
   it reverted (or a minimal leave-one-out), alongside an unrelated failure
   and healthy control. Bind runs to artifact, dependency and input IDs.
   Competing causes include oracle error, lost work, configuration and
   transport effects. If the effect cannot be isolated, mark attribution
   inconclusive even if the aggregate comparison is repeatable.
4. Keep private inputs, code and raw evidence inside the approved environment.
   Report only authorized sanitized findings, operational costs and
   retain/modify/reject/defer decision. Any production test, spending or
   rollout requires separate approval.

## Operator gate

Review case boundaries, candidate-facing export, proposed draft exposure,
matrix and materiality thresholds. Remaining launch work: freeze exact
workspace/launch manifests, implement and validate native probe adapters and
real fault witnesses against predeclared defects, attest effective prompt/tool
parity and isolation in the real launch profile, verify cancellation and
settlement, and approve reservations and model access. Complete issue #12's
supervised-governance prerequisites. Offline fixture readiness is not provider,
runtime, performance or employer-repository readiness.
