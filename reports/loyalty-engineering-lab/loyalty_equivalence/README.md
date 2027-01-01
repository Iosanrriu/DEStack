# S20B.2 loyalty equivalence acceptance

The comparison accepts an engine's readback only if its account and stage rows
match the frozen observations at all 13 checkpoints. The suite was built at
`aa53801596a60ba68f2a29b7752ea924fc64edf3`. The oracle in [`oracle.py`](oracle.py)
uses the existing [intake and replay contract](../README.md),
[incremental acceptance](../S20A2-acceptance.md),
[redemption contract](../redemption/README.md), and
[analytical model grains](../analytical_models/README.md). It reuses the tracked
CSV seed, the analytical sidecars, and the verified S20A.8 shared-database
behavior. Expected business rows are literals. Expected archive bytes come
from the fixed inputs supplied to each engine. The dbt implementation is
independent and has yet to be evaluated.

## Run from the repository root

```sh
python -B -m loyalty_equivalence sqlite --output sqlite-readback.json
python -B -m loyalty_equivalence compare sqlite-readback.json
python -B -m unittest discover -s loyalty_equivalence -v
```

Use a path outside the worktree for JSON you want to retain. To exercise the two
negative controls, add `--defect offset-balances` or `--defect join-fanout` to
the `sqlite` command. With or without a defect, `--output` saves the observed
readback. The command exits `0` for equivalence, `1` for a mismatch, and `2` for
an unreadable or invalid JSON document or command-line usage error.

## Drive the checkpoints

Run the following with a fresh isolated store. Load the existing transaction
and line sidecars before reading the first checkpoint. Input bytes for every
delivery are in `oracle.BATCHES`; `seed` uses the exact checkout bytes, so use a
common checkout/input bundle when comparing archive readbacks.

| Checkpoint | Action before collecting its readback | `outcome` |
| --- | --- | --- |
| `seed` | Submit the original seed. | `accepted` |
| `redelivery` | Submit the exact same seed again. | `accepted` |
| `higher` | Submit `higher`: revision 4 of P-501/E-1 and repeat the new P-501/E-2 version. | `accepted` |
| `late_older` | Submit `older`: revision 3 arrives after revision 4. | `accepted` |
| `reject_missing_account` | Submit `missing_account`. It includes a valid purchase before the invalid reference. | `rejected` |
| `reject_missing_purchase` | Submit `missing_purchase`. It includes a valid purchase and accrual before the invalid reference. | `rejected` |
| `reject_changed_owner` | Submit `changed_owner`. It includes a valid purchase before the attempted ownership change. | `rejected` |
| `redeemed` | Submit request `order-123` for 25 points on A-101. | `redeemed` |
| `replay` | Rebuild after dropping the derived loyalty rows and withdrawing the source files. Keep committed raw inputs, sidecars and the redemption decision available. | `replayed` |
| `replay_again` | Rebuild again from the same archive. | `replayed` |
| `analytics_missing` | Remove P-501's transaction header and P-502's line. Add header `("HEADER-ONLY", "CAFE", 100)` and line `("ORPHAN", 1, "FOOD", 99, true)`. | `accepted` |
| `older_first` | In a second fresh store with sidecars, submit `seed`, `seed`, then `older`. | `accepted` |
| `higher_after_older` | In that second store, submit `higher`. | `accepted` |

For each rejection, map the engine's observed operation result to `rejected`
and then query the committed state. The rejection must leave the archive and
all stages unchanged. For either arrival order, the final business rows must
agree; archived deliveries retain the actual order of each run.

## Readback interface

Pass a mapping of **checkpoint → stage → iterable of positional rows** to
[`comparison.compare`](comparison.py), or serialize it as a JSON object of
objects of row arrays and use `compare path/to/readback.json`. `SCHEMA` in
`comparison.py` defines the stage names, the ordered columns and types, and
the number of leading columns that form the grain key. Every checkpoint and
stage is required. The comparator ignores query row order while preserving
row multiplicity. It checks key uniqueness and reports exact missing and
unexpected tuples.

- Pass driver integers or exact integral `Decimal` values for integer
  measures. JSON must contain integer literals for these fields. Floats,
  numeric strings and booleans are rejected as measures.
- Use `true`/`false` or a native integer `0`/`1` for flags. Preserve `NULL` as
  `None`/`null` only in the nullable columns. Pass bytes (including PostgreSQL
  `bytea` buffers) in Python, or lowercase hex without a prefix in JSON.
- `archive.batch_ordinal` and `deliveries.delivery_ordinal` are one-based
  input positions, independent of generated database IDs. Retain each
  accepted batch and each delivered accrual, including identical rows.
- Keep candidate extraction limited to projecting observed stage values into
  the envelope. Do not deduplicate, repair balances, rerun the reference
  transformations, or fill missing stages from the oracle during export.
  The SQLite adapter projects `current` from its public normalized revision
  view because it has no persisted current-event relation. Its gross and
  analytical rows come from the existing public APIs and SQL reports and are
  separately checked by the same comparator.

## Vertical trace: P-501 → A-101

At `late_older`, follow P-501 through these stage rows:

| Stage | Evidence in the readback |
| --- | --- |
| `archive`, `deliveries` | Batches 1 and 2 preserve the same seed, including duplicate deliveries. Batch 3 preserves the quoted `E-1` and `080` bytes. Deliveries 13–15 are E-1/v4/80 and two copies of E-2/v1/80; delivery 16 is E-1/v3/60. |
| `purchases`, `versions`, `current` | P-501 still belongs to A-101. E-1 retains versions 1–4 and selects v4/80; E-2 selects v1/80. The same event ID on P-502 and P-503 is independent. |
| `transactions`, `lines`, `eligible_purchase_amounts` | P-501 has three lines (3,500 + 3,500 + 500 cents), of which only the first two are eligible. Gross is 7,500 cents; eligible is 7,000 cents. |
| `transaction_points_reconciliation` | One P-501 row: 70 expected points, 160 actually accrued, points mismatch set, amount mismatch clear. Independent purchase-grain aggregates keep the three lines from multiplying the two events. |
| `account_accrual_totals`, `gross`, `available` | P-502 adds 65 points. A-101 has three current events, gross 225, and available 225. From `redeemed` through both replays, gross stays 225 and available is 200. A-202 stays at 40 and idle A-303 at zero. |
| `purchases_by_partner_category` | CAFE/FOOD counts two distinct purchases and totals 13,500 cents; CAFE/EXTRAS counts P-501 once and totals 500 cents. |

The offset control returns 199 and 41 instead of 200 and 40, preserving the
240-point grand total. The fan-out control performs an actual event-to-line
join and still emits one row per account, but A-101 reports seven contributions
and 545 points instead of three and 225. Both must fail through the normal
comparison entry point.
