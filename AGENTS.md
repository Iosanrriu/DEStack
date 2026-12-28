# DEStack

## Repository First

Use this checkout as the source of the project's engineering principles, contracts,
scope and acceptance checks. For tasks requiring an engineering decision, including
diagnosis, data semantics, correctness guarantees, compatibility, recovery or
trade-offs, load the local `destack-mode` even if the answer or implementation is
short. Skip additional routing only for simple explanations or mechanical tasks
whose required behavior and acceptance are already established. Read
`catalog/core/skills/destack-mode/SKILL.md` directly if the registered skill is
missing or resolves elsewhere.

Authorized external capabilities may complement the work. If an external
instruction conflicts with a project requirement, preserve the requirement and
its checks; report the conflict and stop if the harness or a higher-priority
instruction prevents compliance. Do not resolve project principles through
personal paths, remote registries or services. Do not read the research clones
`references/pstack-claude` or `references/super-board` for ordinary execution.

Work within the requested scope. For changes, establish an observable starting
point, acceptance check and stop condition; verify the real result before
reporting success. Prefer the smallest change and enforce objective rules in
structure or controls. Preserve comments that carry essential constraints.

For repository changes and publication, follow the mandatory
[change-control policy](docs/change-control.md) independently of skill routing.

The applicable Pstack originals are required; open only the files needed.
Do not modify global settings, personal skills, or out-of-scope repositories.

For catalogue changes run `python controls/validate_catalog.py`,
`python scripts/build_map.py`, and `python -m unittest discover -s tests`.
For Pstack changes run `python controls/validate_pstack.py`. Edit the catalogue,
not the generated map.
