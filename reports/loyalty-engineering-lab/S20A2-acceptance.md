# S20A.2 acceptance

Base: `4fde7f86dae0a6f2a866b4970cc220d472c67c8e`. Deliver one local
topic commit; stop after verification or at the 15-minute target and report any
unmet criteria. Use the existing standard-library Python/SQLite environment.

The public API is `run_loyalty.intake_batch(connection, directory)` and
`run_loyalty.replay(connection)`. Both return ordered `[account_id, points]`
pairs. Each UTF-8 batch has the three existing CSV headers; a file may contain
only its header. The committed raw delivery archive is readable via
`raw_batches(delivery_number, accounts_csv, purchases_csv, accruals_csv)`.

1. Deliver a batch twice: both accepted deliveries remain in order in the raw
   archive byte-for-byte, including original formatting and repeats within a
   file. Business totals count each event's current version once. Input files
   remain unchanged.
2. Apply a higher revision in a later batch, then an older revision. The higher
   revision replaces points, and the older revision stays in raw history.
   Applying the same revisions in reverse order gives the same final balances.
3. Reconcile purchases at account grain, including a zero-point account, a
   newly added account, and the same event ID under different purchases.
4. A conflicting revision or an interrupted transaction commits neither the
   archive entry nor partial normalized data. Reopen SQLite, retry the
   interrupted delivery, and observe the same result as a clean run.
5. With original CSV files gone and derived rows removed, replay the committed
   archive twice. Both replays restore the same report and normalized rows
   without adding, dropping, or modifying archived deliveries.
6. The seven S20A.1 regressions remain unchanged and pass.

Accounts and purchase ownership are stable; forward references across batches
to undelivered accounts/purchases are outside the contract. A batch is accepted
only when its SQLite transaction commits. An uncommitted delivery must be
redelivered from its source.
