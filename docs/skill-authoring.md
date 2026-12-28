# Skill authoring

Use the [Pstack authoring playbook](../references/pstack/skills/poteto-mode/playbooks/authoring-a-skill.md)
with this contract. Its Cursor creator and PR steps require an authorized adapter.

1. **Justify.** Name a recurring job, its observable output and a nearby task
   that should not select it. Check overlaps. Use a principle for judgment, a
   practice for a rule, a playbook for coordination, or a control for an
   objective check when those suffice.
2. **Package.** Follow [Agent Skills](https://agentskills.io/specification):
   `SKILL.md` with YAML `name` (matching the kebab-case directory, ≤64 chars)
    and `description` (what it does and when it applies, ≤1024 chars). Put
   inputs, core steps, relevant branches, failure handling and acceptance in
   the body. Link optional resources where needed. Store provenance, version,
   state and relationships in catalogue metadata; keep harness tool names and
    permission rules in the adapter.
    Keep resources within the node directory, e.g. `references/example.sql`.
    Use inline Markdown links to files. A link to another node must be backed by
    a dependency or by an explicit consumer selection that includes its target.
3. **Check offline.** Validate format, IDs, links, dependencies and executable
   examples. Use existing lint for objective structural rules. For stateful
   guarantees, drive the public interface, induce failures and retries, and
   compare reader-visible and durable state. A successful example demonstrates
   its own behavior; it does not establish a skill's effectiveness.
4. **Verify effectiveness.** For a new capability, freeze six distinct cases
   before inference, including nearby negatives and incomplete information.
   Escrow the grading fixtures, invariants and expected selection outside
   candidate sessions. Obtain approval before running the paired design in
   [Evaluate a skill](evaluation.md). Use independent sessions with the same
   model, snapshot, context, tools and request; vary only access to the skill.
   Grade behavior first, without requiring identical implementations. Report
   correctness, technology fit, reuse, simplicity, contextual activation and
   resource use. Record contamination, missing evidence and critical failures.
   Follow Pstack's [eval](../references/pstack/skills/poteto-mode/playbooks/eval.md)
   and [hillclimb](../references/pstack/skills/poteto-mode/playbooks/hillclimb.md):
   compare against the baseline, change one hypothesis at a time and keep only
   gains supported by evidence beyond noise. Integrity and correctness gates
   are mandatory. If added value is absent or inconclusive, keep the skill
   draft and consider simplifying, integrating or dropping it before retesting.
5. **Promote.** `draft → pilot → approved`; `deprecated` retires a version.
   Record results, regressions and limits. Nicolás approves promotion; pilots
   are opt-in. Change the canonical file and regenerate projections.

Example description: “Review or revise the procedure, trigger or resources of
an agent skill; return a validated change and selection cases.” Editing a
skill applies; using one does not. “The wrong workflow ran” requires checking
discovery, permission and activation before editing the procedure.
