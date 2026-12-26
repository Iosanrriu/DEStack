# GoogleSQL adaptation — native execution NOT_RUN

Preserve the relational contract: explicit scope and accepted deliveries,
source cardinalities, independent per-key diagnostics, and exact units.
For GoogleSQL replace the SQLite placeholders with `@program_id` and
`@cycle_id`, bind both as `STRING`, and qualify authorized table identifiers
separately; identifiers are not parameter values. Keep `INT64` for the
synthetic ledger and use explicit casts where the union's batch NULLs would
otherwise be ambiguous. Check data types and arithmetic domain before
adopting a different representation.

SQLite establishes the relational result on the supplied rows. It does not
prove GoogleSQL parsing, results, pruning, execution plan, scan cost, slots,
isolation or atomic publication. Do not infer materialization from a CTE or
uniqueness from partitioning/clustering.

When an authorized sandbox dataset, region and byte budget are supplied,
load only the synthetic tables, dry-run to estimate bytes, then run the
parameterized query with an approved maximum-bytes-billed setting. Compare
the actual multiset with the independent oracle and record job ID, region,
parameters, elapsed time, processed/billed bytes and slot usage when exposed.
A dry-run does not return those result rows.

Official documentation consulted 2026-12-26: [parameters](https://cloud.google.com/bigquery/docs/parameterized-queries)
and [query execution and dry runs](https://cloud.google.com/bigquery/docs/running-queries).
