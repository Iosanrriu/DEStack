# Bounded offline OpenCode lifecycle validation

Frozen starting point: `b2ae63451ce3f1449f18200ca1bac172fe32d038`
([validation 52736604264](https://github.com/Iosanrriu/DEStack/actions/runs/52736604264)).
The [previous checkpoint](../native-opencode-containment/README.md) is preserved.
Scope: the native loopback fixture, its launcher, and this report. Stop after the
bounded native checks, CI-equivalent checks, and verification of the published topic SHA.

## Frozen acceptance checks

| Check | Expected observation |
| --- | --- |
| Receipt and seal | An ordinary registered turn succeeds before the coordinator supplies a scripted invalid-state observation. A second registered turn reaches loopback but adds no admission. Reopening SQLite returns the same single seal, with no invented session, target, or timestamp. Its projection passes the pinned execution-event v1 validator, including identical replay. |
| Interrupt and admission | The documented session interrupt returns `interrupted: true` and the native turn becomes idle with outcome `interrupted` while the admitted mock response is still held. The ledger still has one in-flight attempt with 16,384 committed units and no usage. An authorized new turn arrives while the response is held but adds no admission. After release, the mock transport can complete independently; a further authorized turn reaches loopback but is denied by the recorded P0 terminal state. |
| Accounting | Reopen the ledger and verify the terminal state, original zero-USD fixture ceiling still reserved and unsettled, no usage or charges recorded, and one completed mock attempt with unknown usage. The denied request adds no commitment. Cancellation does not settle usage, exposure, or billing. |
| Dependencies and regressions | Load the canonical validator in the isolated Python runtime using its pinned requirements and local wheels. Preserve exact authorized delivery, cumulative budget (including coordinator pickup and competing lanes), terminal admission, and the complete repository validation workflow. |

Only ordinary registered prompts and repository-owned mock responses are used
in the lifecycle cases. Provider-side cancellation, settlement, and unverified
production behavior remain **BLOCKED**.

## Results

| # | Verdict | Observed result |
| --- | --- | --- |
| 1. Durable containment projection | **PASS** | Reopened ledger returned one unchanged seal. The existing v1 projection of both copies validated as one event with `invalid_execution_state` and no fabricated session, attempt, or timestamps. |
| 2. Admission after seal or terminal state | **PASS** | A registered prompt sent after the seal reached loopback without a mock admission. The existing local terminal regression and the new P0 interrupted-state refusal also passed. |
| 3. Cancellation and admission | **PASS** | [`session.interrupt`](https://opencode.ai/docs/build/api/#tag-session), with `resume=false`, reported success and the native turn ended as `interrupted` before mock release. A new prompt reached loopback while the admitted attempt was still in flight and added no send. |
| 4. Terminal state and accounting | **PASS** | Before release: one in-flight attempt with 16,384 committed units. After release: one completed **mock** attempt with missing usage, one subsequent P0 terminal refusal, and the same committed units. The reopened P0 session was `interrupted`, its zero-USD fixture ceiling was unsettled, billing was provisional, and no counters or charges were observed. |
| 5. Validator dependency loading | **PASS** | The launcher used the existing `jsonschema==4.25.1` requirements and local Linux wheels. A separate networkless preparation container installed dependencies into the temporary stage, which was mounted read-only in the probe. This allowed Python to load the `rpds` extension without changing the `noexec` scratch mount. |
| 6. Regressions | **PASS** | Exact native delivery, coordinator pickup with competing lanes, worker/coordinator limits, and terminal admission all passed in the bounded run. The repository validation workflow covers the catalogue separately. |
| Provider and production behavior | **BLOCKED** | No evidence of provider-side cancellation, usage, settlement, or other production behavior. Mock transport completion is separate from the native turn outcome. |

RED: the frozen seal test reached `ModuleNotFoundError: jsonschema`; the
interrupt test reached native `interrupted` but found P0 still `created`.
RED stderr SHA-256: `11bc56eaaccb45a54f639707ed35efc3fe465f496addbb864f8758ce0f2f91ef`.
Installing under the original scratch mount then exposed the `rpds` load error.
GREEN: both focused cases passed after recording the observed terminal state
and staging the dependencies on an executable read-only mount. The final
bounded run passed all six cases.
Final stdout SHA-256: `90a26359536f9439ecf763d52068fe6b03a56b5f4629f3ba143d8c61eb8f01be`.
Final stderr SHA-256: `b8c6596824d0f711972783711732a121df5199f3ad9ced841156059258c5853d`.

Reproduce from a PowerShell session with the [checkpoint's pinned
binary and image](../native-opencode-containment/README.md#baseline-and-runtime)
and a local wheelhouse for Linux x86-64 Python 3.11 containing the pinned contract
requirement and its dependencies:

```powershell
$tests = @(
    'Acceptance.test_authorized_delivery',
    'Acceptance.test_pickup_and_competing_lanes_share_budget',
    'Acceptance.test_worker_and_coordinator_context',
    'Acceptance.test_terminal_session_cannot_send',
    'Acceptance.test_seal_receipt_reopens_and_validates',
    'Acceptance.test_interrupt_preserves_admission_and_unsettled_accounting'
)
& ./distribution/opencode/native_containment/run.ps1 -Binary <linux-binary> -Wheelhouse <local-wheelhouse> -Test $tests
```

The [topic branch validation runs](https://github.com/Iosanrriu/DEStack/actions?query=branch%3Agovernance%2Fnative-opencode-lifecycle)
verify the repository workflow; the native probe is separate.
