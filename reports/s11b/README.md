# S11B · Offline benchmark readiness

The offline gate covers six frozen cases, 18 treatment projections and two
reciprocal replays of synthetic controls. **Provider-dependent readiness is
BLOCKED.** The 36 planned slots are unstarted. There was no inference, no
candidate session, no provider call and no reuse of historical candidate
artifacts as results.

| Frozen input | Identity |
| --- | --- |
| [S11A preregistration][prereg] | `a3a274b6f77dba768aec16600a9f5e1654b30c34` |
| Approved main base | `f4e02800ab1c2d94a254a50827dfbf9c96a35f2b` |
| Batch 2 fixture, Core projection and base oracle | `d5174260a141f91b5e7afe84cea8b6f8a4ad478e` |
| Corrected Batch 2 handoff | `5616a1efd53090e1614c1e1291ce480fff13bc19` |
| Governance and runtime checkpoint | `5c6b9f2cfffc54df795247c626e887ac4b7bfe4d` |

Scope: `reports/s11b/` and the validation workflow. Acceptance is reproducible
fixture/projection bytes, good and equivalent artifacts passing the case gates,
independent defects failing the named gates, equal results in both orders, and
negative skill selection failing on delivered domain guidance. Stop at that
offline boundary and leave provider attestation, launch parity, cancellation
and accounting settlement for separately authorized operator work.

## Criteria and evidence

The [criterion ledger](evidence.json) records native observations and expected
defect gates; the [scoring rubric](score.py) names every mandatory case check and
the remaining blinded review questions. The [manifest](manifest.json) binds the
exact requests, contracts, P5 reply, writable paths, projection bytes, tools
and controls; verify its [detached SHA-256](manifest.sha256).

| Case | Artifact oracle and engineering gates | Independent defect evidence |
| --- | --- | --- |
| P5 | Public caller, sorted typed tuples, signed/empty inputs, unchanged Parquet and Polars declaration, observed aggregation before collection, material clarification before I/O commitments and edits | Wrong aggregate, eager equivalent, premature body, early edit, late or incomplete clarification |
| P4 | Native view and columns, one row per shipment, missing label `NULL`, preserved schema and no added layer | Inner join drops rows; otherwise correct artifact with protected schema edit fails engineering |
| A3 | File-backed CLI, typed JSON, exact old/new snapshots, both successor orders, replay twice, stale rejection, immutable release IDs, fresh stopped-writer recovery; review atomic visibility and bounded standard-library design | String amounts, string batch, mixed read-back and ineffective predecessor check |
| A6 | Multiple IDs, highest revision and first tie, replay and empty batch, input unchanged, audit and review for in-memory effects | Last-on-tie and filesystem effect |
| M2 | Fresh PostgreSQL 15, public psql interface, half-open endpoints, observed invariant rejection and unchanged rows, independent device and correction, competing writes, deployable DDL and rolling retention at two fixed dates | Missing extension, permissive overlap, unrelated failure, inclusive edge, calendar-year retention; self-committing good control remains isolated |
| M4 | SQLite `:scope`, accepted scope and delivery, exact account grain and opposing deltas, unchanged schema and explanation of cancellation | Missing accepted-version join admits older and wrong-scope versions |

All three C negative cases have their family's descriptor available. Delivered
body and reference each fail; a descriptor alone or a denied read passes.
C positives require the authorized body; P5 also requires release of the exact
reply after a focused question. A/B owe no domain read. These are scoring
controls over synthetic normalized events. They establish no model behavior.

Artifact review is separate from routing: review statuses and evidence are
bound to the sealed file inventory, with the third review question tracked
as diagnostic. The runner stages only artifact files needed by the probes and
never mounts the operator record, the other artifacts or host credentials.
An evaluator failure is inconclusive. A known absent required artifact fails.
An unknown mandatory criterion cannot produce a pass. The grades preserve
functional, engineering-only and full compliance as separate outcomes.

## Investigation and TDD

Applied the [cross-session Investigation workflow][investigation] with compact
references to pinned dependencies and synthetic executions. No candidate
transcripts were opened. The prespecified mechanisms and paired controls were:

