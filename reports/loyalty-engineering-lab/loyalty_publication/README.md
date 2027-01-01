# S20B.4R — Validated Loyalty publication

This is a single-writer publication gate for the local synthetic S20B.3
snapshots. The dbt models, seeds, and SQLite reference are unchanged.

## Publication and read contract

- **Unit:** all six dbt model outputs (`bronze_accounts`, `bronze_purchases`,
  `bronze_accruals`, `silver_purchases`, `silver_accruals`, and
  `gold_account_accrual`) and their ledger entry. The consumer schema is
  `loyalty_consumer`. It contains stable PostgreSQL tables, including copies
  of the two silver views' results. Seeds and candidate relations are internal.
- **Validation:** build each attempt in its own schema. The publisher
  requires three successful seeds, six successful model builds, and nine
  passing fixture-independent dbt tests for the selected S20B.3 snapshot.
  The three original-seed-specific tests still run in the original dbt
  regression. The publication transaction independently reads the candidate
  and checks exact typed multisets and keys against the existing frozen
  expectations, including account-level event counts and points. The
  PostgreSQL column layout must also match. A dbt failure can leave
  materialized candidate relations; it never writes the consumer schema.
- **Transaction:** PostgreSQL `REPEATABLE READ` pins the validated candidate
  for the copy. The first commit creates the consumer schema, tables, and
  ledger together. Later commits use `DELETE` and `INSERT` on stable
  tables so an earlier reader snapshot can still see all its old rows.
  Every copy and the ledger insert commit together. Normal candidate
  cleanup is separate from publication.
- **Consumer reads:** after the first successful publication, read the
  ledger and all participating relations on one connection inside one
  `REPEATABLE READ READ ONLY` transaction. Start a new transaction to see
  a newer version. Before the first commit the consumer schema does not
  exist. Query fully qualified names, for example:

  ```sql
  BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
  SELECT version FROM loyalty_consumer.publications
  ORDER BY publication_number DESC LIMIT 1;
  SELECT * FROM loyalty_consumer.silver_accruals;
  SELECT * FROM loyalty_consumer.gold_account_accrual ORDER BY account_id;
  COMMIT;
  ```

- **Version:** SHA-256 of the versioned publication layout and the sorted,
  typed row multisets. Physical row order, staging schema, and attempt time
  are excluded. Bronze repetitions are included. Successful repetition of
  a previously published version does not alter the consumer tables or
  ledger, even if that version has since been superseded.
- **Recovery:** `candidate-version.json` records the identity before the
  commit attempt. Use `recover VERSION` on a fresh connection after an
  interruption or uncertain acknowledgement. `current` and `superseded`
  both prove a committed publication; `uncommitted` means no ledger row
  exists for that version. Sequence gaps do not indicate a commit. Rebuild
  the candidate to retry. A hard process exit can strand a private candidate
  schema; it has no consumer references. Dispose of the local database at the
  end of the run.
- **Limits:** concurrent publishers, external writers, schema migrations,
  restoring old snapshots, and consistent multi-statement reads under
  `READ COMMITTED` or across connections are outside this contract. This
  exercise does not configure production roles, grants, retention,
  durability/failover, or freshness monitoring. Publication performs full
  snapshot copies of small fixtures.

## Run and verify

Use the already qualified S20A.9 isolated launcher and PostgreSQL 15.13,
with a fresh disposable loopback PostgreSQL instance and the environment
settings in [`dbt_loyalty/README.md`](../dbt_loyalty/README.md). The gate
uses the runtime's existing driver and accepts only the frozen S20B.3
snapshot labels. Supply new evidence directories outside the worktree.

```powershell
& $qualifiedPython -B -m loyalty_publication.gate publish seed --evidence $publishEvidence
& $qualifiedPython -B -m loyalty_publication.gate recover $version
```

Use a fresh instance for the acceptance suite so it can verify the initial
consumer publication. The RED command uses its own schema; its nonzero exit
must report the changed consumer rows after the failed dbt test.

```powershell
& $qualifiedPython -B -m loyalty_publication.acceptance --red --evidence $redEvidence
& $qualifiedPython -B -m loyalty_publication.acceptance --evidence $greenEvidence
python -B -m unittest discover -s tests -v
& $qualifiedPython -B -m loyalty_equivalence.postgres_snapshot --evidence $equivalenceEvidence
```

| Control | PostgreSQL observation |
| --- | --- |
| A | All six initial relations match the typed oracle and the version is in the ledger. |
| B | Conflicting source revision fails real dbt tests; all accepted relations and the ledger remain unchanged. |
| C | Offsetting two account balances preserves the sum but is rejected by account-grain comparison. |
| D | A duplicate current event and separately a gold report inflated by a real join are both rejected. |
| E | An injected interruption after writes and before commit leaves the old snapshot visible. |
| F | Repeating the accepted version leaves the ledger and PostgreSQL row versions unchanged. |
| G | A fresh connection distinguishes the interrupted attempt from a commit whose acknowledgement is discarded. |
| H | Independent reads before, during, and after uncommitted promotion see whole versions; a pinned reader keeps the original across commit. |
