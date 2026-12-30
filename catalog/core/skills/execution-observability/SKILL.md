---
name: execution-observability
description: Use this opt-in DEStack pilot to replay resource deviations, stalled progress, telemetry gaps and mandatory violations in observable executions. Requires external proof of progress and a trusted governance boundary for containment.
---

# Execution observability · pilot

Use explicitly for offline or synthetic validation. Live integration requires the
published governance event contract and a verified enforcement path. The
[detectors](detectors.py) return findings; they cannot dispatch, pause, cancel
or authorize an execution.

## Set the evidence and bounds

1. Identify the execution, its authorized sessions/actors and its terminal receipt.
   Freeze the acceptance criteria, workload cohort, units and normal variability
   before choosing thresholds. Measure a latency/throughput band only against a
   comparable workload. Keep limits on both elapsed seconds and eligible samples.
2. Use one ordered observer per execution and a trusted clock. Supply milestone IDs
   only after an independent assertion passes: a checked artifact, an accepted
   partition, a committed checkpoint or a validated state transition. A model's
   report, changed output, repeated read or count of calls proves no progress.
3. Use compact references and counters. Compare consecutive comparable samples.
   Use stable operation and result identifiers (including workload scope and
   relevant inputs). Preserve missing or conflicting data as such. Never replace
   it with zero, an empty acceptance set, or an assumed successful outcome.

## Act on evidence

- **`contain`** — report trusted hard context/execution exhaustion, unauthorized
  session/tool activity, invalid execution state, control bypass, or forbidden
  provider activity after a verified terminal boundary immediately to the trusted
  governance layer. Its mandatory limits preempt diagnostics. Require its
  enforcement receipt to claim containment. A retrospective finding describes what
  the policy would request.
- **`observe`** — start a diagnostic window only with positively verified
  headroom. End at the first configured time or sample bound, earlier if the
  signal clears, headroom is lost or a mandatory decision arrives. Use a trusted
  timer or heartbeat to reach the time bound even when input stalls. `review`
  closes the window and requests a human or trusted diagnostic decision; it does
  not authorize a retry. `resolved` means the observed signal cleared in time.
  `inconclusive` closes or reports an evidence gap with no reliable verdict.

Use the [change-with-evidence playbook](../../playbooks/change-with-evidence/PLAYBOOK.md)
for follow-up. Reproduce the symptom with the smallest fixture, then trace back to
the first incorrect decision or missing observation. Freeze the replay and
negative controls, write a failing regression before changing behavior, and
measure one hypothesis at a time. Keep a change only when the target improves
without weakening a mandatory or negative control. Persist evidence references,
test outcomes and unresolved alternatives; a detector finding is not a root cause.

## Reuse across workloads

| Workload | Progress evidence and comparison |
| --- | --- |
| LLM/tool orchestration | Verified criteria, retained-context estimates versus measured prompt counters, and canonical operation/result references. |
| ETL retries | Compare operation identity by dataset, partition and input revision, then result/status. A new validated partition or committed watermark breaks the streak. |
| Batch execution | Compare cumulative CPU/time/bytes to allowances for independently accepted work. Use startup allowance and compatible batch-size cohorts. |
| Stalled pipeline | Verify durable watermark movement; a trusted heartbeat with no new verified milestone enables the stall detector. Missing watermark telemetry yields `inconclusive`. |
| Latency/throughput | Use stable sampling intervals and a frozen upper/lower band for the workload; investigate continued deviations within bounded headroom. |
| Concurrency/after completion | Use the scheduler's authorized lease or run inventory and independent completion receipt; correlate observed starts/activity to the same execution. |

From this directory, `python -B synthetic_controls.py` evaluates labeled controls.
`python -B opencode_history.py PATH_TO_EXPORT` replays the approved local historical
export and returns aggregates only. This OpenCode adapter is retrospective; never
use it to interpret or send production governance events.