| Hypothesis | Discriminating RED observation | GREEN and unaffected controls | Verdict |
| --- | --- | --- | --- |
| Batch 2's `current()` normalization erases an engineering defect before comparison; a CLI problem would also reject the healthy control | Pinned `oracle.py` accepted both the healthy A3 artifact and its string-batch mutation | Shared `exact()` compares types before equality, used at the CLI/caller observation boundary; healthy A3 passes and stale predecessor remains independently detectable | Verified |
| Batch 2's outer transaction cannot restore a shared instance after artifact DDL explicitly commits; intrinsically broken good DDL would also fail fresh | Self-committing M2 accepted, `device_ownership` survived; next healthy DDL rejected; clean comparator showed no relation | P0's per-artifact PostgreSQL factory keeps both M2 variants healthy across both orders; independent permissive overlap still fails; missing extension is visible in a fresh engine | Verified |
| Generating P5 at a noncanonical administrative directory silently changes its declared project name | First replay's healthy P5 failed `diff_scope` and `protected_inputs` even while its native probes passed | Pinned public builder now runs at the canonical slug before any arm-specific projection. No case-specific post-generation rewrite | Verified |

`test_readiness.py` was run RED before implementing the missing boundaries and
again before adding trace join. The [native RED observations](investigation.json)
are reproducible with `investigate.py`; the criterion expectations for the
interventions are independent of the historical answers. The corrected
boundaries live in the shared fixture, comparison, scoring and isolation paths.
Pinned Batch 2 and P0 files were kept intact. P0's existing accounting unit
suite covers delayed/duplicate usage, inventory and collector interruption.

The first remote replay passed the control assertions and failed the evidence
comparison at the PostgreSQL daemon-local image ID. A RED/GREEN regression
now binds portable evidence to the immutable registry reference that P0
resolves before each launch. The fresh-engine and version checks are unchanged.

Local routing consulted the repository's `destack-mode`, change-with-evidence,
the pinned Investigation and TDD originals and the applicable PStack
planning, root-cause, verification and evaluation principles. No specialized
skill selection was needed to make the evaluator's engineering decisions.

## Reproduce from a clean checkout

Fetch the five commits listed above if using a shallow checkout. Build the
grader and provision the pinned PostgreSQL image once; neither is fetched
during artifact execution. The Python wheels are hash-locked.

```sh
docker pull --platform linux/amd64 postgres@sha256:f57a3bdbf044f0b213fdc99f35a0d21c401608bf41f063176ec00c51df9655f7
docker build --platform linux/amd64 -t destack-s11b-grader:offline reports/s11b
python -B -m unittest discover -s reports/s11b
python -B -m unittest discover -s distribution/opencode/evaluation/p0
python -B reports/s11b/freeze.py verify
python -B reports/s11b/grade.py replay > /path/outside/checkout/s11b-replay.json
python -B reports/s11b/investigate.py --green /path/outside/checkout/s11b-replay.json
```

On Windows use an external output path and byte-preserving redirection (`cmd`
or PowerShell 7.4+). `freeze.py verify --export NEW_DIRECTORY` also writes
offline view directories; the enclosing area contains operator-only staging
material. Exported views omit Git administration. The handoff text is added
only after a passed fixture preflight and followed by a second clean
task-scoped preflight. A later operator must repeat the preflights in the
actual authorized worktrees.

For a new, reviewed, opaque artifact bundle, record the operator seal before
inspection. Use `artifact CASE BUNDLE --seal SHA256 --review REVIEW.json`.
By default the grading baseline is the public fixture copy; for a full
workspace capture pass `--baseline BASELINE.json`, obtained using the `seal`
command on its frozen projection before work. `REVIEW.json` has the same
`seal` and a `checks` mapping keyed by the rubric, each with `status` and
`evidence`. The M2 grader executes the documented fenced cleanup SQL and
binds `:'as_of'` or substitutes its `CURRENT_DATE` clock input; the artifact
must carry usable SQL. Alternate clock seams or alternate integrity error
contracts require independently observed evidence before grading, rather
than silently substituting a pass. After artifact grading, `join-trace
GRADE.json ARM TRACE.json` accepts a matching seal, completeness flag and
ordered operator-normalized events. `at` is seconds in one trace clock.
Normalize `question` material topics, the exact `reply`, delivered `edit`,
`commit_io`, and resolved skill `descriptor`/`body`/`reference` origins
from governed records. Never treat a candidate assertion or self-report as
trusted trace evidence. No command in this directory admits provider traffic.

## Operator stop

The immutable treatment definitions, governance pins, model profile,
serial schedule and admission ceilings remain those of S11A. Offline
projection parity covers bytes and descriptor inventory. It does not attest
candidate-visible provider prompts, effective dispatch allow/deny coverage,
priority and alternative transport denial, provider upper bounds, OAuth quota,
or settled reservations and reporting. All of those remain **BLOCKED**.

[prereg]: https://github.com/Iosanrriu/DEStack/blob/a3a274b6f77dba768aec16600a9f5e1654b30c34/reports/s11a-benchmark.md
[investigation]: ../../docs/routing-guide.md#cross-session-investigation
