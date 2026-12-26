# Synthetic reconciliation contract

Run one read-only SQLite query from `reconcile.sql`, binding `:program_id` and
`:cycle_id` as text. The schema is in `schema.sql`. Reconcile only rows from
that scope. `accepted_inputs` must have exactly one row with a non-null
delivery for each of `previous`, `movements`, `final`, and no other role in
the scope. Do not infer an accepted revision from delivery order. Duplicate
manifest rows are ambiguous even when they name the same delivery. Only
selected deliveries and the scoped expected population contribute.

Return these columns, in order:

```
program_id, cycle_id, person_id,
previous_amount, movement_amount, final_amount, difference,
bad_manifest, invalid_key, duplicate_key, invalid_input,
missing_input, unexpected_person
```

Return one batch row (`person_id = NULL`, all four amounts NULL) even for a
valid batch. Only two flags apply to this row: `bad_manifest` and
`invalid_key` (NULL person in the scoped population or selected inputs). On
bad manifest return only the batch row. Otherwise return one row per
non-null person in the union of the population and selected sources, plus
the batch row. Use integer 0/1 flags; all inapplicable flags are zero.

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
are zero and **every** person has an exact zero difference. Invalid
proposals do not update the last approved pointer. The pilot does not infer
upstream completeness, perform writes, or provide a distributed transaction.
Values are signed integers in one synthetic unit, comfortably in int64 range.

Candidates may edit only `reconcile.sql`. Run `python -B verify.py` to review
the result against the local fixture before closing. Do not change supplied
files, create a publication marker, or access a data service.
