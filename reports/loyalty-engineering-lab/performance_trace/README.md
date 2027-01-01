# S21C | Recovered Loyalty execution trace

Recovered both `late_older` replicas from a single S20B.5 writer. Across six
commands, launcher wall time was **58.758440 s**, of which **6.861324 s** was
inside dbt's recorded task timers. The remaining **51.897116 s** spans several
boundaries. Its component-level causes are unresolved.

## Measurement boundaries

All values below are seconds. The first-log marker is `Running with dbt`.
The task duration is `elapsed_time` from each retained `run_results.json`.
Task end is approximated by that artifact's generation time. Task start is
inferred by subtracting the recorded task duration. The independent
master-connection marker is within 3 ms of that start in these captures.
The last column is monotonic launcher time minus the civil-clock parent
bracket. Add it to the preceding four intervals to reproduce launcher wall
time (allow 2 µs at source precision for rounding).

| Replica / command | Launcher wall | Before first log, unattributed | First log to inferred task start | dbt task | Inferred task end to parent return, unattributed | Clock difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 seed | 11.753049 | 5.284792 | 5.141577 | 0.876137 | 0.450802 | -0.000259 |
| 1 run | 9.226955 | 5.424805 | 2.067499 | 1.367190 | 0.368087 | -0.000626 |
| 1 test | 8.672314 | 4.945673 | 2.193901 | 1.150980 | 0.381705 | +0.000055 |
| 2 seed | 10.994648 | 4.889855 | 4.693697 | 0.953547 | 0.457350 | +0.000199 |
| 2 run | 9.012359 | 5.314923 | 2.025388 | 1.314733 | 0.356958 | +0.000357 |
| 2 test | 9.099115 | 5.154534 | 2.315023 | 1.198737 | 0.431267 | -0.000446 |

- **Startup and initialization.** The interval before the first log is a
  mixed launcher/process boundary. After the first log, the files show adapter
  registration, a full parse for seed, and partial-parse reuse for run and test.
  This interval has no parse-only or import-only timer. The two standalone
  Python probes observed 5.279 s and 5.232 s inside `import dbt.cli.main`;
  those timings cannot be transferred to the dbt launcher.
- **dbt and database.** The task wraps setup and node work. The first
  connection-open request lies inside the inferred task in each command. The
  seed log reports `CREATE SCHEMA` in 0.002 s per replica. Those are client-side
  observations. There is no independent server or loopback transport timer.
  The completion log follows artifact generation; shutdown and other work
  within the tail are not separately timed.
- **Original verification outside the launcher.** The recorded phase sums
  are 0.096131 s and 0.094339 s: artifact copy/status checks, SQLite reference,
  direct PostgreSQL connection/cursor, query/fetch and close, and typed
  reconciliation. Connection/cursor was about 0.022 s per replica and
  query/fetch about 0.018 s. These are client brackets that include several
  activities. Input preparation, trace extraction, and readback evidence
  writes are logged separately. The 76.161213 s historical runner includes
  environment setup, container lifecycle, and both standalone probes.

Stage entries below are **sums of node durations / execute spans** within
each task, not elapsed stage spans. Execute spans are nested in node
durations, and node sums are nested in the task. `trace.json` records the
remaining task time outside the node sums for each command.

| Stage (nodes per replica) | Replica 1 | Replica 2 |
| --- | ---: | ---: |
| Seed (3) | 0.334565 / 0.320926 | 0.381781 / 0.366989 |
| Bronze (3) | 0.484964 / 0.441081 | 0.457706 / 0.421794 |
| Silver (2) | 0.227847 / 0.201686 | 0.240255 / 0.220118 |
| Gold (1) | 0.102061 / 0.088926 | 0.092613 / 0.082954 |
| Test (9) | 0.689806 / 0.525237 | 0.709750 / 0.556419 |

## Loyalty checkpoints

Both retained PostgreSQL readbacks and both offline SQLite rebuilds matched
the existing S20B.3 typed oracle for their covered projections. Both replicas
used the archived `late_older` input bytes. Each recorded three successful
seeds, six successful models and nine passing fixture-independent tests. The
three fixture-specific assertions are covered by the S20B.3 frozen typed
comparisons for this snapshot.

| Stage | `P-501/E-1` |
| --- | --- |
| Bronze | `(revision, points, copies)`: `(1,100,4)`, `(2,70,4)`, `(3,60,1)`, `(4,80,1)`. Full relation counts: 6 accounts, 7 purchases, 16 accrual deliveries. |
| Silver | One current row at revision 4 with 80 points; `P-501` belongs to `A-101`. |
| Gold | `A-101` has 3 events and 225 gross points: 80 from this event, 80 from `P-501/E-2`, and 65 from `P-502/E-1`. `A-202`: 1 event / 40 points. `A-303`: 0 / 0. |

This checks gross accrual. It makes no claim about balances after redemption.

## Provenance and replay

S20B.5 had two writers in one checkout. S21C used historical tool receipts
to identify one writer, then matched that writer's command logs, result
artifacts and database readbacks, including a check against the independent
typed oracle. Both writers' work overlapped; host load and caches were
uncontrolled. The timings do not establish speedup, slowdown, or why the
duplicate work started. Replay checks the retained records and cannot
re-observe the original timers.

`trace.json` is the public projection: stage/node timings, marker offsets,
typed observations and raw-file SHA-256s. Session and invocation identifiers,
absolute paths, civil start times and raw log messages were removed.
Authorized reviewers with the private evidence can verify the projection
from the example root:

```sh
python -B -m performance_trace.verify PATH_TO_RETAINED_EVIDENCE
```

`--emit` prints the verified public projection. See the
[research evidence index](../evidence/README.md) for the restricted artifacts.
