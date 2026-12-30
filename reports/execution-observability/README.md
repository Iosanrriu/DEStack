# Execution observability pilot — validation

**Offline workflow verified. Shared governance integration is blocked on the
published event contract.** The [skill](../../catalog/core/skills/execution-observability/SKILL.md)
can be explicitly selected as `core.skill.execution-observability` for a
consumer projection. It remains a pilot.

## Scope and verification

Base `e11a114982639195a7096e3988050646f52b6eaa`; branch
`pilot/execution-observability`. The scoped changes are the skill directory,
its regression test, this report, and the regenerated catalogue views. The
baseline had no observer or published shared contract. Stop after checking
the offline pilot and verifying the remote ref. The dispatcher, accounting,
containment and P0 admission remain owned by governance.

Sources reviewed: [context governance at `9cffc55`](https://github.com/Iosanrriu/DEStack/tree/9cffc559badcc8ebfef26ed00e119985532cf1cf/reports/context-governance),
[P0 remediation at `f1ff6de`](https://github.com/Iosanrriu/DEStack/tree/f1ff6deb99f53e124cb01174fc12d6fba4ccb0c0/reports/arena-18-p0)
and [Arena-18 audit at `49b6126`](https://github.com/Iosanrriu/DEStack/tree/49b612677adde95a8639ea2941bfa899283242cd/reports/arena-18-audit).
The local PStack originals were selected through DEStack's routing guide:
guard the context window, sequence verifiable units, boundary discipline,
model the domain, foundational and first-principles design, type-system
discipline, fix root causes, prove it works, test behavior, explain the
number, encode lessons in structure, and TDD. The pilot uses the
investigation and hill-climbing practices through bounded observation,
a frozen oracle and one test-first change per checked unit. Validation
used local Python and Git; no candidate inference or provider request.

## Reproduce

Run from the repository root with Python 3.11+:

```powershell
$pilot = "catalog/core/skills/execution-observability"
python -B "$pilot/synthetic_controls.py"
python -B -m unittest discover -s tests -p test_execution_observability.py -v

# Optional: point to the authorized local export directory.
$env:DESTACK_CONSUMPTION_AUDIT = "<private export directory>"
python -B "$pilot/opencode_history.py" $env:DESTACK_CONSUMPTION_AUDIT
python -B -m unittest discover -s tests -p test_execution_observability.py -v
```

The private replay test skips when the environment variable is absent. The
synthetic history-boundary test runs in either case. The original filenames
and observed SHA-256 values were:

| Input | SHA-256 |
| --- | --- |
| `inference_events.jsonl` | `c4f37c38bb68ce925ca2990ba2a069b530a2a5c7913b06ddae65568754231db6` |
| `sessions.json` | `6174cf191ff8fa340f0989f4ef67f234c44903c315f5e2e94a9d785d96021bf9` |

Hashes matched before and after replay. A separate local pass over the
export resolved repeat links and counted adjacent runs without calling
the detector; all 328 maximal runs had length one. `git show -s` verified
the two anchor commits and their timestamps. The context and warming
counts also match the pinned governance replay.

## Criterion-level results

| Criterion | Evidence |
| --- | --- |
| Legitimate increasing context | `normal_growth`: no finding. Historical coordinator: verified Arena results publication and independent audit commits, mapped to steps 166 and 219. |
| Excessive but productive results | `productive_but_large_results`: verified partition accepted during the volume episode; observation at 0 s and review at 5 s, no containment or retry finding. Historical estimated retained tool context passed 100,000 tokens and ended at 264,398; seven separate `>25,000` result-character spikes resolved within their windows. |
| Repeated operations without progress | `repeated_merge_without_progress`: third identical operation/result opened at 2 s, review at 3 s. Changed results and newly verified work are regression controls. The coordinator's 15 exact-repeat references resolved among 328 operations, with **zero retry findings**. |
| Temporary vs. persistent deviation | `transient_latency` cleared at 4 s with no review. `persistent_low_throughput` reached the four-sample limit and requested review at 3 s. |
| Hard limits and authority | `hard_limit_during_observation` and `unauthorized_concurrent_session`: same-sample containment requests; the hard limit took precedence over the open window. Unit controls exercise all six trusted violation categories. The historical 125,000-token prompt-only simulation first crossed at step 53; the 100,000-token checkpoint was crossed at step 40. Three auxiliary roots were classified from audited inventory. |
| Activity after completion | `provider_after_terminal`: active provider work before the verified terminal boundary is a negative control, activity after it requests containment immediately. Historical strict post-success/idle timing matched 476 start rows and 70 failed rows, out of 532 starts and 70 failures; 76 schedule rows are separate. |
| Missing or contradictory telemetry | `missing_latency_at_deadline`: inconclusive at 5 s, no review or containment. Regression controls cover missing fingerprints/progress, contradictory clock/counters, incomplete acceptance history, and capture end. Three historical coordinator steps lack prompt measurement. |
| Stalls and consumption per accepted criterion | `watermark_stall` requested review after 4 s of observed lack of new progress; `spend_without_new_acceptance` requested review at the first unit past its allowance at 2 s. Duplicate acceptance IDs do not earn more allowance. |

Across 11 fixed synthetic scenarios (17 expected findings), the executable
oracle reported **0 false-positive findings, 0 misses, 0 timing mismatches
and 0 unnecessary interventions**. Containment decisions arrived in the same
sample (0 s); the longest review delay after the observed trigger was 5 s.
Stall latency includes the separately configured 4 s required to reach its
trigger. These numbers measure decisions against fixture labels, not host
dispatch/enforcement latency or population error rates. The scoring negative
control detects a late response and an unnecessary review. Historical data
has no exhaustive independent label set, so no historical precision/recall
rate is claimed.

## RED / GREEN checkpoints

Each row was tested before implementation, then committed and checked on the
clean commit. To reproduce a RED in a disposable checkout, use the listed
commit's parent and apply **only** that commit's diff to
`tests/test_execution_observability.py`. Run the targeted tests above; run
the full commit for GREEN. The extra telemetry edge RED came after the first
telemetry patch and before its final fix.

| Acceptance increment | Observed RED | GREEN commit |
| --- | --- | --- |
| Same-sample mandatory decision and verified terminal boundary | 2 errors: no `detectors` module | `ca733d3` · 2 targeted, 32 repository tests |
| Bounded soft windows, expiry, headroom and precedence | 3 errors: no `Metric` input | `5b66685` · 5 targeted |
| Identical pairs, externally verified progress and proportional allowance | 3 errors: progress policy arguments unsupported | `a187b3e` · 8 targeted |
| Honest handling of telemetry gaps, order and capture end | 11 failed assertions and 1 missing `finish` error. Edge RED separately exposed false post-terminal classification after export end and false persistence across a gap. | `f58ae8f` · 14 targeted |
| Separate historical adapter and control against replay overclaim | 2 errors: no `opencode_history` module, with the private fixture available | `0446eb6` · 16 targeted including private replay |
| Independent labeled oracle and score sensitivity | 2 errors: no `synthetic_controls` module | `c2583dd` · 18 targeted, CLI oracle passed |

## Integration and limits

- The observed remote `governance/context-execution` head at validation was
  `9cffc559badcc8ebfef26ed00e119985532cf1cf`; no shared versioned
  execution-event contract was available. `Observation` is an in-process
  input, not a serialized format. `opencode_history.py` consumes only the
  frozen export shape. No live mapping, enforcement-hook coverage or P0
  readiness is inferred.
- In live integration, bind only to governance-attested identity, violating
  preflight/execution decisions, completion receipts, observed activity and
  authorized headroom. The owner must provide a trusted clock/timer and
  heartbeat, a stable sampling protocol, canonical signatures and a stop or
  cancellation receipt. This pilot has no scheduler. Use ordered samples
  within one execution and one consumption epoch; settle resets and late
  events before handing samples to it. Externally reconcile an incomplete
  milestone stream before using a new observer for consumption ratios.
- Terminal status in the replay is a proxy: successful outcome plus both
  native idle and last retained inference times. Warming log starts and
  failures can refer to the same underlying attempt. The 70 failures
  establish observed rejections, **no subscription quota debit is
  verified**. There is no exhaustive transport retry, warming-usage, or
  billing evidence. The absence of an adjacent loop in the retained
  coordinator tools does not exclude hidden activity, alternating loops,
  or uninstrumented progress. Retrospective metrics inspect the whole
  record independently of the simulated hard stop.
- A historical result-character spike is not a byte count or input-token
  measurement. Retained tool-context estimates are distinct from measured
  prompt counters. No generation reserve, cost savings, production
  threshold calibration or causal P0 attribution was inferred.

**Follow-up acceptance:** Once governance publishes the contract, pin its
version and replay the 11 labeled scenarios through its actual adapter and
the trusted dispatch/stop boundary with a local transport. Require 0 missed
mandatory decisions, 0 fixture requests admitted after a mandatory block,
0 interventions on normal growth or resolved transient controls, and a
receipt in the mandatory event's processing step. Require positive
uninterrupted delivery and explicit `inconclusive` results for missing,
contradictory and incompatible-version evidence. Reproducing the same verdicts
from a clean checkout is required before proposing any live pilot; P0 gates
still apply.
