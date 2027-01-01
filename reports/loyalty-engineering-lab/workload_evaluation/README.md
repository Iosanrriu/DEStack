# S20A.3: Snapshot workload and reconciliation

From the repository root, with Python 3.11+ and SQLite 3.37+:

```sh
python -B -m workload_evaluation.generate 1000 path/to/new-1000
python -B -m workload_evaluation.generate 10000 path/to/new-10000
python -B -m workload_evaluation.evaluate
python -B -m unittest discover -s workload_evaluation -v
python -B -m unittest discover -s tests -v
```

Generator destinations must be new directories with existing parents. Each
contains the three input CSVs accepted by `run_loyalty.py` and `expected.json`,
the ordered account balances. The evaluator generates its own temporary inputs
and emits JSON; a failed check raises an error and produces a nonzero exit.

## Fixture and oracle

The size counts accrual delivery rows. Each purchase contributes five rows:
one original award, its correction twice, and a second award twice. Event IDs
repeat across purchases. Seventeen accounts receive purchases round-robin; one
account has no purchases. The initial rows are shuffled with seed `203`, then
followed by separately shuffled corrections. Corrections raise or lower points.
The reversed replay delivers corrections before their original rows.

| Deliveries | Purchases | Logical events | Extra duplicate rows | Revised events | Accounts | Expected points |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 200 | 400 | 400 | 200 | 18 | 11,813 |
| 10,000 | 2,000 | 4,000 | 4,000 | 2,000 | 18 | 127,052 |

Purchase `i` has final awards of `i % 79 + 1` and `i % 47 + 1`.
The oracle sums those awards directly for the purchase indexes assigned to
each account, including zero for the idle account. It does not process
deliveries, query SQLite, or use the candidate's revision logic.

## What is checked and timed

Against the unchanged S20A.1 candidate, the evaluator checks an initial load,
an identical replay and a reversed-accrual replay on the same in-memory
database. Every phase checks exact ordered account balances, exact source CSV
bytes, and raw rows against the corresponding CSV rows in order, including
superseded revisions and every repeated delivery.

`generation_ms` covers writing the original inputs and oracle. Each
`reconcile_ms` times only the candidate call: schema and CSV reading, snapshot
replacement and report production. `evaluation_ms` also includes replay
preparation, assertions and cleanup; it excludes Python startup. These are
single-pass local observations, not latency targets or capacity estimates.
The fixture does not test concurrency, incremental intake, production
storage, or additional conflict cases; the original suite tests conflict
rollback.

## Review boundary

Base: `4fde7f86dae0a6f2a866b4970cc220d472c67c8e`. Scope:
`workload_evaluation/`. The baseline suite passed before changes. The six new
tests were run before the modules existed (RED) and against the implementation
(GREEN). Evaluator tests inject incorrect per-account balances with the same
grand total, loss of a raw delivery on replay, and a source byte change during
reordered replay; all three must be rejected. Stop at clean committed checks
or the session limit, for independent review.

Local routing: `.destack/managed/core/skills/destack-mode/SKILL.md`,
`.destack/managed/core/playbooks/change-with-evidence/PLAYBOOK.md`, and the
projected PStack originals for `prove-it-works`,
`test-behavior-not-implementation`, `build-the-lever`,
`explain-the-number`, `sequence-verifiable-units`, `benchmark-checklist`,
and `tdd`.
