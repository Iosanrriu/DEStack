# S17A — Offline multi-session capacity

**PASS through 10 independent native worker sessions**, with five fresh
replicates at each stage. Ten is the highest sustained concurrency in this
bounded experiment. The physical limit and capacity above ten remain untested.

| Roots | Verdict | Peak active / sends | Batch median (range), ms | Verified roots/s, median | Peak sampled memory / scratch, MiB |
| ---: | :--- | :--- | ---: | ---: | ---: |
| 1 | PASS, 5/5 | 1 / 1 | 940 (850–2,032) | 1.06 | 372 / 22 |
| 2 | PASS, 5/5 | 2 / 2 | 868 (844–1,029) | 2.30 | 382 / 23 |
| 5 | PASS, 5/5 | 5 / 5 | 1,163 (1,106–1,533) | 4.30 | 393 / 23 |
| 10 | PASS, 5/5 | 10 / 10 | 1,347 (1,192–1,693) | 7.43 | 408 / 25 |

Across the 20 normal replicates: 90 registered, active and completed roots,
90 arrivals, 90 physical mock sends, 90 durable completed receipts, no
failures, interruptions, denied admissions or unexpected containment. The
raw ledger retains native IDs, wire and artifact hashes, checkpoint markers,
attempts, resource samples and the dispatcher/P0 state separately. A dispatcher
completion and native archive are recorded through the existing lifecycle path;
P0's `created` reservation observation is not a second completion count.

### Occupancy and local limits

Each root used a **110-unit synthetic prompt bound** (mean and max 110) and a
10-unit generation reserve. Across the sweep the commitments were **9,900
prompt + 900 generation units**, summed over disjoint runs. The two pins'
effective input capacities were 1,000 and 2,000, with hard worker allocations
of 150 and 300. Prompt-only utilization of effective input was 11% and 5.5%;
allocation utilization including reserve was 80% and 40%, respectively.
Stage allocation p50 was 80%, 40%, 80%, and 40% in order; p95 was 80% at 5 and
10, and unavailable at 1 and 2. No stage had enough samples for p99. All 50
small roots produced proactive checkpoints and all 40 wide roots did not.
Provider usage at receipt was **unknown**. P0 fixture exposure was **USD 0**;
there was no provider billing or settlement observation.

The first clear throughput trade-off was **2 → 5**. Batch latency ranges
separated while throughput rose. The median first-send-to-release wait
increased from 19 to 94 ms, and the median release-to-last-observed-idle tail
from 56 to 160 ms. The scripted rendezvous and the post-release completion
path both contributed. Median admission moved only from 1.79 to 2.63 ms;
no evidence identifies SQLite admission, memory or scratch capacity as the
saturating component. The underlying cause of the post-release tail is
unresolved: this run does not isolate native scheduling, socket handling
and polling. The 5- and 10-root batch-latency ranges overlap.

At ten, the median time per root was 17.89 ms to provision/register,
2.74 ms to admit, 83.14 ms inside scripted transport including the rendezvous,
0.09 ms to verify, and 5.39 ms to mark terminal/archive. Proactive checkpoint
creation was 0.68 ms median (0.56–1.29 ms). These intervals need not sum to
end-to-end latency. Median sampled container CPU time at ten was 3.85 s per
replicate including setup and teardown. Cgroup memory includes the container
rather than only the OpenCode process; tmpfs occupancy is not disk I/O
pressure. Host contention, CPU throttling attribution, native compute-active
time and underlying disk I/O pressure were unmeasured.

### Bounded failure and recovery

| Control | Verdict | Observation |
| :--- | :--- | :--- |
| Exhausted shared budget, last-slot race | PASS | Four mixed-model arrivals, three sends. Exactly one of two contenders sent; the other got a persisted physical-attempt denial. The rotation control separately hit the cumulative token budget, with no fourth send. |
| Delayed response, interrupt, reopen | PASS | Three arrivals, one send. Native interruption persisted while the mock was in flight; reopening retained the commitment and P0's interrupted state. The mock later completed with unknown usage. Requests while held and after release added no sends. |
| Unregistered root, containment | PASS | A healthy turn sent before the unregistered root. The unregistered root and the next registered turn added no sends. The unchanged reopened seal passed execution-event v1 validation. The following independent rotation fixture still sent normally. |
| Supported rotation | PASS | Old archive, one recovered queued seed and a fresh continuation; exactly three total sends including the old root. Lost seed acknowledgement took 21.51 ms, recovery took 15.33 ms, and idempotent re-open took 2.64 ms. The rotation control used the supported default-model path. |

The interruption control verifies local state and mock receipts, not real
provider cancellation. The run-level seal intentionally stops further
admission in the affected fixture. No regression correction was needed.
The run took place against observer commit `b99084828a75758e851207e8a610ec310241a081`
after the separate [preregistration](preregistration.md) commit `35942f4`.
The [measurement ledger](measurements.ndjson) and [derived summary](summary.json)
are the evidence of record. Control records include the reopened attempt
inventory and, for the unregistered control, the validated decision event.

## Reproduce

From the review branch, use the [existing launcher](../../distribution/opencode/native_containment/run.ps1)
with the exact local Linux binary, cached container image and local Linux
CPython 3.11 wheelhouse from the [frozen protocol](preregistration.md).
The launcher must have access to Docker Linux containers. The observer's
resource counters are for the frozen cgroup v1 environment.

```powershell
$scratch = Join-Path $env:LOCALAPPDATA 'Temp/opencode'
$binary = Join-Path $scratch 'destack-s16b-evidence/package/bin/opencode'
$wheels = Join-Path $scratch 'native-containment-wheels'
$raw = Join-Path $scratch 's17a-reproduction.stdout'
$events = Join-Path $scratch 's17a-reproduction.ndjson'
powershell.exe -NoProfile -File distribution/opencode/native_containment/run.ps1 `
  -S17A -Binary $binary -Wheelhouse $wheels > $raw
$exitCode = $LASTEXITCODE
Get-Content $raw | Where-Object { $_.StartsWith('{') } | Set-Content -Encoding ascii $events
python -B reports/s17a-capacity/summarize.py $events
$exitCode
```

Keep the launcher exit code and stderr with the ledger. Reruns produce new
session IDs, canaries and timings. The fixed container bounds and contract
checks are in the launcher, `measure.py`, and the preregistration. Identifiers
in the ledger belong to synthetic fixtures; it contains no provider
credentials, raw wire bodies or checkpoint bodies.

## Historical comparison

The Dec 29 coordinator consumption audit (`consumption_audit.md`, local
SHA-256 `412dfe70d8482e8602ec6659f43e91f371bad37b21a8e03690622eaab5917b34`)
and this evaluation both distinguish overlapping sessions and repeated context
commitments from unique input. The audit's peak of nine uses overlapping
retained inference-step intervals (which can include tool work); S17A uses
client-observed submission-to-idle intervals and instrumented mock sends.
These are different overlap measures. The audit's provider-reported prompt
counts, cache categories, model window fractions and quota errors do not
calibrate the 110+10 synthetic envelope. No estimate of provider token
savings, subscription debit, price, or provider cancellation follows.
