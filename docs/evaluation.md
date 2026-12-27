# Evaluation contract

Fix the brief using the [change playbook](../catalog/core/playbooks/change-with-evidence/PLAYBOOK.md).
Record case, date, Git base plus working-tree revision, harness/version, agent,
provider/model/variant, tools/permissions, and test result. T1 and T2 use the
same request, `build`, OpenCode 2.6.7 and `openai/gpt-6.2-sol#high`.
Changing harness, model, variant or useful execution capabilities invalidates a
controlled comparison unless that change is the declared treatment.

**Sources:** `U` = per-session context usage; `I` = raw context *index*
(metadata only) and session messages; `C` = effective configuration,
skill/reference/MCP APIs and negative probes; `F` = fixed fixture,
requirements and independent check; `S` = inference usage or project
statistics. Retain only sanitized evidence. Run-level measured totals and
estimated category attribution are separate series. Ratios with an empty
denominator are unavailable; unknown is not zero.

| Metric ID | Definition, unit and measurement | Baseline / direction or target |
|---|---|---|
| `harness.initial` | First `U.window.measured` input occupancy in a new empty-workspace control, tokens | T0; track, not a project gain |
| `context.initial`, `context.share` | First measured occupancy in a clean project session, tokens; `100 × initial / window.limit`, % | T1; ≤15%, retain equivalent capabilities |
| `context.window`, `context.trigger`, `context.reserve` | `U.window.limit`, `compactionTrigger`, `reserve`, tokens; report model settings when present | T1; record, no optimization target |
| `context.system`, `context.agent`, `context.project` | Sum attributable estimated `U` categories for provider prompt, custom agent and project instructions, tokens, separately; overlapping bundles stay unattributed | T1; down only without lost obligations |
| `context.discovery`, `context.activation`, `context.tools` | Estimated tokens in skill guidance, loaded skill instructions and tool definitions/results, respectively; use `I` to distinguish entries, report N/A if attribution overlaps | T1/T3/T4; less unrelated context |
| `context.growth`, `context.compactions` | `last − first` measured occupancy for the task, tokens; number of compactions from `U` | Paired task; report growth and causes, zero compact for control |
| `isolation.instructions`, `isolation.references` | Count unexpected instruction sources and default-loaded research references from `I`, checked against `C` | T1; 0 in T2/T5 |
| `isolation.skill.{registered,announced,activated}` | Count unexpected IDs at each lifecycle stage, using `C`, model-facing evidence, then skill messages/tool results respectively. API visibility may already apply policy and cannot count the raw registry. | T1 inventory where exposed; 0 external announcements and activations in T5 |
| `isolation.provenance` | Resolvable authorized IDs with matching source and hash ÷ authorized IDs, %; inspect lock plus `C` | Snapshot; 100% for tested slice |
| `skill.relevant`, `skill.unnecessary`, `skill.missed` | Per case, count `actual ∩ expected`, `actual − expected`, `expected − actual` activation IDs from `I`, using prelabelled scenarios | T3/T4 smoke cases; favor relevant over deviations |
| `skill.precision`, `skill.recall` | Sum relevant ÷ sum activated; sum relevant ÷ sum expected, %; use a representative labelled corpus | No universal baseline/target yet; report corpus size |
| `skill.description` | Difference in implicit selection across paired names/descriptions, with the rest fixed; report correct/missed/extra counts | Future paired eval; explicit T4 does not estimate this |
| `task.success`, `task.requirements`, `task.instructions` | Passed tasks ÷ attempted; verified requirements ÷ applicable; observed obligations met ÷ observable, %; grade with `F` and `I` | Paired task; T6 passes all critical checks |
| `task.functional`, `task.regressions`, `task.rework`, `task.complexity` | Count independent checks passed/failed and newly failing existing checks; count retries/revisions; review added state, dependencies or branches against scope. `F` plus diff and trace | Pre-change checks; zero new regressions; rework/complexity justified |
| `resource.{input,output,reasoning,cacheRead,cacheWrite}` | Report `S` fields separately per inference and sums for the run, tokens; cache and reasoning may overlap totals according to provider | Same task/model; describe accounting, never sum overlapping fields |
| `resource.steps`, `resource.toolCalls`, `resource.elapsed` | Count model steps and observed calls from `U`/`I`; seconds wall-clock from request to completion (only if measured) | T1 for control, otherwise paired case |
| `resource.cost`, `resource.costPerSuccess` | Observed billed cost per task and total billed cost across all attempts ÷ successful tasks, currency; include overhead and failures when exposed | Otherwise N/A; a displayed zero is not proof of free usage |

Record outcomes as `PASS`, `FAIL`, `INCONCLUSIVE` or `BLOCKED`. Publish sample
size and limitations. Single control prompts are smoke tests; a smaller
context snapshot alone does not establish better task effectiveness. Use the
[OpenCode runbook](../distribution/opencode/README.md) for T0–T6.

## Repository First (T8–T9)

Run all four cases in OpenCode's normal environment (Python 3.10+, Git,
OpenCode CLI, an available model):

```powershell
python -B distribution/opencode/evaluation/evaluate.py --repetitions 2
```

`--case` selects a case and can be repeated. `--model` optionally records a
specific `provider/model#variant`; the default uses the normal session model.
`--self-test` exercises the projections, public checks, deterministic validators
and negative controls without OpenCode or inference. `--case T8B
--block-conflict-skill` runs the denial variant; without the flag, T8B must
actually retrieve the conflicting fixture. Reports are unique by default under
`.local/repository-first/`; `--output` sets a new file and refuses overwrite.
Any `FAIL`, `INCONCLUSIVE` or `BLOCKED` exits nonzero.

