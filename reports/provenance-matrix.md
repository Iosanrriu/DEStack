# Provenance matrix

| ID | Rule / component | Source and locator | Adaptation | Control |
|---|---|---|---|---|
| core.principle.evidence-before-assertion | Stable pointer to the archived original | Pstack `b4dd223…`, `skills/principle-prove-it-works/SKILL.md` | Existing catalogue ID retained; the original owns the procedure | snapshot validator |
| core.practice.provenance-and-controls | source-bearing nodes | Own proposal, bootstrap §4.2 | DEStack design | catalog validator |
| core.playbook.change-with-evidence | source → control workflow | Pstack `b4dd223…`, authoring/eval | Harness-neutral own wording | tests |
| core.skill.destack-mode | selective router | Pstack `b4dd223…`, `poteto-mode` Principles and Playbooks | Local procedure points to original principles and limits Cursor-specific behavior | catalogue and profile checks |
| Pstack snapshot | original principles, skills and playbooks | [Upstream pin](../references/upstream.json) and [blob inventory](../references/pstack-files.json) | No edits to original blobs | `controls/validate_pstack.py` |
| data-engineering.practice.idempotent-replay | replay fixture | Own draft, bootstrap §8 | Teaching candidate only | replay test |
| data-engineering.skill.data-replay-lab | lab runner | Own proposal, bootstrap §4.5 | Synthetic only | replay test |
| map adapter | staged static map | Super Board `d0b7d5a…`, `diagrams/_shared/README.md` | Independent stdlib renderer; no copied source | deterministic build test |
