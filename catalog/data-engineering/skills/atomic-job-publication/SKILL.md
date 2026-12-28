---
name: atomic-job-publication
description: Design or repair reader-visible publication and recovery of multi-step batch jobs. Use when complete outputs must become visible together or overlapping writers must not replace a newer release. Skip source-cursor-only tasks, read-only transforms and in-memory deduplication.
---

# Atomic job publication and recovery

1. Name the unit readers must see together, the reader entry point, the
   durable publication record and the store's actual guarantees. Ask only
   about unknowns that would change the guarantee, especially readers that
   bypass the publication boundary. Treat source progress separately; if it
   participates, bind it to publication or make replay safe before advancing.
2. Use one transaction when one store can commit the outputs and publication
   record together. Otherwise, stage immutable outputs under a run or version
   key, verify their durable completeness, then commit one manifest or pointer
   through a primitive readers honor. Readers must resolve one committed
   version and read only that version. Retain it while readers or recovery
   need it. A pointer orders visibility; it does not make separate systems
   commit atomically. If no reader-visible commit primitive exists, state the
   weaker guarantee and what must change.
3. Bind retries to the same operation identity and inputs. Derive recovery
   from durable staged or committed state: discard or resume incomplete
   staging, and recognize a committed run after a lost acknowledgment.
   Keep a checkpoint only if it describes durable work and cannot authorize
   a partial publication. Separate concurrent staging; protect the shared
   commit with the store's transaction, conditional write or fencing
   primitive. Reject stale attempts even after they finish computing.
4. Exercise the normal entry point, kill or fail the job before commit and
   after commit before acknowledgment, then reopen and retry. Compare
   the reader-visible outputs, publication record and applicable checkpoint
   with the expected state. Race writers from the same prior version and
   verify no mixed state, duplicate effect or stale replacement. Scope claims
   to the engine and failure modes exercised.

[SQLite example](references/publish.py) publishes balances and their total
in one transaction with a durable head; its pause option makes
interruptions on each side of commit reproducible.
