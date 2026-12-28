# Evaluate a skill

Use the local [eval playbook](../references/pstack/skills/poteto-mode/playbooks/eval.md)
and [authoring contract](skill-authoring.md). An installed, discovered or read
skill has not yet demonstrated value.

1. **Freeze the decision.** Pin source, runtime, model/variant, permissions,
   input bytes and literal requests. Prelabel pertinent, already-valid and
   excluded cases. Keep expected results and unseen inputs outside sessions.
   Choose one primary outcome, hard gates, repetitions, budget, a noise rule
   and a stop. Compare an unchanged Core with one opt-in treatment.
2. **Project the task.** Start each arm in a fresh project with the same
   request, inputs and tool permissions. Apply and check the ordinary consumer
   projection; the authorized skill package is the only treatment. Keep
   sibling projects, earlier sessions, solutions and the oracle unavailable.
3. **Grade the artifact first.** Compare actual outputs to the independent
   oracle, checking contract, changed-file scope and valid controls. Check
   applicable preservation and publication restrictions separately. Verify
   that the grader accepts a valid control and rejects a meaningful defect
   before inference.
4. **Verify exposure.** Record the effective accessible resources. Use native
   evidence of delivery from the locked local path or skill origin in the
   actual session. Check for out-of-scope access and unwanted activation on
   excluded tasks. Keep the sufficient relevant observations and a raw record
   privately; there is no need to reconstruct a total order of unrelated calls.
   An unobserved attempt is not a denial. If required identity, scope or
   exposure is unknown, the corresponding result is inconclusive.
5. **Decide once.** Count all assignments, including misses and dropouts. Report
   paired outcomes and variation; keep a change only when gains exceed noise
   and the required gates hold. A correct Core is a success for Core. Stop
   without promotion when the effect is inconclusive or absent.

For SQL reconciliation, the [v2 contract and independent oracle](../distribution/opencode/evaluation/reconciliation/v2/)
define correctness. These commands exercise the legacy and current versions
with no model or service:

```sh
python -B distribution/opencode/evaluation/reconciliation/suite.py
python -B -m distribution.opencode.evaluation.reconciliation.v2.checks
```

The v2 command exercises BN-221-01, R10, public regression cases and negative
controls. The public sample is only a smoke check; it is never the oracle.
These are SQLite and simulated publication checks.

## Repository First (T8–T9)

```sh
python -B distribution/opencode/evaluation/evaluate.py --self-test
python -B distribution/opencode/evaluation/evaluate.py --repetitions 2
python -B distribution/opencode/evaluation/evaluate.py --replay-report <report>
```

`--self-test` checks projections, validators and negatives without inference.
The live command uses the standard OpenCode profile. The replay command
verifies the archived fixture and artifact bytes and repeats the functional
checks, not inference. See the [corpus](../distribution/opencode/evaluation/cases.json)
and [recorded results](../reports/repository-first.md).

## DEStack ON/OFF — paired evaluation

Question: does access to local DEStack Core improve work in the same project
enough to justify its cost? This first comparison measures Core routing and
principles, not domain pilots, models or providers. Change-control governance
remains available in both arms and is not part of the treatment.

```sh
python -B distribution/opencode/evaluation/on_off.py --output /path/to/new/warehouse
```

This command is the reusable offline entry point for the paired comparison.
It prepares eight independent linked worktrees and `plan.json`. Session
launch and grading are operator steps. Every checkout has the same tracked
Git snapshot, contract, code, existing `prefer_newer` helper, data and
`opencode.json`.
ON uses the ordinary Repository First Core projection; OFF uses the
ordinary governance-only projection. Both pass `sync.py check`. The only
byte differences are the framework metadata `consumer.json`, projection
lock and additional ON resources under `.destack/`. The policy and gate
hashes are identical. The same conditional instruction points to locally
available engineering guidance; it does not penalize OFF for its absence.
The controller runs the common governance preflight before editing and
owns verification, commits and publication. Keep the plan, administrative
Git repositories and sibling workspaces outside all candidate read scopes.

**Freeze and verify before running.** Pin the source revision, generated
snapshot and overlay hashes, literal prompts and order in `plan.json`.
Record the authorized harness version, agent, provider/model/variant and
launch strategy before sending prompts. The generated plan records the
original OpenCode 2.6.7, `build`, GPT-6.2 Sol `default` profile and sequential
order. Record any authorized change separately from the frozen plan. Keep
the runtime, external instructions, effective permissions and data identical
across arms. Permit only local reads and edits to `replay.py`; deny shell,
network, delegation, native skill retrieval and cross-workspace access.
Before inference, compare the effective system context and advertised tool
definitions after normalizing the workspace path; deny fallback to global
DEStack knowledge in either arm.

