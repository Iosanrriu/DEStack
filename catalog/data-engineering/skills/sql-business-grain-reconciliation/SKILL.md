---
name: sql-business-grain-reconciliation
description: Build or review SQL reconciliation of balances, payments, sales or inventory by business key, scope and accepted input version. Diagnose join fan-out, missing sources, and opposite discrepancies hidden by totals. Use only when authorized; skip routine SQL, BigQuery administration and replay-lab exercises.
---

# Reconcile at the business grain

1. Confirm scope, output grain, source grains and keys, expected population,
   accepted delivery per role, sign/unit, tolerance, and rules for missing,
   null, duplicate and corrected records. Clarify any decision that changes
   results. A received or newer delivery is not necessarily accepted.
2. Validate the manifest before reconciling. Bind the actual program, cycle
   and accepted deliveries; keep originals intact. Check source cardinality
   and event identity before aggregating movements to the output grain.
   A duplicate manifest row is not a second vote for the same delivery.
   Attribute a repeated event to every affected key when uniqueness is scoped
   across people. Equal amounts are not evidence of duplicate events.
3. Start with the expected population and retain unexpected source keys.
   Distinguish missing, null and explicit zero. Keep independent flags for
   overlapping defects: a malformed row can still establish presence.
   Retain row-level amounts and differences. A
   globally balanced total can hide opposite per-key differences.
4. Report the SQL or diagnosis, preconditions, keys, evidence per case and
   limits. Check valid multi-event data, fan-out, another scope/version,
   missing sources, duplicate identity and cancelling discrepancies with an
   independent oracle. Do not change the previously approved reference when
   input or validation is incomplete. This skill does not authorize writes.

A synthetic starting point for contract v2 is [SQLite reference SQL](reference-v2.sql).
For BN-221-01, an invalid manifest selects no inputs. Still report a NULL key
observed in the scoped expected population on the batch row; do not attribute
an ambiguous delivery's NULL keys to the batch. The supplied contract governs.
`reference.sql` is the historical v1 reference.

Read the [GoogleSQL boundary](googlesql.md) only for BigQuery work. Read
[provenance](provenance.md) only when reviewing the pilot's origin or limits.
