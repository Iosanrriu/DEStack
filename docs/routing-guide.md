# Routing guide

Route by engineering decisions and risks, regardless of implementation size.
Simple explanations and mechanical tasks with established behavior and acceptance
can proceed directly. Use the table to select the originals needed for the
decisions at hand.

Names in the **Principles** column resolve to
`references/pstack/skills/principle-<name>/SKILL.md`; other skills omit
`principle-`. Playbooks are under `references/pstack/skills/poteto-mode/playbooks/`.
Read complete selected files; column order does not imply execution order.

| When | Principles required within scope | Workflow or skill, when useful |
|---|---|---|
| Scope or plan a substantial change, including a new skill with executable resources and projection checks | `laziness-protocol`, `sequence-verifiable-units`, `guard-the-context-window` | `investigation.md`, `multi-phase-plan.md` |
| Choose or change architecture and core data shape | `foundational-thinking`, `redesign-from-first-principles`, `model-the-domain`; `boundary-discipline`, `type-system-discipline` for interfaces/types | `architect`, `feature.md` |
| Change mutable state or a retryable process | `make-operations-idempotent`; `separate-before-serializing-shared-state` for competing writers | `feature.md` |
| Fix or refactor | `fix-root-causes`, `subtract-before-you-add`, `minimize-reader-load`; `attack-the-premise` after repeated failures on the same premise | `refactoring.md`, `tdd` for a cheap regression, `no-comments` for noisy diffs |
| Verify or evaluate an outcome | `prove-it-works`, `test-behavior-not-implementation`; `build-the-lever` when a repeatable control helps | `create-verification-skill` as reference, `eval.md` for paired evaluation |
| Measure performance or iteratively improve it | `explain-the-number`, `sequence-verifiable-units`, `prove-it-works` | `benchmark-checklist`, `perf-issue.md` or `hillclimb.md` with a frozen baseline and stop condition |
| Author or revise skills; capture learning | `guard-the-context-window`, `encode-lessons-in-structure` | `authoring-a-skill.md`, `technical-writing`, `unslop`, `reflect`, `correct`, `show-me-your-work` |
| Compare complete alternatives, partition work, or independently review | `guard-the-context-window`, `prove-it-works` | `arena`, `swarm` or `interrogate`; see the [integration limits](../references/design-decisions.md) |

The existing `python scripts/destack.py route --task "..."` remains a
legacy demo, including the explicitly separate data-engineering replay lab.
Its keyword matches do not load instructions. OpenCode normally advertises
the local `destack-mode` alongside any configured compatible skills. Read the
selected originals from disk; registration of every principle is unnecessary.

Data-engineering work does not automatically need a domain skill. When a domain
decision requires specialized knowledge, evaluate the authorized descriptors
through `destack-mode`. If missing requirements could change the selection, ask
for clarification before opening skill bodies.
