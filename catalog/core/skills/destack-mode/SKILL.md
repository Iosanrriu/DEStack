---
name: destack-mode
description: Route engineering decisions, diagnosis, contracts and data behavior through DEStack, even without code changes. Also use for explicit routing requests.
---

# DEStack mode

1. Use the available context to identify the intent, constraints, decisions and
   acceptance conditions.
2. If a missing fact cannot materially change the decision, result or required
   guarantees, proceed without asking about it. Otherwise, ask only what is
   needed to resolve the uncertainty. For mutually exclusive interpretations,
   ask which one applies before asking about a particular branch. For independent
   dimensions that can coexist, clarify together only those that could change
   the solution. When a correct decision depends on the answer, wait before
   proposing an approach or opening domain skill bodies or optional principles;
   reevaluate skill relevance when the answer arrives. You may run discovery
   first if descriptors help identify what to ask; discovery does not authorize
   reading bodies automatically. Do not invent missing requirements or make
   irreversible decisions without clarification.
3. If the task needs specialized data-engineering knowledge, list authorized descriptors
   before reading domain skill bodies. At the repository root run
   `python -B scripts/discover_skills.py` for the canonical catalogue, supplying
   `--profile core+data-engineering` and `--allow ID` only if the project
   explicitly authorized that profile and pilot. In a consumer run
   `python -B .destack/managed/scripts/discover_skills.py`; it checks the local
   projection and takes authorization from `consumer.json`. The map is not a
   discovery or authorization source.
4. Compare the intent and requirements with the returned triggers and exclusions.
   Open only applicable bodies from the listed paths. Select multiple skills only
   when each addresses a distinct responsibility the task actually requires.
   If none is authorized and relevant, continue without a domain skill.
5. Consult `docs/routing-guide.md` for the PStack principles and other resources
   needed for the identified decisions. Select each resource for a concrete
   decision within its applicability; a matching guide row does not make its
   whole list applicable. For substantive changes use
   [change-with-evidence](../../playbooks/change-with-evidence/PLAYBOOK.md).
   Resolve paths from the repository root in DEStack, or from `.destack/managed/`
   in a Repository First projection. Read complete selected originals under
   `references/pstack/skills/` before applying them. Use these local files and
   follow the listed compatibility limits for Cursor commands and permissions.
6. Execute the task, verify the result, and record the selected paths and evidence.
   If a required capability is unavailable, use the documented manual path or
   report the gap.

This procedure can be read directly or loaded through a configured harness.
Selection alone is not evidence of activation.
If the local guide or originals are missing, use the available local playbook
and report the gap. Update legacy projections before requiring full local routing.
