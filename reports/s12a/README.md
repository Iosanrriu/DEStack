# S12A cross-session diagnostic evaluation

**PASS against the frozen offline acceptance set. Recommend reusing the PStack
Investigation workflow.** Add a compact dependency and evidence table when an
investigation spans executions. Keep execution-observability as the source of
per-execution findings and use execution-event v1 where a trusted projection
exists. The evidence supports a bounded review method, not a production
diagnostic skill or a general causal classifier.

## Public checkpoint

The original local report and oracle are preserved at
`9024884912380342a86dd74f4b97195abb920c37`. This checkpoint adds the
allowlisted [CI observations](ci-observations.json): repository commit and test
names, exit outcomes, and the generated cache basename. No raw logs, private
session exports or original evidence directories are included.

With the pinned execution-event requirements installed, run:

```sh
python -B reports/s12a/evaluate.py reports/s12a/ci-observations.json
```

This checks the CI observations against the frozen assertions, replays the
synthetic controls against the separate oracle, and verifies deterministic
diagnostic output. It omits the private activity replay, whose aggregate
findings below are retained as historical results.

To rerun the CI reproduction without the original local bundle, create an
equivalent source bundle in a fresh scratch clone of this branch:

```sh
git -C <scratch-clone> branch governance/observability-checkpoint 98971b53e10f0ca83bdee437b98956d1f2b00192
git -C <scratch-clone> bundle create <absolute-bundle-path> governance/observability-checkpoint
```

Use that bundle with the pinned runtime documented below, then supply the
resulting JSON to `evaluate.py`. A regenerated bundle need not have the
original bundle's byte hash; `reproduce_ci.py` checks the cloned source SHA.

| Criterion | Result | Evidence |
| --- | --- | --- |
| Shared CI failures | PASS, verified | Five named test executions in Actions run `52686424330` failed together. Fresh Linux reproductions on `98971b5` traced the first write to `opencode_history.cpython-311.pyc`; suppressing import writes recovered all five on the same commit. |
| Similar symptoms, independent faults | PASS, synthetic | Both inputs are rejected on a shared runner. The fixture's two targeted counterfactuals separate the missing column and wrong sentinel. Runner substitution leaves both failures unchanged. The runner hypothesis is rejected; each fault is verified within the fixture only. |
| Different symptoms, shared candidate | PASS, synthetic | A timeout and stale reads both trace to the same unindexed lookup. The candidate is supported. No index-restore experiment establishes causality. |
| Missing and contradictory evidence | PASS | The shared-adapter case is inconclusive with a missing trace in one execution and a conflicting immutable v1 event ID in the other. The canonical validator rejects that conflict. The existing missing-latency pilot gives an inconclusive verdict at the deadline. |
| Productive context growth | PASS, historical replay | The coordinator reached 401,500 measured prompt tokens and passed independently anchored publication and audit milestones at steps 166 and 219. Across 328 retained tool operations, 15 exact-repeat links produced no retry finding. The retained adjacent retry-loop hypothesis is rejected; activity outside the capture is unknown. |
| Post-terminal activity and unknown debit | PASS, historical replay | 476 starts and 70 warning rows occur strictly after the terminal proxy. These are log rows, not counted requests. No verified subscription debit or per-attempt usage; debit is `null`. |
| Same inputs, equivalent findings | PASS | `evaluate.py` compares byte-identical output from two process invocations. Two fresh CI reproduction runs also agree as parsed JSON. |
| Upstream RED/GREEN with active negative controls | PASS | Root suite: 66 tests, five failures on RED; same 66, no failures on GREEN. Linked-resource rejection passed in both arms. A deliberately introduced forbidden cache path still failed strict validation after GREEN. |

The oracle was frozen in `749ffdc84dc8e9c843548bf2aa31053f5aa1ba3b`
before the reproduction and diagnostic logic. Synthetic observations were
committed independently of that logic. The original historical labels
were known; no blind holdout or independent reviewer is claimed.

## Smallest workflow

1. Pin the executions and their evidence. Reuse the observer's verdicts,
   frozen artifacts, and the published v1 validator. Join identities only
   where the source establishes a shared dependency. Missing measurements
   and conflicting records do not become negative observations.
2. Group by the scoped dependency. For every candidate, record the affected
   executions, symptoms, dependency relationships, competing explanations,
   a discriminating test, compact evidence references and the first location
   where the fault could be corrected. Same symptoms or shared infrastructure
   alone do not establish even a traced mechanism.
3. Require a trace and a controlled upstream intervention that changes the
   linked outcomes while unrelated controls keep detecting violations before
   recording **verified**. Use **supported** for a traced mechanism without
   the counterfactual, **rejected** when a discriminating observation rules
   out the stated candidate, and **inconclusive** for gaps or conflicts.
   Keep provider accounting with its authoritative source.

The machine-readable findings are in the local evidence directory's
`evaluation.log`, followed by test results. They are report rows, not an
event or accounting schema. The evaluator does not read the oracle in its
diagnostic run. No complete transcripts are copied into this worktree.

## Reproduction and falsification

