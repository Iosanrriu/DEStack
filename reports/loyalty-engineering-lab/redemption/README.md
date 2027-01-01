# S20A.5 redemption contract

Use a SQLite database seeded by the existing incremental `intake_batch` API.
Pass an idle `sqlite3.Connection` using Python 3.11's transaction defaults
(or `isolation_level=None`). The component owns its transactions.

```python
from redemption import available_balance, redeem

status = redeem(database, "order-123", "A-101", 25)
remaining = available_balance(database, "A-101")
```

- Request IDs are global to the database, opaque, nonblank, case-sensitive
  strings. A valid request binds its ID to the exact `(account_id, points)`
  payload. Points must be a positive integer representable by SQLite, excluding
  booleans. An unknown account or invalid input raises `ValueError` and does not
  claim the ID. A database without committed incremental intake, or a connection
  with an open transaction, also raises `ValueError`.
- The first valid request records either `"redeemed"` or
  `"insufficient_balance"`. Only `"redeemed"` spends points. An exact repeat
  returns the original status even after intervening balance changes. Reusing
  the ID with another account or amount raises `ValueError`; a new attempt
  after an insufficient result requires a new ID.
- The available balance is current accrued points minus successful redemptions,
  floored at zero. If a later accrual correction reduces accrued points below
  previously spent points, prior decisions stand and new accruals cover that
  shortfall before any more points become spendable. An exact-balance
  redemption succeeds and leaves zero.
- An outcome and its debit commit together. Concurrent writers on independent
  connections are serialized before checking available points. SQLite lock
  errors propagate to the caller. An interrupted uncommitted request leaves no
  decision; after an interruption following commit, repeating the exact request
  returns its committed outcome without a second debit.
- The existing accrual report remains gross accrued points. Redemption does
  not modify accrual records, the input archive, or how intake and replay work.
  Replay rebuilds accruals without resetting committed redemption decisions.

Run the public tests from the repository root:

```sh
python -B -m unittest discover -s tests -p test_redemption.py -v
```
