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
3. Apply just the selected workflow and its relevant dependencies. Keep
   `data-replay-lab` outside `core`; use it only for an explicit synthetic replay
   exercise in an authorized data-engineering profile.
4. Verify the result and record the selected paths and evidence. If a required
   capability is unavailable, use the documented manual path or report the gap.

This procedure can be read directly or loaded through a configured harness.
Selection alone is not evidence of activation.
If the local guide or originals are missing, use the available local playbook
and report the gap. Update legacy projections before requiring full local routing.
