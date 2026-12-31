# S16B — Mixed-model governance

Base: [`df9039c2c2e807d8c0a7d0d5c356be296ee103fb`][base]
([validation][base-ci]). Scope: two independent worker roots in one governed
run. The P0 ledger, observer and dispatcher remain the admission authority.

| Criterion | Native OpenCode 2.6.7, networkless loopback | Simulated adapter |
| --- | --- | --- |
| Independent roots and capacity binding | **PASS.** Both roots start with empty context and inbox and no parent or fork. Neither first request contains the other root's canary. The runtime registry and the resolved HTTP request confirm `fixture/script#fast` at 1,000 input and `fixture/wide#deep` at 2,000 input. The selected variant also contributes a distinct header to the actual HTTP request. | **PASS.** Independent local worker identities and P0 reservations; the installed pin survives reopening the ledger. |
| Context budgets and checkpoint | **PASS.** Both 120-unit requests are admitted under the respective 150 and 300 budgets; only the smaller worker produces a proactive checkpoint. The larger allocation is inspected after checking that its automatic checkpoint is absent. | **PASS.** Same thresholds and admissions using deterministic measurement. |
| Model, variant and capacity mismatch | **BLOCKED** for an independently induced native mismatch. The valid native requests verify identity and runtime metadata at the fixture boundary. | **PASS.** Model, variant, capacity and evidence substitutions are rejected before the transport callback, without a checkpoint or debit. A changed pin cannot overwrite the original. |
| One remaining slot | **PASS.** Both native HTTP requests rendezvous at the admission boundary; only one reaches the scripted sender. The other is denied by the physical attempt limit. | **PASS.** Two 120-token contenders enter the same SQLite admission path with one physical attempt remaining. |
| Shared commitments | **PASS** for 360 synthetic units, three attempts, and one P0 zero-exposure snapshot. **BLOCKED** for native elapsed transport enforcement and nonzero provider exposure or settlement. | **PASS.** One shared 360-token/three-attempt commitment, one absolute 50-ms run deadline passed to both workers' senders, and $0.10 P0 exposure from $0.04 + $0.06 reservations. A second reservation of $0.07 is refused. |

Occupancy is a synthetic charge for the complete bounded wire envelope:
110 fixture prompt units plus a 10-unit output reserve. The fixture checks
the HTTP body and its configured output cap. This does not establish
provider tokenization, real capacity, pricing, or billing. No live inference
ran. The native check covers the existing primary HTTP fixture path.

## RED, GREEN, and reproduction

The initial dispatcher RED reproduced a same-model request with inflated
capacity reaching transport (`Blocked not raised`). The original P0 check
compared only the model identifier. The mixed-root probe initially failed
because the fixture had no mixed-root configuration. GREEN adds an optional
immutable model window to the existing P0 session binding and checks it
before counting or transporting requests. The fixture supplies the observed
window using the pinned runtime's HTTP hook and model registry. Admission
arbitration, commitment calculation and checkpoint policy use the existing
implementations.

```powershell
python -B -m unittest discover -s tests -p test_execution_budget.py -v
powershell -NoProfile -File distribution/opencode/native_containment/run.ps1 `
  -Binary <pinned-linux-opencode> -Wheelhouse <contract-wheels>
```

The native launcher verifies the binary and allows only loopback.
Repository CI runs the dispatcher regression in the usual test suite; the
native launcher is verified separately.

[base]: https://github.com/Iosanrriu/DEStack/commit/df9039c2c2e807d8c0a7d0d5c356be296ee103fb
[base-ci]: https://github.com/Iosanrriu/DEStack/actions/runs/53041174890
