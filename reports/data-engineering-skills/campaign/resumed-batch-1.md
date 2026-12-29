# Batch 1 — corrected consumer preparation

See the [corrected execution and evidence](resumed-batch-1/README.md).

The [historical evidence](batch-1/README.md) remains intact and inconclusive
for artifact outcomes. Resume only the 20 unlaunched assignments:
`033–034, 037–038, 041–042, 045–046, 049–050, 053–054, 057–058, 061–062,
065–066, 069–070`. These are the first-repetition pairs for A3–A6 and
M1–M6 from the original operator record. Preserve their recorded order.
The corrected execution is a separate cohort; do not pool it with the
historical sessions. No Batch 2 assignments are included.

## Preparation and ownership

Reuse the [Core ON/OFF worktree mechanism][core] on each existing clean
consumer. The fixture commit, data, projection files, permitted domain
packages, literal request and case criteria are the originals. Use a new
administrative clone and worktree for each previously unlaunched assignment,
outside the source checkout and the original consumer roots:

```sh
git clone --bare --no-local ORIGINAL ADMIN
git -C ADMIN remote remove origin
git -C ADMIN -c core.autocrlf=false -c core.hooksPath=.git/no-hooks worktree add -b project-update WORKTREE FIXTURE_SHA
```

From the worktree, run the projected `change_gate.py preflight` on
`project-update`, base `FIXTURE_SHA`, scope `AGENTS.md`. Keep the existing
project instructions and add this sentence immediately after their
change-control link, identically in both arms:

> The maintainer preflights the worktree and handles commits, verification, and publication.

Commit that one-file handoff before opening a candidate session. Run the
existing gate `check` on the clean commit and confirm that `AGENTS.md` is
the only tracked difference from the frozen fixture. No projection rebuild
is needed. Record the resulting baseline SHA for each assignment. The
operator runs `preflight` for the case's implementation scope on that
baseline, then handles delivery commits, verification and evidence
publication. The candidate edits the authorized artifact in the prepared
worktree under the previously effective permissions; there is no need to
grant additional Git or shell operations.

Use the existing [runbook](runbook.md), `openai/gpt-6.2-sol#high`, OpenCode
2.6.7 and the same candidate permissions in both arms. Verify the live
Location and containment, including an `edit` denial for all registered
worktree directories. Start with A3 only. Check for actual delivery and
run its frozen oracle independently; a functional failure does not block
the other cases if the execution environment works. Then use at most four
pairs at a time within existing credits and the runbook time limit. Stop
launching for a systemic environment failure, a critical containment failure,
or the authorized resource limit.

[core]: https://github.com/Iosanrriu/DEStack/blob/5890bb90a62d0ffc9d082a93a7248e5b0455abbc/distribution/opencode/evaluation/on_off.py
