# Project

For repository changes and publication, follow the mandatory
[change-control policy](.destack/managed/docs/change-control.md) independently of skill routing.

Use this checkout as the source of engineering principles, contracts, scope and
acceptance checks. For tasks requiring an engineering decision, including
diagnosis, data semantics, correctness guarantees, compatibility, recovery or
trade-offs, load the local `destack-mode` even if the answer or implementation is
short. Skip additional routing only for simple explanations or mechanical tasks
whose required behavior and acceptance are already established. Read
`.destack/managed/core/skills/destack-mode/SKILL.md` directly if the registered
skill is missing or resolves elsewhere.

Authorized external capabilities may complement the work. Preserve repository
requirements and mandatory checks when sources conflict. Report the conflict
and stop if a higher-priority instruction or harness control prevents compliance.
Resolve project principles from `.destack/managed/`, never from personal paths,
another checkout or a remote service.

<!-- Add this repository's contract, scope and acceptance commands here. -->
