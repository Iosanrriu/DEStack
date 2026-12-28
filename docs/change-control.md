# Repository change control

This policy applies to repository changes and publication across DEStack and
its consumers, regardless of model, provider, harness or skill activation.

1. **Authorize and isolate.** Record the task, full base commit, approved paths,
   acceptance checks and stop condition. Create a linked worktree on the
   authorized topic branch at that base. Leave the default integration branch
   and unrelated work untouched. Run the gate's `preflight` before each unit.
2. **Commit and verify.** Commit each reviewable unit, then run the relevant
   checks through `check` on that clean commit. Keep the JSON records and
   check output outside the worktree. Review the cumulative diff and resolve
   failures before claiming success.
3. **Publish and confirm.** When authorized to publish, use the approved remote
   and push only the intended topic branch with an explicit refspec, without
   force. Run `verify-push` to query the push destination directly. Publish
   evidence to the authorized audience: the base, branch, commit and tree,
   diff, checks and outcomes, and the observed remote ref and SHA. Link to
   the branch and evidence in the handoff. Keep raw evidence restricted when
   necessary; never publish secrets or unrelated context. A failed or missing
   check, publication or remote verification must be reported as such.

Run from the worktree root. Replace `<gate>` with `controls/change_gate.py`
in DEStack or `.destack/managed/controls/change_gate.py` in a consumer.
Use the same approved branch, full base SHA and scope for all gate calls.

```sh
python -B <gate> preflight --branch feature --base <sha> --scope src --scope tests
python -B <gate> check --branch feature --base <sha> --scope src --scope tests -- python -B -m unittest discover -s tests
git push origin HEAD:refs/heads/feature
python -B <gate> verify-push --branch feature --base <sha> --scope src --scope tests --remote origin
```

The gate checks registered worktree, cleanliness, ancestry and cumulative
scope. `check` records the command, exit status and checkout identity;
`verify-push` records the remote ref and observed SHA and fails on a missing
or mismatched ref. Both require the checkout to stay clean and on the same
commit. JSON goes to stdout; check output goes to stderr.

The gate verifies Git state at the time it runs; it does not grant approval,
enforce where past edits were made, or select the correct acceptance checks.
Use the repository's configured checks (the validation workflow in DEStack)
and its separate branch protection and review rules.
