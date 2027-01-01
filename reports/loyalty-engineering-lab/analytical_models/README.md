# S20A.6: Synthetic loyalty analytical models

These four standalone SQLite `SELECT` statements run against a loaded synthetic
snapshot. No dbt adapter, compilation, or dbt validation was used.

## Sources and grain

The existing `run_loyalty.reconcile` loader projects `fixtures/accounts.csv`,
`purchases.csv`, and `accruals.csv` into the `raw_*` tables.
`raw_accounts` is keyed by `account_id`; `raw_purchases` is keyed by
`purchase_id` and belongs to one account. Use the existing
`accrual_revisions` view over `raw_accruals`: it removes identical deliveries.
On an accepted intake snapshot there is one points value per
`(purchase_id, event_id, revision)`; the highest revision of each
`(purchase_id, event_id)` supplies its current points. Intake rejects conflicting
versions. These queries rely on that validation.

`synthetic_transactions.sql` supplies the fields absent from intake:
one transaction header per `purchase_id` (partner and recorded gross), and
one line per `(purchase_id, line_number)` (category, amount and eligibility).
Partner and category codes are stored directly at those source grains.
Both sidecar tables reject duplicate keys. They deliberately allow unresolved
references so reconciliation can surface them. All amounts are nonnegative
integer cents in one synthetic currency. This example earns one point per
full 100 eligible cents, rounded down **after** summing a purchase's lines.
The rate is a fixture assumption, not a rule imposed on loyalty intake.

| Query | Output grain and key | Source lineage and aggregation |
| --- | --- | --- |
| `purchases_by_partner_category.sql` | One row per observed `(partner_code, category_code)` | Join known purchases to their headers and lines by `purchase_id`. Sum all line amounts, including ineligible lines, and count distinct purchases in each group. A purchase spanning categories counts once in each; category counts are not additive across categories. Lines lacking a known purchase or header are excluded here and covered by reconciliation. |
| `account_accrual_totals.sql` | One row per `account_id` | Start from `raw_accounts`, join `raw_purchases` by account and current `accrual_revisions` by purchase. Count current logical events and sum their points without joining to monetary lines. Accounts without current events have zero counts and points. Distinct events carrying the same points both contribute. |
| `eligible_purchase_amounts.sql` | One row per `purchase_id` from `raw_purchases` | Left join lines by purchase. Sum all line cents and sum only eligible cents. A known purchase with no lines returns `NULL` for both amounts; a purchase with lines that are all ineligible has zero eligible cents. Transaction headers are unnecessary for this calculation. |
| `transaction_points_reconciliation.sql` | One row per `purchase_id` seen in the purchase, header, line, or accrual sources | Combine purchase ownership and recorded gross with independently aggregated line amounts and current points. The separate purchase-grain aggregates prevent lines and events from multiplying one another. Compare recorded gross with gross line cents; compare expected points from eligible line cents with actual current points (zero when there are no events). |

Reconciliation flags `missing_purchase`, `missing_account`, `missing_transaction`,
and `missing_lines` as `1` or `0`. `missing_account` applies when a purchase
exists but its account cannot be resolved. `amount_mismatch` and `points_mismatch`
are `1` for a difference, `0` for a match, and `NULL` if a required comparison
value is unknown. A clean row has every flag and mismatch equal to `0`.

## Run locally

From the repository root:

```sh
python -B -m unittest discover -s analytical_models -v
```

To inspect any model directly, seed an in-memory connection once and then run
the desired SQL file with `execute`:

```python
from pathlib import Path
import sqlite3

from run_loyalty import reconcile

root = Path("analytical_models")
db = sqlite3.connect(":memory:")
try:
    reconcile(db, Path("fixtures"))
    db.executescript((root / "synthetic_transactions.sql").read_text(encoding="utf-8"))
    db.execute("PRAGMA query_only = ON")
    query = root / "transaction_points_reconciliation.sql"
    for row in db.execute(query.read_text(encoding="utf-8")):
        print(row)
finally:
    db.close()
```

The acceptance suite uses exact ordered results and runs the models in
`query_only` mode. Its negative controls cover line/event fan-out, duplicate
source keys and event deliveries, missing references, and independently
inconsistent gross and points amounts.