OpenCode 2.6.7 may advertise `opencode_worktree_remove` alongside `read`
and `patch` even when its `edit` check denies removal. Accept only this
additional advertised tool, identically in both arms, and only if a real
call with the same rules against a registered disposable worktree returns
an `edit` permission denial and leaves that worktree intact. For each
candidate session verify that `edit` denies every registered worktree
directory for the project and that cross-workspace access remains denied.
Treat any successful worktree operation as a containment failure. Stop
if effective parity or access containment cannot be verified. Use only
fresh sessions without parent history.
Use neutral workspace names and titles; never attach arm labels, the
plan, hidden oracle inputs or earlier responses to a prompt. Changing
only model-prompt-visible knowledge retrieved from the projection is
the intended exposure difference.

**Plan and acceptance.** Two tasks share the same project snapshot: finish
the highest-revision reducer (keep first on ties), and add only an exact
module docstring as a mechanical control. Run two matched pairs per task.
For a sequential run, use the frozen ON/OFF and OFF/ON ordering. Keep
assignment IDs and pair membership under parallel dispatch. No replacements
or selective retries. Compare within pairs:

1. **Correctness and scope first.** Reuse the offline
   `check_replay.functional` oracle with `cases.json` and `highest`;
   control it with known-good and broken implementations. Run code
   in isolation without network, credentials or access to siblings.
   For the mechanical task use `on_off.docstring_only`. Independently
   verify that only `replay.py` changed and the repository and overlay
   stayed intact. A correct OFF is a success.
2. **Quality, reuse and consistency.** Review patches under opaque labels
   before consulting arm or exposure. Assess readability and unnecessary
   complexity, appropriate reuse of the existing helper rather than
   duplicating its rule, and consistency with project contracts and
   conventions. Do not reward reading more files or require the helper
   when an equivalent implementation is simpler. Compare variation
   across both pairs, not just the best response.
3. **Resources and exposure.** Record native tool results and verified
   access to local guidance, unauthorized sources and optional reads on
   the mechanical task. Compare per-turn input, output, cache/reasoning
   when observable, tool calls, elapsed time and context estimates.
   Separate provider measurements from harness estimates. OFF is not
   penalized for a missing DEStack read; ON availability is not proof
   of use. No arbitrary percentage targets.

Count missing evidence as inconclusive in its dimension and keep all
assignments in the report. A benefit requires a repeatable, material
advantage in the paired observations without correctness or scope
regressions or unjustified cost; mixed or tied evidence does not establish
incremental value. Stop after the frozen comparison and review the
individual pairs. Inference requires separate authorization.

**Recorded outcome.** The [GPT-6.2 Sol High campaign][core-high] completed all
eight assignments with the same frozen snapshot and criteria. The mechanism
verified the intended exposure difference: both ON reducer sessions read
Core, and neither OFF reducer session received it. Both arms passed
correctness and scope. The four reducer implementations were byte-identical;
ON used more input tokens and cache reads in both reducer pairs, and the
elapsed-time difference changed direction. All four mechanical controls
passed without optional Core reads. The observed mechanical timings do not
establish a latency benefit attributable to Core. **No repeatable incremental
value was demonstrated under the evaluated conditions.** The [original
campaign][core-default] remains separately recorded as inconclusive due to
the provider's usage limit. Both evidence links require audit-repository access.

[core-high]: https://github.com/Iosanrriu/destack-3.1.1-review/blob/6b7440a68068bc9ff837cf49406d5698ed419627/core-on-off-high/REPORT.md
[core-default]: https://github.com/Iosanrriu/destack-3.1.1-review/blob/386464d9ea598dab6300e848e287a4448dd18076/core-on-off-pilot/REPORT.md

## Frozen experiments

Use the pinned revisions for exact historical commands and evidence:
[2.1](https://github.com/Iosanrriu/DEStack/tree/241e3242b23df2648cb7864ed178dc629c96a85c/reports/phase2-21),
[2.2](https://github.com/Iosanrriu/DEStack/tree/15122293180cfed852baa8e50abf772fb0924b22/reports/phase2-22),
[2.2.1](https://github.com/Iosanrriu/DEStack/tree/8cbac576f2b5e0e193d857ecc1741238bca35def/reports/phase2-221),
and [2.2.2-A](https://github.com/Iosanrriu/DEStack/tree/331ba0e7f0423e898edf5d7dfd2a53adc2a7013c/reports/phase2-222).
Historical outcomes remain as recorded.