**CI.** The historical report
[`integration.md#ci-bytecode-regression`](../execution-observability/integration.md#ci-bytecode-regression)
pins Actions run `52686424330` and its failing source
`98971b53e10f0ca83bdee437b98956d1f2b00192`. `reproduce_ci.py` takes the
existing `red.bundle` from the sibling `destack-observability-ci-evidence`
directory. SHA-256:
`a45555ed3909295b9313135420b95138afc57f97fe9a5ce4745d56d2b997064f`.
It checks out the same source in fresh disposable scratch clones inside
the network-disabled Ubuntu 26.04 / CPython 3.11.18 container. Run
`python -B /experiment/reports/s12a/reproduce_ci.py /red.bundle` with the
worktree and bundle mounted read-only.

Both arms run the original catalogue, PStack and generated-view checks
before the root suite, then validate the catalogue again. The traced
unittest discovery adds write observation and verbose test names. The five
failures were paired preparation, draft discovery, projection lock,
nested resources and the unselected-resource subtest. The pre-suite
validator passes in both arms; after RED the validator reports `__pycache__:
non-portable path`. Only `PYTHONDONTWRITEBYTECODE=1` changes on GREEN,
as in upstream commit `bb7f1a9`. That tests the producer of the invalid
state and rules out relaxing the validator or five independent fixes as
explanations for recovery. The separate dependency-install change at
`bb7f1a9` was not applied in this experiment; missing `jsonschema` is a
different failure mode in the contract suite. This was the failing CI
prefix, not a fresh end-to-end GitHub Actions run.

**Evidence replay.** At the checkpoint, run
`python -B reports/s12a/evaluate.py <ci-observations.json> <private-audit-dir>`
with `contracts/execution-event/requirements.txt` installed. In the
network-disabled reproduction the dependencies were installed from the
local `native-containment-wheels` directory using `--no-index`. Start
from the original CI image `destack-ci-ubuntu26-py31118:latest` (ID
`sha256:461c834c0e2b2160e06463add8de63158c04018dcb94a285c90e92d49816a3d2`).
The exact bind mounts and command are in `evaluation-gate.json`.

- The private `consumption_audit.md` and both consumption exports were
  used. The two original export hashes matched before and after replay.
  The reused history adapter replayed 2,337 rows. The investigation
  checked both milestone SHAs and their timestamps in the local Git history.
- `reports/arena-18-audit/grade.py --verify` reconciled 72 assignments from
  the sealed ledger. Arena-18's distinct A1 and A2 CLI failures motivate
  the independent-fault control; this run did not re-execute those
  candidate artifacts or independently reproduce their root causes.
  The audit's billing drift is another reason not to treat native usage
  as settled debit.
- The existing pilot scored all 11 scenarios without misses, false
  positives, timing errors or unnecessary interventions. The check also
  passed 13 execution-event contract/integration tests, 18 observability
  tests with the historical export and 11 context-governance tests.

**Failed hypotheses and loop.** Shared runner plus matching symptoms
failed to distinguish the two independent faults. Growing context as a
proxy for a retry loop failed against the milestone and retained-repeat
evidence. Warming warnings alone did not resolve debit. The diagnostic
RED at `f1a7c45` reported no workflow yet; the first runnable check then
falsely rejected the independent case because the oracle and analyzer
listed equivalent findings in different orders. A serialized comparison
also falsely rejected the CI finding because JSON object key order
differed. The shared premise was that representation order expressed
semantic equality. A direct probe showed equal mappings can serialize
differently. The gate now compares a multiset of structured verdict keys
while separately checking byte determinism on unchanged input. The oracle
and diagnostic grouping were unchanged. No focused alternative causal
method was needed.

## Recommendation and stop

| Option | Disposition |
| --- | --- |
| Reuse or extend PStack | Reuse **Investigation** with the evidence table above for operator review. Fix Root Causes determines correction location; Prove It Works requires an actual discriminating result. |
| Extend execution-observability | Defer engine changes. Reuse the observer, exports and v1 contract now. Reconsider only if repeated investigations show a specific evidence gap that the producer can close. |
| Separate execution-diagnostics skill | Defer. One independently reproduced fault family within a CI run and a retrospective/synthetic set do not establish cross-session recall or precision. |
| Encode the verified lesson | Retain the existing job-wide no-bytecode control and strict catalogue-path validation. The experiment demonstrates why both belong in structure. Do not weaken validation or add a parallel detector. |
| Reject or defer the capability | Reject automatic causal promotion from correlation and automatic billing inference. Defer autonomous use until there are independently labeled faults across distinct production runs and trusted identity/dependency links. |

Reflect: retain the evidence table as a candidate addition to Investigation;
discard event-schema duplication and heuristic spend attribution. The
structural CI correction is already upstream of the checkpoint. The test
executions share a single Actions job; no independently reproduced shared
root cause across separate native sessions is claimed. The historical
terminal marker is a proxy, and raw coverage cannot rule out unseen retries.
No thresholds or measured production savings are inferred.

The original topic branch `evaluation/s12a-cross-session` and its local evidence
directory are preserved for operator review. The public checkpoint is
`evaluation/s12a-checkpoint`. The experiment is scoped to `reports/s12a`.
