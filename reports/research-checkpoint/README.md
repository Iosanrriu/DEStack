# S22B — Historical research checkpoint

The operator accepted [Loyalty Engineering Lab v0.1.0](../loyalty-engineering-lab/README.md)
as a completed synthetic case study. The index points to existing reports
where available and preserves missing observations as sanitized summaries.
It does not release a workload, authorize inference, or promote a skill.

## Research index

| Record | Durable result and reproduction boundary |
| --- | --- |
| S14A historical consumption audit | [Aggregate measurements](measurements.json) from the restricted audit and collector. The 2,337 rows classify as 1,649 completed, 7 aborted, 3 quota-rejected and 678 cache-maintenance rows. The inference-event surface has 94,620,987 prompt tokens; native session totals are a separate surface (107,011,358). 74 of 77 sessions differ between surfaces. The largest measured prompt was 401,500 (80.3% of its stated native input capacity). The accumulating coordinator contributed 53.1% of event prompt volume, without a matched comparison. Raw exports and session joins are restricted. |
| S17A offline capacity and recovery | [Published report and controls](https://github.com/Iosanrriu/DEStack/tree/7a3d2745123669545fce42958c199a7b751eb15b/reports/s17a-capacity). Five replicates at each of 1/2/5/10 independent roots, 90 mock sends and durable completions; tested recovery with fresh continuation. Public summary and measurement inputs are on the pinned branch; exact native execution needs the historical runtime. Nothing was measured above ten roots or on a live provider. |
| S18A Loyalty benchmark proposal | [Published preregistration and synthetic controls](https://github.com/Iosanrriu/DEStack/tree/095639b38ad1881d695b0230b12d77d060d4d6d9/reports/s18a). Four contracts, typed positive/negative controls, 20 proposed assignments and eight optional slots. Offline controls were verified; no live benchmark, model ranking or treatment effect was observed. |
| S19A/S19A.1 and S19B | Preparation froze baseline `63b40065d0e1d9aa5338b1636778379f38f1138e`, repository/grade/runtime evidence and a copied five-hour observation window. S19B.0's offline admission rehearsal exited 0 in 16.224 s. Live admission remained NO-GO: exact route/limits and hard enforcement, independent no-charge boundary, and physical one-attempt evidence were unverified. Restricted handoff, run receipt and snapshot are pinned in the measurements. |
| S19C | Blocked before any worker, submission or grade. Coordinator first inference to recorded close: 189.232 s; no acceptance rate, tokens per accepted deliverable or throughput can be estimated. This was a mandatory-evidence stop, not a provider rejection. December 29 and December 31 lookbacks are separate overlapping/local observations, not subscription measurements. |
| S19D and S19E | S19D froze a shipment-tally packet with independent typed oracle and offline controls; the exact package remains restricted. S19E froze six small, six medium, six complex and six reserve tasks at `2eea92c596304f555d15aec436a2b10d5b36f3eb` (local branch). The bank is evaluator material. Exact replay needs the separate S19D packet and original runtime; no release, substitution, worker capacity result or observed class duration. |
| S20 supervised engineering | [Loyalty source, criteria and campaign counters](../loyalty-engineering-lab/evidence/README.md). Ten locally verified functional deliveries; qualification and review counted separately. S20A.7 and B.4 blocked; both B.5 executions were interrupted by quota rejection. Transfer preflight to final failed idle: 10,979.384 s, including gaps and coordination. The public SQLite example is reproducible; early gates and the PostgreSQL observations depend on restricted history. |
| S21A and S21A.1 consumption reconciliation | [Sanitized activity rows and counters](measurements.json). Earliest retained S19C request is an activation proxy; final rejection is the closing anchor. These 17 sessions/408 starts (406 metered) yielded 18,266,206 prompt tokens over 2h43m22.455s. The separate reconstructed five-hour lookback is 20,797,676 tokens (19 sessions; 464/462 starts). Do not add either window to overlapping snapshots. Peak local session concurrency was three; it does not establish simultaneous provider compute. Raw joins and account-side observations remain restricted or unavailable. |
| S21B ownership and release | [PR #15](https://github.com/Iosanrriu/DEStack/pull/15) released managed single-writer admission on main `62d08d6f80d29cd44ca56170186f041f75ee9b6c`. S20B.5 two-writer overlap and foreign staging are evidenced; launch cause and quota causation are not. A canonical Git worktree grant crosses campaign ledgers on the managed route; unmanaged sessions and OS permissions are outside the guarantee. S21B.2 reproduced 286.093/285.187 s baseline/candidate replays with the same output digest. The earlier outer timeout left about 41 s for replay; it did not demonstrate regression. [Release validation](https://github.com/Iosanrriu/DEStack/actions/runs/53119810840). |
| S21C and S20B.4R | [Recovered trace](../loyalty-engineering-lab/performance_trace/README.md) and [publication criteria](../loyalty-engineering-lab/loyalty_publication/README.md), independently verified on sibling snapshots. Public trace offsets and SQLite oracle are available; exact trace recovery requires restricted logs/readbacks. Historical PostgreSQL acceptance includes the failed initial equivalence run and successful retry. Its apparent wall-clock discontinuity makes the reported 5h36m verification duration ineligible for calibration. Combined S21D integration was not verified. |
| Issue #16 estimation and calibration | [Issue #16](https://github.com/Iosanrriu/DEStack/issues/16), [method](estimation.md) and [original S22B forecast](forecast.json). Historical rows are reference observations, not forecast hits. The verified review/publish outcome is recorded separately in the S22B pull request; sustained prediction accuracy has not been established. |

### Measurement definitions

Prompt volume is input plus cache reads/writes for each processed inference,
summed over the stated observation window. Output and reasoning are separate.
Occupancy uses per-inference context and a documented denominator when known;
mean, quantiles, and maximum session peaks are not cumulative volume. Session
intervals overlap: S21A.1 summed 6,422.960 s, with a 4,252.611 s union. Gaps in
retained intervals are not measurements of idle people. Two reported quota
rejections do not establish account debit, reset time, or a guaranteed
20-million-token subscription allowance. Variant attribution is provisional
(operator intended High; earlier native records showed default).

### Preservation and open evidence

- [Ref reconciliation](branches.json) records exact tips, main ancestry,
  changed evidence paths and archival disposition. Main-integrated history is
  reused; published divergent snapshots stay pinned; local-only history
  remains a restricted backup requirement. No branch is blanket-merged.
- [Backup and restore manifest](../loyalty-engineering-lab/evidence/cleanup.md)
  identifies original Git and working files, minimum evidence, and hold
  conditions. SHA-256 identifies byte streams, not authorship or acceptance.
- Public SQLite and synthetic controls have reproducible inputs for their
  documented scopes. S14A/S19/S21A aggregates, exact S21C recovery and
  historical PostgreSQL receipts require restricted sources. S19 live
  outcomes, account debit, complete provider attempts, S21D and repeated
  prospective calibration are unverified or unavailable.

The seven divergent tips include S17A and S18A (pin their published reports),
S19E (back up the local ref and exact evaluator packet), S11A/S11B (retain
the published preparatory evidence, using [S11C](../s11c-integration.md) and
[the offline grader](../s11b/README.md) as integrated references), the
data-engineering feature branch (retain preflight and evaluation artifacts,
without adopting its catalogue), and context-governance-v2 (retain its
boundary report and native receipts as a historical validation). The other
28 inventoried tips were already reachable from the pinned main.
