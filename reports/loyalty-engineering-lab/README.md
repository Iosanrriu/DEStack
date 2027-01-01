# Loyalty Engineering Lab — historical reference

**Archive version 0.1.0 (review candidate).** Completed synthetic research
experiment. Experimental historical reference; no active maintenance or
production-readiness claim. No evidence of S21D completion or final review was
found in the available refs. This preserves the latest verified S21C lineage
and the separate S20B.4R publication experiment, both based on S20B.3.
See the [research evidence index](evidence/README.md).

## Reproduce locally

From this directory, use CPython 3.11.9 with SQLite 3.37 or newer (verified
with 3.45.1). The SQLite exercises need no dependencies or services.

```sh
python -B run_loyalty.py
python -B -m unittest discover -s tests -v
python -B -m unittest discover -s analytical_models -v
python -B -m unittest discover -s workload_evaluation -v
python -B -m unittest discover -s loyalty_equivalence -v
```

The CLI prints `[["A-101", 135], ["A-202", 40], ["A-303", 0]]`. It accepts an
optional directory containing synthetic `accounts.csv`, `purchases.csv` and
`accruals.csv`. Events are scoped to purchases; identical revisions count once,
the highest numeric revision wins, conflicting revisions reject the whole
snapshot, and accounts without events remain visible with zero points.

To exercise incremental intake, use a fresh database outside the checkout:

```sh
python -B run_loyalty.py --database path/to/scratch/loyalty.db fixtures
python -B run_loyalty.py --database path/to/scratch/loyalty.db path/to/next-batch
python -B run_loyalty.py --database path/to/scratch/loyalty.db --replay
```

Create the scratch parent directory first. Each batch uses the original
filenames and headers; a source file can contain only its header. Keep snapshot
replacement and incremental intake in separate databases. See the
[intake criteria](S20A2-acceptance.md) for the replay and atomicity contract.

## Architecture and optional historical controls

- SQLite retains source batches, resolves current accruals and reconciles
  gross points by account. [Redemption](redemption/README.md) records idempotent
  decisions in the same database. [Analytical models](analytical_models/README.md)
  query purchase and accrual grains. The [workload evaluator](workload_evaluation/README.md)
  generates deterministic synthetic controls on demand.
- The [dbt model lineage](dbt_loyalty/README.md) runs bronze delivery multisets
  → silver business keys and current revisions → gold account gross accruals.
  [Cross-engine acceptance](loyalty_equivalence/S20B3.md) compares typed
  observations with a frozen oracle. The single-writer
  [publication experiment](loyalty_publication/README.md) validates a private
  candidate schema before promoting six tables and the ledger in one transaction.
- [Recovered execution trace](performance_trace/README.md): public timing and
  typed lineage, with optional offline verification using restricted artifacts.

The historical PostgreSQL controls use PostgreSQL 15.13 on loopback and
Windows x64 CPython 3.11.9, dbt Core 1.9.5, adapter 1.9.1,
psycopg2-binary 2.9.13, protobuf 5.29.6 and isodate 0.6.1. The historical
PostgreSQL local image ID was
`sha256:1508ba0c35e08ad45b85d440016ef9be7ed31fd768b05117f5fe7d78cf834609`.
Use an existing disposable PostgreSQL 15.13 database for these optional
controls. With matching wheels and a scratch path outside this repository:

```powershell
py -3.11 -m venv $scratchVenv
$qualifiedPython = Join-Path $scratchVenv 'Scripts/python.exe'
& $qualifiedPython -m pip install --no-index --find-links $verifiedWheelDirectory --require-hashes -r requirements-dbt-windows.lock
& $qualifiedPython -m pip check
$dbt = Join-Path $scratchVenv 'Scripts/dbt.exe'
& $dbt --version
```

Follow the linked dbt, equivalence and publication instructions with separate
scratch evidence directories. The local profiles take credentials from the
environment. No runtime artifacts or copy of the DEStack Core projection
are distributed here.
