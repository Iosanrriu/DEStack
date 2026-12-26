# Design decisions

## Sources and update

- `catalog/` owns DEStack definitions; `references/pstack/` owns the pinned
  upstream original. `upstream.json` records the selection and
  `pstack-files.json` pins the bytes. The separate `pstack-claude` checkout
  is a research reference with its own forks, not a second runtime source.
- To update, review a candidate upstream diff and change the pin, version and
  selection in `upstream.json`. Run `python controls/validate_pstack.py --import-from ../references/cursor-plugins`
  against a local clone containing that commit. The importer rejects drift and
  unreviewed removals. Review the imported diff, validate it and rerun the
  relevant skill and harness cases before promoting the new pin.
- Super Board remains read-only. Its stage taxonomy informs the existing map;
  generated `docs/map.json` and `docs/index.html` are views of the DEStack
  catalogue. They do not initiate or enforce a workflow.
- The existing `.destack/managed` distribution selects IDs under a lock.
  The OpenCode profile reads the canonical sources in place.

## Scope and incompatibilities

The [routing guide](../docs/routing-guide.md) assigns triggers to the required
principles. The six other upstream principles are retained: `experience-first`
for UX, `exhaust-the-design-space` for consequential design alternatives,
`migrate-callers-then-delete-legacy-apis` only without external compatibility
obligations, `outcome-oriented-execution` for staged migrations, and
`separate-before-serializing-shared-state` for concurrent writers.
`never-block-on-the-human` is **reference only**: product, external actions,
credentials, deployment, irreversible changes and relevant cost require the
owner's authorization. Reversible work within the task can proceed.

| Original | Dependencies and local boundary |
|---|---|
| `tdd`, `unslop`, `technical-writing` | Portable workflow; `technical-writing` calls `unslop`. Use only the relevant checks and preserve language/project conventions. |
| `no-comments` | Upstream uses Cursor `Task`, `comment-sicko`, `why` and `architect`. Originals are retained; the active profile authorizes no delegation. Review the diff directly under the project comment rule when the worker is unavailable. Preserve a disputed constraint until verified or replaced. |
| `benchmark-checklist`, performance, Hillclimb | `explain-the-number` links the checklist. Choose equivalent local OS instruments; skip Windows-inapplicable commands. Hillclimb also uses verification, a decision log and Cursor workers; one local attempt at a time is enough unless delegation is authorized. Stop at target or budget. |
| Plan, investigation, feature, refactoring, verification | Upstream may refer to Cursor tools, project settings, follow-on release workflows or non-imported skills. Use the portable decision and evidence steps; tool resolution and permissions belong to the adapter. No implicit PR, install, release or execution of bundled scripts. |
| Authoring, `eval`, `reflect`, `correct`, `show-me-your-work` | Use the local authoring standard and permitted artifacts. Cursor's built-in creator, cache, transcripts, reviewer defaults and global paths are not required or assumed. Freeze the evaluator, then approve before changing a skill. |
| `arena`, `swarm`, `interrogate` | Arena compares complete candidates with frozen criteria; Swarm assigns independent slices; independent review checks an existing artifact. A future adapter resolves roles, isolated paths, tools, model identity and approved budget. Start manual when needed; deterministic gates precede judging, and rerun gates on synthesis. No nested Arena or automatic promotion. |
