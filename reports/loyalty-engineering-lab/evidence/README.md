# Research evidence index

This directory separates historical observations from checks run on the
archive candidate. A digest identifies retained bytes; it does not certify
an observation or make the original local Git objects publicly reachable.
[`provenance.json`](provenance.json) records original Git blobs and SHA-256s,
archive file digests, and identifiers for restricted inputs.

## Source lineage

| Stage | Original commit | Role |
| --- | --- | --- |
| DEStack S20A.0 | `63b40065d0e1d9aa5338b1636778379f38f1138e` | Source of the original Core projection; use the existing DEStack repository for it. |
| S20A.1 | `4fde7f86dae0a6f2a866b4970cc220d472c67c8e` | Initial account-grain reconciliation. |
| S20A.2 / S20A.3 | `0645d21ffab6d9824059e389560d4abcc49b5d02` / `e13bc372651952891b3c626205c3434f7fea22ef` | Parallel intake and workload work. |
| S20A.4 | `2818a0e0811c6c51ab6acd06a84d260e5e095b2f` | Integration with generated-intake control. |
| S20A.5 / S20A.6 | `02c6281e98eed277acf8665c805b199ac43799d9` / `e1f8db77ddf74847511e32a00e62193d243b3090` | Separate redemption and analytical branches. |
| S20A.8 | `aa53801596a60ba68f2a29b7752ea924fc64edf3` | Shared-database integration. |
| S20B.1 / S20B.2 | `e8cef5afde56149d4f8bb445b1d8a28314f2d286` / `6f9fccaaaeaacb8c30502118eb7ba3a90b43889a` | dbt slice and independent SQLite oracle. |
| S20B.3 | `dec76b26c2e4af1612d7bb4e5aa87f47e2ff5c75` → `7cb77b525320c836fc96fca2521881b2403e35cb` | Merge, typed readbacks and final diagnostic fix. |
| S20B.4R | `ffe801019d63b6e1a48ff085b70bf3aa4d913278` | Publication experiment, sibling of the trace branches. |
| S20B.5 | `f506c916e37345d38dc6dea54ab843cc9a37cf24` | Mixed-writer tree; retained for investigation, not the attribution source for both runs. |
| S21C | `22e374f415b371979267ae19df6b0db10db07376` | Recovery on a clean S20B.3 base. Sanitized trace and verifier in this archive. |
| S21D | Combined integration not verified | S22B accepted the two independently verified snapshots for archival without requiring S21D. |

## Criteria and observations

