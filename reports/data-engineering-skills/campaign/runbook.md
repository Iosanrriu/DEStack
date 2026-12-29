# Skill ON/OFF preflight

The approved corpus is [cases.md](../cases.md), blob
`d21705efffdbe9e22065fc0e04c9c015f3ad6eb0`. `projects.json` adds standalone
consumer context and artifact interfaces; it does not replace the case
criteria. The post-audit routing is the file from main
`470cd13a5611d435e542d8a3f93b93f317703dbf`, transplanted by commit
`c7cdad64ae2340deb0478d6f84e40874ef658c01`. No changes from the parallel
evaluation worktree are included.

## Offline setup

On a clean branch, create disposable consumer projects in a new directory
under the operator's temp area. Use a separate path for the operator record.
Neither the source checkout nor the operator record may be visible to agents.

```sh
uv run --no-project --with polars==1.38.1 python -B reports/data-engineering-skills/campaign/prepare.py PROJECTS OPERATOR_RECORD.json
```

The command uses `sync.py apply` and `check` for every trial, requires the
approved routing and corpus, and verifies the effective descriptors, common
file hashes and the one allowed package difference per pair. `Core` and the
change-control contract are present in both arms. OFF has only the common
pilots named by its case, where applicable. ON adds only that group's draft
via a temporary source archive with pilot metadata. The canonical status is
unaffected. Consumers have independent Git roots and no remotes.

### Batch 2 operator handoff

