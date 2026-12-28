---
name: data-modeling
description: Shape conceptual, logical or physical data models for a new workload or a materially changed grain, identity, history or access pattern. Use before committing schema and layout choices. Skip fixed-grain reconciliation and compatibility-only rollout of an established model.
---

# Data modeling

1. Read existing schemas, contracts, queries, consumers and engine limits.
   Identify the decisions that are still open. Ask only about facts that can
   change a material choice, such as current state versus history, identity or
   the dominant read/write path. Make reversible assumptions explicit; resolve
   missing facts before committing a choice that depends on them.
2. Model the business facts first: what one record means, which identities are
   stable, cardinality and ownership, when facts take effect, what may change
   and what must be retained. Describe the grain and keys of each relation.
   Keep distinct clocks or versions if the use case requires them; do not
   derive one clock from another.
3. Choose a logical structure that makes invalid states hard to store. Encode
   mandatory keys, references and domain constraints using the target engine's
   enforcement where available. Where the engine does not enforce a required
   invariant, name the write boundary that does and verify it. Justify any
   denormalization by the read requirement and specify its update rule.
4. Choose storage, indexing, partitioning or clustering from known query
   predicates, join and update patterns, volume/skew and retention. Start
   with the simplest layout meeting those needs. Justify additional layout
   with an observed workload or explicit assumption. Put the reason in the
   design artifact, not as a comment repeating the DDL.
5. Return the model and the relevant DDL or decision, including unresolved
   assumptions. Use synthetic counterexamples to test identity, cardinality
   and temporal edges. For physical choices, run a representative query and
   check its plan or measured I/O on the actual engine, or state what remains
   unmeasured. Active compatibility and reconciliation are separate decisions.

[SQLite order schema](references/orders.sql) uses distinct order and line
grains. `orders(customer_id, placed_at)` supports the customer/time access
path; order deletion implements the declared item retention boundary.
