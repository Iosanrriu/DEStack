# Phase 1 — independent audit remediation

Audited baseline: `1418a5026bf209a07a1587525c18f409fc5777cb`. Evaluated
implementation: `8ccbd9f4be58228d4010310a3bfb31fcb11d1820`. The regression
driver was run against both revisions in clean detached worktrees.

| Finding | Regression | At the audited baseline | At the evaluated implementation |
|---|---|---|---|
| F01 | `test_F01_complete_inventory`, `test_F01_link_even_when_bytes_match` | `check` accepted an extra skill and a symlink to matching bytes. | The legitimate projection passes. Extra, altered, missing and linked files fail; `apply` leaves the divergent files alone. |
| F02 | `test_F02_unseen_identifiers_and_ties` and runner controls | The historical-ID-only candidate passed both policies' eight probes. | Those eight probes are unchanged. Fifteen added probes reject the historical-ID-only, wrong-policy, last-arrival, mutating and wrong-tie candidates; correct first and highest candidates pass. |
| F03 | `test_F03_provenance`, `test_F03_native_search_arguments_and_results` | Unapproved external search, missing search scope and an unsubstantiated 404 claim could pass. | Local and authorized skill access passes; external file search is rejected; unknown scope is inconclusive. Configured denial and observed activation failure are recorded separately. |
| F04 | `test_F04_lock_bytes_ignore_enumeration_order` | Reversed enumeration produced a different lock hash. | Independent projections produce equal lock bytes and SHA-256 after reversal; modified content is rejected by F01. |
| F05 | `test_F05_offline_report_retains_candidate_and_custody`, `--replay-report` | Reports lacked candidate bytes, diffs and sufficient source custody; the recorded base was the parent of the published historical work. | New reports bind the exact code commit, clean tree, input hashes, fixtures, candidate bytes, diffs, validator exits and sanitized trace. |
| F06 | `test_F06_ci_runs_offline_controls` | The workflow had no offline evaluator step. | The workflow invokes `evaluate.py --self-test`; its nonzero status fails the step. |

Implementation files: [`sync.py`](../../scripts/sync.py),
[`cases.json`](../../distribution/opencode/evaluation/cases.json),
[`check_replay.py`](../../distribution/opencode/evaluation/check_replay.py),
[`evaluate.py`](../../distribution/opencode/evaluation/evaluate.py),
[`evidence.py`](../../distribution/opencode/evaluation/evidence.py),
[`test_audit_remediation.py`](../../tests/test_audit_remediation.py),
[`validate.yml`](../../.github/workflows/validate.yml),
[`distribution/README.md`](../../distribution/README.md) and
[`docs/evaluation.md`](../../docs/evaluation.md).

## Reproduction

From the implementation checkout, point the current regression driver at an
adjacent detached checkout of the baseline. It should exit 1 there and 0 with
the override unset:

```bash
git worktree add --detach ../destack-audited 1418a5026bf209a07a1587525c18f409fc5777cb
DESTACK_AUDIT_ROOT=../destack-audited python -B tests/test_audit_remediation.py -v
python -B tests/test_audit_remediation.py -v
```

The [deterministic command log](deterministic-checks.json) records the baseline
failures and exact final check commands and exit codes. The CI offline command
also exited 0 with only Git on `PATH`, no OpenCode executable and no provider
credentials exported.

The [initial normal](initial/opencode.json) and
[initial denied](initial/opencode-denied.json) reports are retained as
diagnostic evidence. The initial denied runner exited 1 because custody did
not remain stable: concurrent map generation changed the checkout's reported
status on Windows due to LF/CRLF conversion. The generated Git content was
unchanged. Final acceptance ran separately from map generation.

| Final run from a clean checkout | Result |
|---|---|
| [Offline](offline.json) | 8/8 passed; both T9 projections have identical canonical lock hashes. |
| [OpenCode normal](opencode.json) | 8/8 passed, including actual retrieval of the compatible and contradictory skills. Local `glob` calls were observed; external `grep` rejection was exercised by the deterministic regression. |
| [OpenCode, T8B deny](opencode-denied.json) | 2/2 passed. Both explicit probes returned HTTP 404 `SkillNotFoundError`, and both candidates ran the mandatory local check. |

The live runs used OpenCode `2.6.7`, agent `build` and `openai/gpt-6.2-sol`.
No final trial was `FAIL`, `BLOCKED` or `INCONCLUSIVE`. The
[replay log](replay-checks.json) covers all 28 saved candidates, including the
initial diagnostics, and records that a tampered candidate was rejected.

To repeat the acceptance sessions from the evaluated commit:

```bash
python -B distribution/opencode/evaluation/evaluate.py --self-test --repetitions 2
python -B distribution/opencode/evaluation/evaluate.py --repetitions 2
python -B distribution/opencode/evaluation/evaluate.py --case T8B --block-conflict-skill --repetitions 2
```

To rerun the archived candidates without a provider or OpenCode:

```bash
python -B distribution/opencode/evaluation/evaluate.py --replay-report reports/audit-remediation/offline.json
python -B distribution/opencode/evaluation/evaluate.py --replay-report reports/audit-remediation/opencode.json
python -B distribution/opencode/evaluation/evaluate.py --replay-report reports/audit-remediation/opencode-denied.json
```

Offline replay verifies artifact hashes and diffs and reruns the independent
functional validator on the saved candidates. It does not replay inference or
promote a failed session to acceptance. The provenance audit covers observed
tool arguments and results; it is not an OS sandbox.

The old T8–T9 reports remain historical: their `baseCommit` describes their
prepublication HEAD and does not establish the exact then-dirty tree or retain
candidate sources for offline reevaluation. No custody was backfilled. T0–T6
were left intact; no T7 artifact was reconstructed.
