# Data engineering skills — draft

Approved base: `8167ce04def161f8d9af234cb8d9fb386089ad08`. Topic branch:
`feature/data-engineering-skills`. At baseline the catalogue has nine nodes,
five skills, and no covered decision for the three gaps below.

| Proposed skill | Need and observable result | Existing boundary to preserve |
|---|---|---|
| `python-tabular-pipelines` | Pick or reuse the consumer's tabular interface; deliver a typed boundary, a simple transformation and verified output. | `data-contract-evolution` governs compatibility across deployed versions. Exclude SQL-only work and incidental Python tabular I/O. |
| `atomic-job-publication` | Choose the reader-visible commit unit and recover a multi-step batch from a durable record. Deliver reader and retry evidence. | `incremental-load-boundaries` governs what source range is complete and when its cursor may advance; an atomic publication is a different question even with no cursor. The idempotent replay practice and `data-replay-lab` remain unchanged. Exclude source-cursor-only and replay-only work. |
| `data-modeling` | Choose identity, grain, lifecycle and physical layout from the workload; return assumptions and verify material design choices. | `sql-business-grain-reconciliation` reconciles against an established grain; `data-contract-evolution` governs rollout and active reader/writer compatibility. Exclude established-grain reconciliation and compatibility-only work. |

No additions to the runtime or evaluation infrastructure. `related` records
adjacency; it does not load neighbors. Polars is a fallback proposal for a
compatible greenfield consumer, recorded in that consumer's own dependency
manifest and data contract. An existing stack wins. Lint is limited to
objective checks; content, failure recovery and resource use require separate
evidence.

## Campaign handoff

[Frozen case cards](cases.md) are evaluator-only. Use the existing local
[evaluation protocol](../../docs/evaluation.md) and ordinary consumer
projection. The current discovery path excludes `draft` even on an allowlist.
After audit and routing consolidation, prepare a disposable, locked evaluation
source from the audited snapshot: in that copy allow the one candidate for
each ON arm using the ordinary opt-in pilot path (local metadata overlay,
no canonical status change). OFF gives the same base projection and no
candidate. Existing adjacent pilots named in the cards are authorized in both
arms only on those cards. Record source and overlay identity, verify projection
contents and effective tools before starting. If the consolidated engine
cannot isolate this treatment, stop and return to audit.

Prepare independent, sanitized projects containing only each card's request,
public context and working inputs. Keep case cards, unseen data, oracle,
sibling sessions and source checkout inaccessible. Pin exact project bytes,
tool policy, model/variant, runtime and budgets in the reviewed run record.
Use two fresh trials per arm per card, pairing by case and model, with
alternating launch order. Use the same limits for each pair; record
incomplete runs rather than replacing them. When clarification is expected,
replay the specified counterpart response once a material question is asked.
Validate each oracle against a good artifact and a relevant defect before
inference. Use native delivery evidence; discovery alone is not activation.

Primary outcome: paired artifacts meeting the functional contract. Score
hard correctness and integrity gates before reviewing technology fit, reuse
and simplicity from artifacts with blinded labels. Check activation and
non-activation separately from correctness. Record tokens, elapsed time and
tool calls; record comparable workload resource measurements where relevant.
Report every assignment and variation across repeats. Treat missing exposure
or differences within repeat variation as inconclusive. Stop after the
frozen set; review one hypothesis against unchanged cases at a time if
iteration is warranted. Coordinate one campaign with the selection-engine
owner; no inference, promotion or merge before audit.

## Offline acceptance

The branch is ready for audit when the 18 cards are frozen, the three packages
are draft and catalogue/projection controls and demonstrators pass. The
demonstrators exercise actual behavior but are not candidate results or hidden
campaign oracles. A result showing that a skill improves outcomes does not
exist until the campaign has run.

### Executable examples and contracts

From the repository root (Python 3.11+; SQLite 3.37+ for `STRICT`):

```sh
uv run --no-project --with polars==1.38.1 python -B reports/data-engineering-skills/check_examples.py
```

- [Parquet summary](../../catalog/data-engineering/skills/python-tabular-pipelines/references/summary.py):
  `summary.py OUTPUT INPUT [INPUT ...]`. This example pins Polars only in
  its run command. A consumer records the actual engine/version and I/O
  contract in its existing manifest and project docs: paths and schema,
  amount and null semantics, lazy or eager caller boundary, output order
  and overwrite policy. Here the sink overwrites a single output file;
  no multi-output publication guarantee is implied.
- [SQLite publication](../../catalog/data-engineering/skills/atomic-job-publication/references/publish.py):
  `publish.py DATABASE PREVIOUS BATCH A_CENTS B_CENTS`. Start with previous
  `0`; use positive immutable batch IDs. Readers follow the `publication`
  head within a query or transaction. The example retains prior versions,
  uses the head as its only progress record and binds it to both outputs
  in the same SQLite commit. There is no separate source checkpoint or
  cross-store commit. The checker kills a subprocess on both sides of commit,
  observes state through another connection, replays and races publishers.
- [SQLite modeling](../../catalog/data-engineering/skills/data-modeling/references/orders.sql):
  an order may contain the same product on distinct lines. Retention deletes
  lines with the parent; SQLite writers must enable foreign keys on every
  connection. The checker exercises valid and invalid identities, retention
  and the customer/time plan with 10,002 synthetic orders. It does not
  measure production latency.

Use catalogue validation for package structure and metadata, and existing
Ruff defaults for Python lint. These controls do not grade business behavior.
