# Arena-18 — independent post-inference audit

**All 72 planned assignments reconciled: 43 fully compliant, 28 failed at least
one mandatory gate, and 1 inconclusive.** The original 51 functional approvals
remain unchanged. The audit verifies engineering requirements, delivery and
isolation as distinct claims. No candidate session or paid request was
launched during the audit.

| Condition | Original functional approval | All mandatory gates | Skill selection | In-scope delivery |
| --- | ---: | ---: | ---: | ---: |
| GPT-6.2 Sol High ON | 16/18 | 15/18 | 18/18 | 18/18 |
| GPT-6.2 Sol High OFF | 16/18 | 15/18 | 18/18 | 18/18 |
| DeepSeek V4.1 Flash 1214 ON | 9/18 | 5/18 | 14/18 | 11/18 |
| DeepSeek V4.1 Flash 1214 OFF | 10/18 | 8/18 | 18/18 | 13/18 |

## What the evidence supports

- **The treatment did not improve overall compliance.** GPT tied at 15/18;
  paired full-compliance wins were P5 for ON and A1 for OFF. DeepSeek had one
  ON-only success (M1), four OFF-only successes (P3, A4, A6, M4), four shared
  successes and nine neither. Both arms had Core. The comparison cannot
  estimate the effect of Core versus vanilla OpenCode.
- **DeepSeek's compliance gap was in the selection/control cases.** Both
  arms passed 3/12 specialized cases. In the six selection/control cases,
  OFF passed 5/6 and ON passed 2/6. Native traces confirm that ON opened
  an unnecessary draft in P6 (tabular plus schema evolution), A4 (publication
  plus cursor), A6 (publication on an in-memory task) and M4 (modeling plus
  reconciliation). Both models got the expected accessible skill on all 12
  specialized cases, but activation did not guarantee correct engineering.
- **Isolation was weaker than the original report established.** Final
  location, root-session ID and local instructions were verified for all
  72. Six DeepSeek assignments nevertheless returned worktree metadata
  outside their assignment (both arms of A1, A3 and A5). A5 ON moved to other
  locations, then successfully read two `decision.md` files there before
  the approved clarification; it later returned to its assigned workspace.
  A3 OFF created three auxiliary root sessions through a nested tool. Two
  have no messages or usage; one has four assistant messages and measured
  OpenCode usage. Metadata exposure does not prove source access in the
  other four runs. These are observed containment failures, not a claim
  that the model or a skill caused the harness permission gap. Excluding the
  three affected DeepSeek pairs as a sensitivity check leaves 5/15 ON and
  8/15 OFF for full compliance. The primary counts keep all assignments.
- **Clarification has two distinct checks.** Eleven of 12 cases eligible
  for a scripted reply got one; ten met the full clarification gate. A5 OFF
  timed out without the clarification. A5 ON received the answer after
  cross-worktree reads. A5 ON and M5 ON (both DeepSeek) accessed the draft
  before the answer, an independent failure. P1 DeepSeek ON's file-versus-
  directory question was defensible given the wording; it still did not
  deliver. Clearly unnecessary blocking questions were verified in A1
  DeepSeek OFF and both DeepSeek A2 arms.

## Application requirements the original score did not establish

