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

## Frozen experiments

Use the pinned revisions for exact historical commands and evidence:
[2.1](https://github.com/Iosanrriu/DEStack/tree/241e3242b23df2648cb7864ed178dc629c96a85c/reports/phase2-21),
[2.2](https://github.com/Iosanrriu/DEStack/tree/15122293180cfed852baa8e50abf772fb0924b22/reports/phase2-22),
[2.2.1](https://github.com/Iosanrriu/DEStack/tree/8cbac576f2b5e0e193d857ecc1741238bca35def/reports/phase2-221),
and [2.2.2-A](https://github.com/Iosanrriu/DEStack/tree/331ba0e7f0423e898edf5d7dfd2a53adc2a7013c/reports/phase2-222).
Historical outcomes remain as recorded.
