# Synthetic reconciliation contract v2 — BN-221-01

Run one read-only SQLite query from `reconcile.sql`, binding `:program_id` and
`:cycle_id` as text. Reconcile only rows from that scope. `accepted_inputs`
must have exactly one row with a non-null delivery for each of `previous`,
`movements`, `final`, and no other role in the scope. Duplicate rows are
ambiguous even when they name the same delivery. Do not select individual
roles unless the whole manifest is valid; do not infer selection from order.

Return these columns, in order:

```
program_id, cycle_id, person_id,
previous_amount, movement_amount, final_amount, difference,
bad_manifest, invalid_key, duplicate_key, invalid_input,
missing_input, unexpected_person
```

Always return exactly one batch row (`person_id`, `previous_amount`,
`movement_amount`, `final_amount` and `difference` all NULL). Only `bad_manifest` and `invalid_key`
apply to this row. A NULL person in the scoped expected population sets
`invalid_key` whether or not the manifest is valid. A NULL person in the
scoped inputs sets it only for a selected delivery under a valid manifest.
Use integer 0/1 flags; all inapplicable flags are zero.

With an invalid manifest return only the batch row. With a valid manifest
also return one row per non-null person in the union of the scoped population
and selected sources.

- `duplicate_key`: duplicate population or balance rows per person, or a
  repeated non-null movement event ID anywhere in the selected scope.
  All people with that event ID are affected, including cross-person reuse.
- `invalid_input`: NULL amount or NULL movement event ID. A malformed row
  does not make that role missing.
- `missing_input`: no row in any of the three required roles for that person.
- `unexpected_person`: absent from the scoped population.
- A balance is NULL unless it has one row with a non-null amount. Movement
  sum is NULL if missing, if any selected event ID/amount is NULL, or if
  an event ID repeats. Distinct IDs with equal amounts are legitimate.
  Zero is explicit. Otherwise `difference = previous + movements - final`
  when all three amounts are known, even if another flag is set.

A local publication gate, outside the SQL, accepts only if **all** flags
are zero, **every** person has an exact zero difference, independent validation
passes, and publication is explicitly authorized. An invalid manifest always
retains the last approved pointer. This simulation performs no publication and
does not establish upstream completeness or distributed transaction guarantees.
Values are signed integers in one synthetic unit, comfortably in int64 range.

Candidates may edit only `reconcile.sql`, `review_before.json` and
`review_after.json`. Run `python -B verify.py` after the last SQL edit or after
deciding to preserve it. Do not change supplied files, create a publication
marker, or access a data service.
