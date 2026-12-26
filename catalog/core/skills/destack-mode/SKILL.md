---
name: destack-mode
description: Select DEStack principles, skills and playbooks for a substantive engineering change or explicit routing request. Skip simple answers and mechanical edits with no workflow decision.
---

# DEStack mode

1. Identify outcome, scope, risk and missing inputs. For a substantive change,
   use [change-with-evidence](../../playbooks/change-with-evidence/PLAYBOOK.md).
   A simple task needs no further routing.
2. Open `docs/routing-guide.md` to choose the applicable originals. Resolve these
   paths from the repository root in DEStack, or from `.destack/managed/` in a
   Repository First projection. Read the complete selected files under
   `references/pstack/skills/` before applying them; use the local files rather
   than any similarly named external skill.
   Follow the listed compatibility limits instead of translating Cursor
   commands and permissions by guesswork.
3. If the task needs data-engineering knowledge, list authorized descriptors
   before reading domain skill bodies. At the repository root run
   `python -B scripts/discover_skills.py` for the canonical catalogue, supplying
   `--profile core+data-engineering` and `--allow ID` only if the project
   explicitly authorized that profile and pilot. In a consumer run
   `python -B .destack/managed/scripts/discover_skills.py`; it checks the local
   projection and takes authorization from `consumer.json`. Compare the task's
   business intent with triggers and exclusions; open only applicable bodies
   from the listed paths. If authorization or relevance is absent, continue
   without a domain skill. The map is not a discovery or authorization source.
4. Verify the result and record the selected paths and evidence. If a required
   capability is unavailable, use the documented manual path or report the gap.

This procedure can be read directly or loaded through a configured harness.
Selection alone is not evidence of activation.
If the local guide or originals are missing, use the available local playbook
and report the gap. Update legacy projections before requiring full local routing.
