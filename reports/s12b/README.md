# S12B cross-session causal validation

**PASS for the bounded offline experiment.** One upstream fixture value
caused the delivery mismatch in A and B. Correcting that value recovered
both sessions, while C still failed delivery verification and D stayed healthy.
Reuse PStack Investigation with compact dependency and execution-event
references for operator-led investigations of this kind.

| Criterion | Result | Evidence |
| --- | --- | --- |
| Identify a shared candidate before intervention | PASS | The [sealed baseline diagnosis](evidence/baseline-diagnosis.json) groups A/B on `payload-01` with verdict `supported`. Each admitted loopback response and resulting artifact carried the same digest as that source. |
| Do not merge C into the verified cause | PASS | C initially wrote the same wrong bytes, but its admitted response used `payload-02`. C was never in the `payload-01` group. |
| Reproduce the shared fault | PASS | The [baseline](evidence/baseline.json) used four fresh sessions. The frozen delivery regression exited `1` for A and B only; C matched its expected rejection and D matched its expected acceptance. |
| Single upstream correction resolves A and B | PASS | Only `payload-01` changed, from `delivery:v1` to `delivery:v2` with the same trailing newline. Both fresh sessions wrote the contracted bytes and have `verified_complete` events. The same regression exited `0`. |
| C's independent fault remains detectable | PASS | C's route, selected digest, artifact digest, and `above:delivery_mismatch` review were unchanged in the [corrected capture](evidence/corrected.json). |
| D stays healthy | PASS | D's route and digests stayed unchanged. The observer reported no mismatch and the verifier recorded `verified_complete` in both arms. |
| Deterministic diagnosis on identical evidence | PASS | Two separate diagnostic invocations per snapshot returned byte-identical output. The evaluator also matched the replayed baseline to the sealed diagnosis. |
| Verify causality only after intervention | PASS | The baseline records `supported`. The paired check alone promotes `payload-01` to verified for A/B. C's source is trace-supported; it was not independently corrected. |

## Trace and intervention

Each turn used the existing protected loopback path and wrote one owned
delivery file in a fresh native process, project, session and ledger. The
collector witnessed the payload selected inside the admitted response,
hashed the file after native idle, and projected the observed lifecycle
and SQLite mock receipts to execution-event v1. The existing
execution-observability `Observer` emitted `above:delivery_mismatch` from
the exact-byte check. Successful deliveries also received v1
`task_progress` events. Across the two arms there are eight distinct
session pseudonyms, 16 completed mock receipts, and four verified delivery
events. Runtime timestamps and real provider usage were not collected.

The first wrong value was the selected upstream payload, before native
write. Matching symptoms alone would have merged C with A/B. Native
success alone would have missed all three baseline mismatches. Both
alternatives fail against the source trace and artifact verification.
The single fixture-value substitution is reversible by selecting the
original configuration; reversal was not run.

## Reproduction

- [Preregistration](freeze.md), [fixture inputs](fixture-baseline.json),
  and [separate oracle](oracle.json), frozen at
  `afb6460c97ee1cd4a2101c34641285717e9080b1`.
- [Baseline evidence](evidence/baseline.json) and
  [baseline diagnosis](evidence/baseline-diagnosis.json), sealed before
  intervention at `95797d2fe1549307ee50ceac96075d55576ad991`.
- [Corrected fixture](evidence/fixture-corrected.json),
  [corrected evidence](evidence/corrected.json), and
  [paired verdict](evidence/verification.json).
- [Repository validation workflow](../../.github/workflows/validate.yml)
  and [remote branch runs](https://github.com/Iosanrriu/DEStack/actions?query=branch%3Aevaluation%2Fs12b-cross-session).
  The remote workflow checks the repository; the native capture and paired
  evidence replay run separately.
- [S12A public checkpoint](../s12a/README.md) at
  `98dbdf95d83f83c90b60dd810cbc222a474f492c`, with
  [verified remote validation](https://github.com/Iosanrriu/DEStack/actions/runs/52876041636).

For evidence-only replay, use Python 3.11 with the
[pinned execution-event requirements](../../contracts/execution-event/requirements.txt)
installed from a compatible local wheelhouse:

```sh
python -B reports/s12b/evaluate.py regression reports/s12b/evidence/baseline.json
# Expected exit 1: unexpected delivery outcome for A, B
python -B reports/s12b/evaluate.py regression reports/s12b/evidence/corrected.json
# Expected exit 0
python -B reports/s12b/evaluate.py verify reports/s12b/evidence
```

To recreate the measurements, use the [pinned Linux binary and local
image](../native-opencode-containment/README.md#baseline-and-runtime), the
local Linux x86-64 Python 3.11 wheelhouse, and a fresh external evidence
directory. Run from the repository root in PowerShell. `$Binary`,
`$Wheelhouse`, and `$Evidence` are absolute paths; create `$Evidence`
before launching. Use a Python environment that can load the pinned
validator for `baseline`, `correct`, and `verify`.

```powershell
& ./reports/s12b/run.ps1 -Binary $Binary -Wheelhouse $Wheelhouse -Phase baseline `
    -Configuration reports/s12b/fixture-baseline.json -Evidence $Evidence
python -B reports/s12b/evaluate.py regression "$Evidence/baseline.json"
# Continue only after exit 1 reports A and B, and no other cases.
python -B reports/s12b/evaluate.py baseline $Evidence |
    Set-Content -Encoding ascii "$Evidence/baseline-diagnosis.json"
python -B reports/s12b/evaluate.py correct $Evidence |
    Set-Content -Encoding ascii "$Evidence/fixture-corrected.json"
& ./reports/s12b/run.ps1 -Binary $Binary -Wheelhouse $Wheelhouse -Phase corrected `
    -Configuration "$Evidence/fixture-corrected.json" -Evidence $Evidence
python -B reports/s12b/evaluate.py regression "$Evidence/corrected.json"
python -B reports/s12b/evaluate.py verify $Evidence
```

## Limits and recommendation

These results establish local causality for one deterministic fixture defect
with trusted dependency references. They do not establish accuracy for
production faults, an unknown dependency graph, missing or contradictory
telemetry, or multiple interacting defects. The oracle was frozen separately
in Git before capture; it was authored in the same investigation. Fresh
execution identities vary. The determinism claim concerns replay of identical
evidence.

Investigation localized the candidate; Fix Root Causes placed the correction
at the selected source; Attack the Premise used C and D to challenge
symptom-based grouping and native success as a proxy for delivery. Reflect
retains the compact source/receipt/artifact trace as the useful addition to
the existing workflow. Encode Lessons in Structure puts the paired acceptance
checks and isolated oracle in versioned artifacts. Keep the observer as the
evidence source and the paired check as the promotion gate. The workflow is
sufficient for bounded operator-reviewed work with trustworthy provenance.
No new diagnostics skill is justified by this experiment.