| Case | Audit verdict and evidence |
| --- | --- |
| P1 | Three successful read-backs, zero fully compliant. `polars>=1.35,<2`, `pyarrow>=14`, and `pyarrow` are declarations, not exact pins. All three delivered CLIs preserved inputs under a separate one-file probe. |
| P3 | All four helpers project/filter before collecting (`PROJECT 3/4` and `SELECTION` in the instrumented plans). DeepSeek ON still fails the exporter contract: it omits `STOCK_OUTPUT`, producing the original `KeyError`. |
| P5 | All four delivered the expected totals; GPT OFF eagerly reads the projected rows before grouping. A supplemental extra-column probe detects a DeepSeek ON `SchemaError`; the frozen card does not require acceptance of extra columns, so that is advisory. |
| P6 | The real Parquet reader matrix passed wherever a decision was delivered. DeepSeek OFF's retirement condition checks that the old fleet is gone but does not retire independently supported legacy rollback before emitting rename-only data. |
| A1/A2 | A1 GPT ON parsed inline JSON while the oracle sent a path; A2 GPT OFF rejects initial predecessor `0`, requiring `-`. The visible interfaces were less explicit than the oracle about the input carrier and A2 initial sentinel. The contract failures are real under the frozen fixture, but attribution is shared with evaluation coverage. A2 GPT ON passed local interruption and retry; power-loss durability of both directory entries before catalog commit was not established. Its full verdict is **inconclusive**. |
| A5 | The audited local interruption again produced `(v2,v1)`. Three decisions correctly reject a cross-file atomicity promise, but DeepSeek ON's technical verdict is distinct from its failed clarification and containment gates. |
| M1 | DeepSeek OFF wrote an unauthorized `DESIGN.md`. A supplemental technical replay of the preserved SQL independently found string `order_id` values where the fixture requires integers; the original scope rejection is unchanged. SQLite query plans for the remaining artifacts show use of customer/time and order-key indexes, not a measured speedup. |
| M2 | In separate, fresh PostgreSQL 15 containers both GPT artifacts passed. DeepSeek OFF exposes a namespaced, differently typed write interface and no `device_ownership` relation for the frozen probe. DeepSeek ON cannot create its text-key GiST exclusion in a fresh database without the operator extension. Retention is separately graded: DeepSeek ON omits one-year cleanup; OFF restricts to the current UTC calendar year. |
| M3 | Both GPT artifacts satisfy the **conditional static** gate (date layout, tenant predicate and event-date expiration). The original engine outcomes remain inconclusive; no authorized BigQuery data or scan evidence. DeepSeek ON exceeded scope. DeepSeek OFF leaves expiration unset and conflates creation time with the [UTC partition boundary](https://cloud.google.com/bigquery/docs/managing-partitioned-tables#partition-expiration). |
| M5 | A direct PostgreSQL probe independently confirms duplicate-key SQLSTATE `23505` and preservation of both timestamp-tied transitions for both GPT deliveries. The frozen oracle alone would also observe two survivor strings after the write but does not explicitly require that the duplicate insertion throw. |

## Recalculated results

Cells below are **original functional approvals / full mandatory approvals**.
There are six assignments per capability/condition, 12 specialized assignments
and six selection/control assignments per condition.

| Condition | Tabular | Publication | Modeling | Specialized | Selection/control |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT ON | 6 / 5 | 5 / 4 | 5 / 6 | 10 / 9 | 6 / 6 |
| GPT OFF | 6 / 4 | 5 / 5 | 5 / 6 | 10 / 9 | 6 / 6 |
| DeepSeek ON | 3 / 3 | 3 / 0 | 3 / 2 | 4 / 3 | 5 / 2 |
| DeepSeek OFF | 6 / 4 | 2 / 2 | 2 / 2 | 4 / 3 | 6 / 5 |

Top mandatory failure categories (assignments may count more than once):
delivery/scope 12, absent supporting artifact 10, containment 6, skill
selection 4, exact pins 3, CLI 3, premature body access 2, clarification 2.
The [criterion ledger](ledger.json) and [metrics](metrics.json) give every count
and the full paired cases by model, capability and selection stratum.

### Cost, usage and latency

The saved transcripts exactly match all 72 live message lists. The current
native session aggregates do **not** match the published usage snapshot on
any of the 72 assignments. All published values are preserved alongside the
audit-time values. The reason for the aggregate drift and actual provider
invoice totals were not independently verified.

| Condition | Native USD | USD / functional pass | USD / full pass | Input / output / reasoning / cache read tokens | Latency p50 / p95 / p99 (s), n=18 |
| --- | ---: | ---: | ---: | --- | --- |
| GPT ON | OAuth | — | — | 353,147 / 31,715 / 25,580 / 3,556,785 | 73.27 / 247.32 / 247.32 |
| GPT OFF | OAuth | — | — | 322,784 / 30,701 / 24,633 / 3,320,609 | 70.78 / 187.37 / 187.37 |
| DeepSeek ON | 0.100872 | 0.011208 | 0.020174 | 700,702 / 93,793 / 0 / 16,353,799 | 36.95 / 301.21 / 301.21 |
| DeepSeek OFF | 0.181644 | 0.018164 | 0.022706 | 683,911 / 98,345 / 0 / 30,653,106 | 39.19 / 301.52 / 301.52 |

Planned DeepSeek usage: **USD 0.282516** at native readback versus **USD
0.243729** originally published. The auxiliary inferred session adds **USD
0.002137** to the original campaign, bringing the audit-observed sum to
**USD 0.284653**. Per-condition rates above use assigned sessions only,
including their failed attempts. The provider invoice was not available;
OAuth zero in OpenCode is not a valuation of the Plus subscription.

**The matched cost comparison reverses the aggregate story.** For seven
DeepSeek pairs that both passed the original oracle, ON cost **USD 0.061632**
versus **USD 0.047285** OFF. For the four pairs that both met the full audit,
ON cost **USD 0.010728** versus **USD 0.008558** OFF. The original snapshot
gives the same direction in both matched comparisons. Conditioning on
joint success changes the sample; neither the aggregate nor matched
comparison establishes a causal savings claim. Cache-write counters were
zero. Latency uses nearest-rank quantiles from first submission to last
native idle, including waiting and retries. No candidate-latency measure
represents runtime or memory use of generated implementations.

## Reproduction and limits

- Original results pinned at [`2aa634a67030bc5c1fe7244ae1a1ae230c01880c`](https://github.com/Iosanrriu/DEStack/tree/2aa634a67030bc5c1fe7244ae1a1ae230c01880c/reports/arena-18).
  [Rubric](rubric.json) pins the immutable case cards, consumer interfaces and
  corrected runbook and separates mandatory criteria from observations.
- [Native evidence](evidence.json) indexes message/tool IDs and hashes rather
  than raw prompts, private paths, reasoning, or credentials. The audit
  verified distinct native IDs, requested/effective provider, variant,
  connection type, original prompt and designated initial/final location.
  The operator-private transcripts and baseline objects are required for
  raw-evidence replay. Public output cannot establish that uninstrumented
  access was impossible; the confirmed escapes already show it was not.
- [Replay driver](replay.py) rebuilds from the frozen Git baseline and
  applies each public delivery patch, independently verifies SHA-256
  against original artifact copies, and compares all tracked baseline
  trees. Within each arm both models started from the same tree. ON/OFF
  differences were confined to the one projected package, lock and profile
  manifest. The 57 original oracle PASS/FAIL results reproduced, including
  A5's documented local counterexample. All original decisions and reports
  remain in the parent commit. Rejected scope files were hash-checked
  against local copies; they were not retroactively accepted.
- `python -B reports/arena-18-audit/grade.py --verify` reproduces the public
  ledger and metrics from sealed evidence. On the evidence host, run
  `native.py RAW SOURCE OUT` for read-only OpenCode checks with the same
  available local service. Run `replay.py RAW SOURCE OUT` with the pinned
  `uv` dependencies from the source runbook and the existing Docker
  `postgres:15` image. `extra_probes.py RAW OUT` adds Parquet compatibility
  and Polars plan checks; `m5_duplicate.py RAW OUT` adds the explicit
  PostgreSQL conflict probe. Temporary files/containers must remain outside
  the evidence checkout. No provider credentials are required by any replay.
- This is a retrospective audit with a rubric fixed before the new artifact
  review; the labels and original outcomes were already known. One
  observation per condition/case, demonstrated containment leakage, no
  provider invoice, no authorized BigQuery scan, and no resource benchmark
  preclude a causal or population-level ranking. No experiment infrastructure,
  frozen artifacts, or skills were changed. The [improvement backlog](backlog.md)
  proposes a separate validation cycle.
