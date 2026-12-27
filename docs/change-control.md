# Changes in DEStack

Create a linked worktree on the operator-authorized branch and base. From that
worktree, use the approved branch, full base SHA and paths in both commands:

```sh
python -B controls/change_gate.py preflight --branch feature --base <sha> --scope scripts --scope tests
python -B controls/change_gate.py check --branch feature --base <sha> --scope scripts --scope tests -- python -B -m unittest discover -s tests
```

The first command checks the clean checkout and the cumulative base-to-HEAD
diff. Repeat before each unit, with the same base and scope or with newly
approved inputs. Commit each unit normally. The second command runs one of the
pertinent checks against a clean commit and emits JSON with commit, tree,
command, exit code and whether the checkout remained clean and on that commit.
Redirect stdout outside the worktree if retaining the record; check output goes
to stderr. Use the [workflow](../.github/workflows/validate.yml) to select checks.

The local guard relies on operator approval of its inputs and covers the
cumulative diff. CI exercises the tree it checks out, including on PRs, without
attesting where it was edited. Required PR checks and review are configured
separately in GitHub branch protection.