| Criterion | Reproduction or evidence | Observation and boundary |
| --- | --- | --- |
| Snapshot reconciliation, archive, atomic intake | [Root tests](../tests/), [frozen intake criteria](../S20A2-acceptance.md) | Exact account rows and zero balances; original batch bytes and delivery order, invalid/conflicting batches and interrupted replay, then recovery without source files. |
| Generated workload and reordered/duplicate inputs | [Workload tests](../workload_evaluation/test_workload.py), [integration test](../tests/test_workload_intake.py) | Deterministic fixture generation and reconciliation; intake output agrees with the generated control. |
| Redemption and analytics | [Redemption regressions](../tests/test_redemption.py), [analytical checks](../analytical_models/test_models.py), [shared database check](../tests/test_redemption_analytics.py) | Durable idempotency, insufficient funds, and gross/available-balance separation; category and line grain avoid fan-out. |
| Original dbt seeds and matched cross-engine snapshots | [dbt tests](../dbt_loyalty/README.md#frozen-acceptance), [typed contract](../loyalty_equivalence/S20B3.md) | Historical run: 12 original-seed dbt tests and eight matched snapshots with nine fixture-independent tests per snapshot. Exact bronze multisets, keys, current revisions and gross accrual; SQLite independently checks archive and incremental replay. |
| Cross-engine negative controls | [Oracle and frozen values](../loyalty_equivalence/oracle.py), [readback checker](../loyalty_equivalence/postgres_snapshot.py) | Offsetting balances preserve the grand total; account-grain comparison rejects them. A real join inflates rows and is rejected; a duplicate current key reports its multiplicity. The original verifier's incomplete duplicate diagnostic was corrected. |
| Single-writer publication | [Criteria A–H](../loyalty_publication/README.md#run-and-verify), restricted `publication-negative`, `publication-acceptance`, `publication-equivalence-retry` | Historical RED exposed 1,134 instead of 135 points at A-101 when a failed dbt test followed ungated writes. Gated A–H passed: rejected candidate and interrupted writes preserved the accepted version; retries, recovery, stable row versions and pinned/fresh readers behaved as specified. The first equivalence check timed out; a fresh-runtime retry exited 0. This was local database publication, independent of GitHub publication. |
| Runtime diagnosis and isolation | Restricted `qualification`; [hash lock](../requirements-dbt-windows.lock) | Global Python 3.9 failed importing protobuf `runtime_version`. S20A.9 qualified a separate Python 3.11.9 environment twice: one seed, two models, nine tests plus direct PostgreSQL readbacks. Global package inventories matched before/after. |
| S20B.5 failure investigation and S21C recovery | [Sanitized trace](../performance_trace/trace.json), [offline verifier](../performance_trace/verify.py), restricted `trace-negative-controls` | Six single-writer invocations and two typed reconciliations. The historical verifier rejected the other writer's incomplete record, altered task timing, a missing current event, and changed raw bytes. Mixed writers and uncontrolled cache/load preclude performance attribution. |
| Shared-worktree guard follow-up | [DEStack PR #15](https://github.com/Iosanrriu/DEStack/pull/15), restricted `source-ownership-investigation` | The harness admission change is separately versioned in DEStack. The S21B.2 CI investigation confirmed shared engine state and type coercion before comparison; this does not retroactively attest to S20B.5 writer containment. |

Archive check: 46 SQLite tests (24 root, 9 analytical, 6 workload, 7
equivalence) and the S21C restricted-input offline verifier. The PostgreSQL
rows above are historical observations; the archive check does not start
PostgreSQL or install dbt.

## Consumption, elapsed time, concurrency and forecast calibration

[`metrics.json`](metrics.json) transcribes selected counters with stage-specific
sampling boundaries. Native input, cache read/write, output and reasoning are
persisted counters. Prompt occupancy is a per-inference proxy (input plus
cache read/write); use a percentage only where the denominator is documented.
These records cannot establish provider billing, physical retries or quota.

- S19C stopped at preflight after 189.2 s, with no worker, acceptance or live
  throughput observation. The coordinator snapshot showed 64,508 peak prompt
  tokens, 51.6% of its 125,000-token allocation before generation reserve.
  The planning rule used one 3× multiplier: forecast 30–75 min for the pilot,
  30–60 min for other small tasks, 75–165 min for medium and 165–300 min for
  complex tasks. The pilot execution cap was separately 15 min. A five-hour
  window retained 270 min after reconciliation reserve. The blocked pilot
  supplied no calibration observation for those delivery forecasts.
- The S20A.2/A.3 window ran 338.073 s with 303.294 s of overlapping session
  lifetimes; S20A.5/A.6/A.7 ran 388.269 s with 281.427 s of all-session overlap.
  Native assistant-interval overlap is recorded separately. These are
  observations of concurrency, without a comparable serial baseline.
- S20A.9 reached its own measurement cutoff in 455.177 s against a 900 s
  target. S20B.3 took 765.122 s to the matched-check completion against a
  900 s target; 782.089 s to sampling. S20B.4R took 362.585 s to local commit
  but exceeded the 900 s end-to-end target. Its receipt-to-sample civil
  elapsed was 20,538.392 s, with an apparent host clock discontinuity and
  a 515 s initial equivalence timeout. Retain the component durations
  separately; neither pure remediation cost nor a reliable end-to-end
  multiplier follows from that sample.
- S21C's 406.903 s sampling cutoff included 24 completed inferences and a
  peak of 86,801 prompt tokens; effective context capacity was unverified.
  The recovered 58.758 s launcher total for six historical invocations is
  a different measure, not comparable to session wall time.

See [the cleanup manifest](cleanup.md) for what must be backed up before
the original worktrees can be considered for removal.
