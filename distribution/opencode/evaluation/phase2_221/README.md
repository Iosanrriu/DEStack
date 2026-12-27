# Phase 2.2.1 evaluation

Run the public offline gates from the repository root with Python 3.11+:

```text
python -B -m distribution.opencode.evaluation.phase2_221.contract_checks --output contract.json
python -B -m distribution.opencode.evaluation.phase2_221.offline --output offline.json
python -B -m distribution.opencode.evaluation.phase2_221.validate_report --offline offline.json --reference reports/phase2-221/trace-negatives.json
```

Use fresh output paths. The contract checker includes the published v1
fixtures as a separate regression set. `offline` measures public synthetic
trace controls, reports and projection byte identities. GitHub Actions
runs both on Windows and Linux. There are no private fixtures or
inferences in these jobs.

The v2 capture boundary uses ordered events with session, project and event
identity. Skill activation requires the authorized canonical local origin,
original source hash, returned body hash, agreement with the frozen projection
manifest and reconciliation with the successful activation sequence. A local
read can establish routing but cannot cancel an unauthorized activation.
Byte custody and context access are assessed independently.

OpenCode's native `skill.use` policy is per ID. The trial configuration
proposes denying native activations and using the projected, hash-verified
read route. `preflight` measures that proposal with the real shared OpenCode
service, synthetic external and same-ID canaries, native tool calls, and
manual activation and skill-resource endpoints. A silent or omitted call
is insufficient for a probe requiring a native rejection.

The historical replay remains under `reports/phase2-22/`. `baseline.py`
wraps its existing offline entry points with additional audit reproducers
against the exact evidence checkout. See
[phase 2.2.1 reproduction](../../../../reports/phase2-221/REPRODUCE.md)
for the full setup and evidence.