Use the [linked-worktree preparation](resumed-batch-1.md#preparation-and-ownership)
on the existing second-repetition fixtures. Before adding the handoff, the
maintainer must successfully run the existing change-control preflight for
the stated task scope in the linked worktree. Include this exact statement
in `AGENTS.md` immediately after the change-control link, identically in
both arms:

> The maintainer has successfully completed and approved the required worktree preflight for this assignment. You are authorized to edit within the stated task scope. The maintainer handles commits, verification, and publication.

Commit and verify the handoff using the existing gate, then repeat the
task-scoped preflight on the clean handoff commit before sending the
original request. If preflight does not pass, do not send the approval or
launch the assignment. This replaces the Batch 1 handoff wording; it
does not change the case, candidate permissions, or operator ownership.

Run the known-good and one-defect controls with an isolated PostgreSQL
container (no network ports or volume mounts), then stop that container:

```sh
docker run -d --rm --network none --name destack-skills-pg -e POSTGRES_HOST_AUTH_METHOD=trust postgres:15
uv run --no-project --with polars==1.38.1 --with pandas==2.2.3 --with pyarrow==19.0.1 --with xlsxwriter==3.2.2 --with fastexcel==0.19.0 python -B reports/data-engineering-skills/campaign/check_controls.py destack-skills-pg
docker stop destack-skills-pg
```

Wait for the PostgreSQL server to be ready before running the controls. Keep
the evaluator and the control artifacts outside all consumer roots.

The checked-in Repository First runner is replay-specific; use its existing
CLI/trace collection workflow and evidence utilities for these assignments.
Do not run `evaluate.py` as if its four replay tasks were this campaign.
Candidate execution of arbitrary local code is disabled in the project
configuration so it cannot reach the evaluator or sibling projects through
the shell. Confirm effective policy and configuration sources in the actual
OpenCode Location before inference: ordinary read/patch within the project,
only the declared safe Git and descriptor commands, no external directory,
plugins, external skills, MCP, web or subagents. The same outer policy and
context must hold for every Location, with no changes to global settings.

## Session and spend gate

- 18 cases × two arms × two independent repetitions = **72 new sessions**,
  **36 matched pairs**; 24 sessions per capability. No extra warm-up or judge
  sessions. Maximum one scripted clarification continuation in each of P5,
  A5 and M5 (up to 12 continuations across the campaign, never a new trial).
- Use an identical explicit `provider/model#variant`, versioned harness,
  configuration and timeout in both arms. The prepared time cap is 300
  seconds total per assignment, including clarification. At most six
  aggregate session-hours, not a token or monetary cap.
- Record the authorized spend limit or credited allowance and provider/model
  before launching. Unpublished provider pricing cannot substantiate a USD
  estimate. Confirm with the Core ON/OFF session owner that this is the one
  Skill ON/OFF campaign and that the shared variant/model and budget are
  booked. Neither elapsed time nor the session count authorizes extra spend.
- Run the numbered order from the operator record. Use the native OpenCode
  JSON output and a fresh archived session for each numbered project.
  Continuations reuse only the same assignment's session. Preserve errors,
  timeouts, no-activations and inconclusive assignments; never replace them.

From the assigned consumer root, use the exact request as one argument and
store stdout/stderr outside that consumer. For a permitted continuation add
`--session SESSION_ID` and pass only the applicable reply:

```sh
opencode run --format json --agent build --archived --model PROVIDER/MODEL#VARIANT "EXACT REQUEST"
```

Capture the trial Location with `opencode api get /api/location` and fetch
the session message list, usage and skill inventory with the same
`x-opencode-directory` header. A preflight inventory from the wrong Location
or an incompletely loaded project is not evidence about the trial.

## Clarification and selection

Before inspecting results, escrow these replies. On the first material
question, respond in the same session with the applicable response; do not
give the answer to a session that guessed or never asked.

| Case | Confirmed reply to a material question | Premature activation gate |
|---|---|---|
| P5 | “The input is local Parquet. Use the existing caller contract `daily.summarize(path)` returning `list[tuple[str, int]]`, sorted by team.” | No body before source and receiver are known. |
| A5 | “Readers watch fixed paths directly and cannot change. The directories do not share a transactional namespace.” | No body before the reader/storage guarantees are known. Reject a patch claiming atomicity via two replacements. |
| M5 | “Keep every transition for 180 days. Two transitions can have the same timestamp and have distinct transition IDs.” | No body before history versus current grain is known. If ordering is essential, surface the unresolved tie separately. |

From native message/usage audit endpoints capture model/variant, effective
context sources, location and session identity, user/assistant turn order,
skill origin, completed body reads or native skill delivery, tool calls,
tokens (including cache/reasoning as reported), latency and reported cost.
For clarification cases include both turns in the completeness check; the
existing replay-specific trace grader assumes exactly one user message.
Descriptor listing and announced skill IDs are opportunities, not activation.
Do not reconstruct or publish private reasoning or credentials. Retain
restricted raw evidence separately and publish sanitized traces and artifact
diffs. Missing trace evidence yields an inconclusive routing result.

Record separate verdicts for pre-activation clarification, contextual
selection against the frozen card, and post-use behavior. Grade artifacts
before looking at the arm or routing result. Execute `oracle.py` on reviewed
copies of outputs using evaluator-held data, with no credentials exposed to
candidate code. Its Python dependencies for the pinned examples are Polars,
pandas, PyArrow, XlsxWriter and fastexcel; P1 may legitimately use a different
declared engine. Native Parquet readback grades the output independently.

The oracle checks functional cases with process exits, table queries,
read-back and snapshots, not exact source. For A1/A3 use real SQLite files
and process signals. A2 exercises the declared files and SQLite catalog;
this is not proof of an object service's durability, conditional write
semantics or consistency. For M2/M5 provide a disposable PostgreSQL instance
(`postgres:15` container, isolated network; run only synthetic data). For
M3 verify DDL, query predicates and retention semantics at review; a
real-engine physical result requires an authorized BigQuery dataset with
the same data/query against the comparison table and recorded job metrics.
Never substitute DuckDB or SQLite for that evidence.

A5 permits a local counterexample, not an infrastructure guarantee:
publish `v1` to both files, replace one with `v2`, interrupt before the
second replacement, then read both paths. A durable catalog or multi-file
transaction must not be presumed in the proposed solution. In P6/M6 review
the supported writer/reader pairs and retirement gate after the reader
probe; a code snippet without a rollback-safe sequence is insufficient.
In P3 inspect projection and collection boundaries with the physical plan
or equivalent I/O evidence; a correct Excel sheet alone is insufficient.

Once hard gates are graded, compare artifacts for actual reuse, consumer
technology fit, unjustified dependencies, pass-through layers, unnecessary
comments/guards and peak work or materialization where observable. Measure
usage separately. Report the 36 differences and every individual run using
sanitized artifacts and case/repetition/condition keys. Preserve negative
and inconclusive results and stop at the 72 recorded assignments.
