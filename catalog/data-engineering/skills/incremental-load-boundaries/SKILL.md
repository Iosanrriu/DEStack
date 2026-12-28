---
name: incremental-load-boundaries
description: Design or repair incremental data loads that must resume from a cursor, handle out-of-order arrivals or late corrections, and advance their checkpoint without losing data. Use for ingestion or transformation progress, not for schema compatibility, balance reconciliation, or replay-only training.
---

# Incremental load boundaries

**Inputs:** source ordering and visibility guarantees, event and arrival clocks,
logical key and version/conflict rules, destination write guarantees, lateness
policy and recovery horizon. Return a cursor/checkpoint contract, an implementation
or actionable design, and evidence over boundary and failure cases.

Apply PStack's `model-the-domain`, `make-operations-idempotent` and
`prove-it-works` where relevant. The catalogue's idempotent replay practice
covers repeatability; this procedure decides what a run can actually see and
when it can declare that range complete.

1. Separate **source progress** from **event time**. Use a monotonic change
   position when the source provides one; a record with old event time can
   still have a new source position. If paging by a non-unique ordered field,
   use a stable, unique composite cursor with the same ordering in filtering,
   paging and checkpointing. Pin the run's upper bound to a stable snapshot
   or a verified visibility frontier. A tiebreaker does not fix rows that
   become visible behind the committed cursor.
2. Specify interval endpoints and the sleeping/empty-run behavior. Without a
   trustworthy source position, use an explicitly bounded overlap only when
   the source guarantees visibility within it; deduplicate and define a
   reconciliation or backfill path beyond it. For event-time aggregates,
   specify when a window is provisional or final and what to do with arrivals
   after that point (update, quarantine, or governed backfill). Never infer
   the lateness budget from the maximum event time seen.
3. Apply changes by logical key and authorized version, including deletes if
   in contract. Prevent older changes from replacing newer state. Advance
   progress only after the corresponding writes are durable: commit together,
   or require a replay-safe sink and a guarded checkpoint against stale writers.
   A failed prefix must be replayable without gaps or duplicated effects.
4. Verify final rows and persisted cursor after tied/split pages, an empty run,
   late arrivals, replay and a crash at the write/checkpoint boundary. Include
   out-of-horizon handling if applicable. Stop when the results match the
   contract, or report the missing visibility, version or lateness guarantee
   before promising completeness.

Pilot; storage-independent. This does not supply a new lateness SLA, authorize
production backfills, or imply exactly-once delivery across independent stores.
