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
| Diagnose a suspected shared cause across executions or sessions | `prove-it-works`, `laziness-protocol`; `encode-lessons-in-structure` for justified corrections | [Investigation with cross-session evidence](#cross-session-investigation) |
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

## Cross-session investigation

Follow the read-only [PStack Investigation playbook](../references/pstack/skills/poteto-mode/playbooks/investigation.md).
Reuse existing execution-observability findings and trusted execution-event v1
records where available. A finding is a symptom; it does not establish a cause.

1. Record compact references to each execution, its observed outcome, and the
   dependency identity and revision that link executions. Compare affected and
   comparable unaffected executions. Record missing or conflicting links explicitly.
2. For each causal hypothesis, record the proposed mechanism, competing explanations
   and a check that would distinguish them. Matching symptoms or shared infrastructure
   alone do not establish a mechanism.
3. Freeze an acceptance oracle separately from the diagnosis before viewing the
   intervention results. Specify expected outcomes for the affected executions
   and unrelated controls, including an independent failure and a healthy case
   where available.
4. Verify a controlled upstream intervention using paired evidence. Change only
   the candidate input, check both arms against the oracle, and confirm unrelated
   failures remain detectable and healthy executions stay healthy. If new execution
   is needed, seek separate authorization.
5. Record a verdict per hypothesis: **supported** for a traced mechanism without
   a confirming intervention; **verified** when the paired evidence confirms the
   mechanism and controls; **rejected** when a discriminating result rules it out;
   **inconclusive** when gaps or conflicts prevent a verdict.
6. Propose a durable correction at the verified source only when the evidence
   justifies it. Route any approved implementation through the existing
   change-with-evidence playbook.

[S12A](https://github.com/Iosanrriu/DEStack/tree/98dbdf95d83f83c90b60dd810cbc222a474f492c/reports/s12a)
and [S12B](https://github.com/Iosanrriu/DEStack/tree/e784e59c6b5db56ad553c9a0cde89bef794460ba/reports/s12b)
provide bounded examples and public evidence replays. They do not establish
production diagnostic accuracy.
