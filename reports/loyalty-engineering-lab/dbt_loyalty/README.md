# S20B.1 — Synthetic loyalty dbt slice

Base: `aa53801596a60ba68f2a29b7752ea924fc64edf3`. Scope: `dbt_loyalty/`
on `s20b1/dbt-loyalty-vertical-slice`. Deliver one local commit; stop for
operator review after verification or at the 15-minute target. Use the
already-qualified S20A.9 venv and cached PostgreSQL runtime, without installing
anything. The integrated SQLite suite is a regression gate.

## Frozen acceptance

The seed headers follow the three existing SQLite fixture contracts. This
separate snapshot adds repeated accounts and purchases (as allowed by
incremental intake), a purchase without events, a second event worth the same
points as an event on a neighboring purchase, and a late older delivery.

- The bronze relations must match their seeds as **multisets**, preserving
  all 4 account, 5 purchase, and 8 accrual deliveries. Direct PostgreSQL
  queries must also match the parsed CSV values and multiplicities.
- Silver purchase rows `(purchase_id, account_id)` must be
  `(P-501,A-101)`, `(P-502,A-101)`, `(P-503,A-202)`, `(P-504,A-303)`.
- Silver accrual rows `(purchase_id, event_id, revision, points)` must be
  `(P-501,E-1,2,70)`, `(P-501,E-2,1,65)`, `(P-502,E-1,1,65)`,
  `(P-503,E-1,1,40)`. The two 65-point events both count. The repeated
  `E-1` across purchases is three different logical events.
- Gold must have exactly these rows and columns:

  | account_id | current_event_count | accrued_points |
  | --- | ---: | ---: |
  | A-101 | 3 | 200 |
  | A-202 | 1 | 40 |
  | A-303 | 0 | 0 |

  Duplicate source deliveries must not multiply joined rows; exact
  output comparison must detect both extra rows and inflated counts or sums.
- Mandatory dbt tests: exact bronze multisets, exact silver and gold rows,
  non-null/unique silver purchase and gold account keys, unique composite
  silver accrual key, and source integrity (blank/null keys, unresolved
  references, contradictory purchase owners or points for any revision,
  nonpositive revisions, negative points).
- Gross accrual is the sum of each event's current revision. The existing
  redemption contract defines available balance separately as
  `max(current accrued points − successful redemptions, 0)`. This model must
  expose only gross accrual and event count, including accounts with no events.
- Execute `dbt seed`, `dbt run`, and `dbt test` on disposable local PostgreSQL.
  The behavioral assertions must fail on a deliberately naive implementation
  and pass on the final implementation. Verify all relation rows directly
  through PostgreSQL. Reverse the input rows in a temporary copy, reseed and
  rebuild into a fresh schema, and compare all relation multisets and schemas.

Record wall time by stage and native usage where observable. These durations
are an execution record for this fixture, not a performance comparison.

## Model lineage

| Relation | Input | Grain and key | Materialization |
| --- | --- | --- | --- |
| `bronze_accounts` | `fixture_accounts` | One row per account delivery; repeated `account_id` values are allowed, no unique key | Table; preserves the input row multiset for this run |
| `bronze_purchases` | `fixture_purchases` | One row per purchase delivery; repeated `purchase_id` values are allowed, no unique key | Table; preserves the input row multiset for this run |
| `bronze_accruals` | `fixture_accruals` | One row per event-version delivery; repeated `(purchase_id, event_id, revision)` values are allowed, no unique key | Table; preserves duplicates and superseded versions |
| `silver_purchases` | `bronze_purchases` | One row per `purchase_id` in a valid snapshot; one owner per purchase | View; reads distinct purchase/owner pairs from bronze |
| `silver_accruals` | `bronze_accruals` | One row per `(purchase_id, event_id)` in a valid snapshot; highest numeric `revision` wins | View; removes exact repeats and reads current event state from bronze |
| `gold_account_accrual` | `bronze_accounts`, `silver_purchases`, `silver_accruals` | One row per `account_id` including accounts with no accruals | Table; rebuilds the account report from the current snapshot |

Gold joins each event to its unique purchase owner, aggregates by account,
then left joins the result to distinct accounts. It never joins events to
transaction lines or redemption decisions.

Bronze preserves logical CSV records and their multiplicity, without a
physical delivery order or a byte-for-byte batch archive. The input CSVs
remain the original fixtures. All builds are full snapshot rebuilds. The dbt
tests gate acceptance of a build; they report invalid input and do not roll
back relations already written by `dbt run`. There is no incremental intake,
atomic batch acceptance, or available-balance model in this project.

## Run locally

Use the [qualified isolated launcher](../README.md#architecture-and-optional-historical-controls).
Use an empty disposable PostgreSQL 15.13 database on loopback, with both the
database and user named `loyalty_fixture`. Set
`LOYALTY_PG_PORT` and `DBT_ENV_SECRET_LOYALTY_PASSWORD` for that instance.
`LOYALTY_PG_SCHEMA` is optional and defaults to `loyalty`. Run from this
directory in PowerShell:

```powershell
$env:DBT_SEND_ANONYMOUS_USAGE_STATS = 'false'
& $dbt seed --profiles-dir . --full-refresh
& $dbt run --profiles-dir .
& $dbt test --profiles-dir .
```

Here `$dbt` is the path to the qualified launcher. Use the exit code of each
command before proceeding. Directly inspect the account report with
`select * from loyalty.gold_account_accrual order by account_id;`.