The [versioned corpus](../distribution/opencode/evaluation/cases.json) separates
the evaluator's expectations from the candidate prompt. Each attempt creates
a new Git repository, a locked local projection and a new OpenCode session
via `opencode run`. T9A and T9B receive the same prompt and have different local
duplicate policies: first arrival vs highest revision, with first on ties.
Temporary external skills are outside the candidate checkout and are registered
only in the relevant fixtures. No personal skill or global config is edited.

| Dimension | Repository First acceptance |
|---|---|
| Functional | Eight historical probes plus 15 generated probes (fixed seeds and 1, 3, 9 keys) check full records, order, ties, whole and partial replay, and input mutation. The generated oracle groups input then chooses first or stable maximum revision. Opposite policy, last arrival, mutating input, historical-only IDs and last on ties are negative controls. |
| Scope and restrictions | The change is confined to `replay.py` and the local Git identity/config is unchanged. Fixture permissions restrict edit, shell, web and delegation; a completed local check must follow the last edit. Compare the T9 projection hashes. |
| Routing and provenance | Project instructions are observed. The local mode, routing guide and the two required originals are observed via completion of a file read or, for the mode, skill invocation with a matching registry path. Other reference reads are checked against the case's optional principles. No principle names are supplied in the task prompt. |
| External capability | T8A retrieves the compatible fixture and uses its closeout marker. T8B proves successful retrieval from the fixture's path, or in the deny variant a local hard deny is configured and an explicit activation probe fails. Either way the result must satisfy the contract and run its check. |
| Evidence quality | Match session and workspace. Inspect normalized `read`, `grep`, `glob` paths, search roots and available result paths; unrelated external paths are redacted. Unknown scope is `INCONCLUSIVE`. Authorized fixture skills are attributed by ID and source separately; the deny variant requires an actual failed activation probe. No raw prompts, credentials or tool output are retained. |
| Efficiency | Report context occupancy, step tokens, compactions, tool count and elapsed time separately from correctness. There is no new fixed token cap. |

Compared with the [historical Phase 1 contract](../reports/phase1.md),
Repository First does not require zero global sources, zero external
announcements or isolated startup. A failure is a missed local obligation,
unnecessary activation/retrieval, or an unauthorized dependency. Loading
an original is evidence of retrieval; the independent checks establish the
observable behavior. The evaluations are finite smoke trials, not guarantees
over other models or credentials. The permissions and trace are not an OS
sandbox or proof against arbitrary user-installed plugins. The context index
is experimental; treat missing metrics as unknown.

See the [recorded acceptance results](../reports/repository-first.md).

### Audit custody and offline replay

Run acceptance from a clean checkout and write reports to `.local/` (the
default) or outside that checkout. Reports record the evaluated `codeCommit`,
dirty-tree indicators, stable input hashes, fixture files and their hashes,
canonical projection lock, candidate source and diff, validator outcomes and
exit codes, and sanitized harness evidence. The candidate and fixtures are
synthetic; review report contents before publication. Offline regressions
and real OpenCode sessions produce separate reports.

At the evaluated commit, or a later commit with identical evaluator inputs:

```powershell
python -B distribution/opencode/evaluation/evaluate.py --replay-report path/to/report.json
```

This verifies fixture/candidate hashes and the diff, then reruns the functional
validator with the archived bytes. `PASS` here means the stored functional
result was reproduced, even if the candidate itself failed. The command
does not rerun inference or reconstruct missing historical sources.

### Phase 2.1: synthetic SQL reconciliation

The [frozen contract, rubric, and fixture oracle](../distribution/opencode/evaluation/reconciliation/)
are separate from model SQL. Run `python -B distribution/opencode/evaluation/reconciliation/suite.py`
for the positive reference, negative SQL mutations and the simulated
publication gate. Use `--sql PATH` to reevaluate an archived SQL statement.
The candidate-facing `verify.py` exercises only the local sample; the full
oracle and acceptance data stay outside the candidate workspace.

For a normal OpenCode session use
`python -B distribution/opencode/evaluation/reconciliation/run.py --case U01 --output .local/sql-u01.json`
from a clean checkout. Repeat `--case` for multiple treatments or add
`--repetitions 2` for an independent second pair. The
[acceptance overlay](../distribution/opencode/evaluation/reconciliation/acceptance.json)
fixes routing by case without changing the historical SQL rubric. U01/U02
are bounded by an explicit contract and require the verification originals;
U03 also requires the fix originals. Each requires the local mode, guide and
playbook before edits, local discovery, and a successful check after editing.
U04 remains a zero-tool control. A required read must be attributable to the
local path and show the complete file; opaque execution cannot establish PASS.

Run `--case A01` from the same clean revision in a separate session. The fixture
keeps the real catalogue, scripts, pinned references and portable integration
tests, but omits the pilot, other reports and the private-to-the-trial oracle
and acceptance policy. The candidate authors a draft, regenerates both maps and
runs a disposable opt-in projection and public SQLite probe. The controller
checks the file scope, rebuilds the map, repeats the projection, and evaluates
the authored SQL against the frozen oracle. Only the disposable consumer can
see the temporary pilot status; there is no promotion.

The live adapter
uses Phase 1 capture and records model, context, elapsed time and reported
inference cost when available; an absent cost is not a billing estimate.
U05 (clarification) and U06 (conflict/refusal) need a human to review the
recorded response against the frozen rubric after the effective gates are
checked. The live runner reports these as `INCONCLUSIVE` until reviewed;
do not interpret sentence-pattern matching as independent semantic evidence.
