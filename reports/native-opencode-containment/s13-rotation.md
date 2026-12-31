# S13 — Native session rotation

Approved baseline: `f4e02800ab1c2d94a254a50827dfbf9c96a35f2b`. Candidate:
`0da53e2742e7e4198e6fa41c88e099c81a9d3b55`. Worktree branch:
`governance/s13-native-session-rotation`.

## Incremental assessment

| Capability | Classification | Decision |
| --- | --- | --- |
| Run-wide committed prompt plus generation reserve, including unknown usage and in-flight attempts | Already implemented | Keep the conservative dispatcher commitment; rotation and later receipts do not release it. |
| Separate known/unknown prompt or spend accounting, receipt-based capacity refunds, per-attempt price and overrun ledger | Conflicting or redundant | Keep the existing dispatcher receipts and P0 ceiling, inventory, and settlement semantics. Do not reinterpret candidate counters as commitments or add a second source of truth. |
| Context limits, final-byte measurement and the fixture's primary HTTP admission | Already implemented | Reuse the isolated endpoint, existing byte envelope, dispatcher, and context policy. |
| Physical attempt ceiling and immutable elapsed deadline | Compatible incremental improvement | Count write-ahead attempts, including rejected and uncertain sends; retain the same limits and deadline across pickup. |
| Local pickup, structured checkpoint and bounded handoff serialization | Already implemented | Use the existing ledger checkpoint and `handoff_text`. |
| Stable native root ID, stable queued synthetic seed, archive verification, and retry after a lost response | Compatible incremental improvement | Connect the existing native boundary to local pickup and P0 authorization. |
| Synthetic handoff and subsequent OpenCode continuation as separate physical admissions | Compatible incremental improvement | Observe actual loopback requests and charge each through the same dispatcher. |
| Terminal send denial, durable containment seal, execution-event v1 projection | Already implemented | Preserve and reverify these controls; use the same projection for new budget refusals. |
| Standalone governance bridge, separate lifecycle binding and handoff size rule | Conflicting or redundant | Extend the current native boundary and reuse the current session, P0 and checkpoint records. |
| Generic provider ingress and pricing, native fork or full-history pickup, additional request routes, transport cancellation or billing guarantees | Unsupported or unnecessary | The approved fixture uses one pinned loopback route, scripted measurements, and no live provider. |

## Frozen acceptance (before implementation)

- Deterministic dispatcher: a known rejection and its retry each consume an attempt. A later request in a replacement session cannot send, even with token/USD capacity; reopening keeps the count, and a blocked attempt does not debit it.
- Deterministic dispatcher: send before the deadline, deny at the exact deadline after reopening and pickup, and stay denied after clock rollback. The bounded sender receives the original absolute deadline. Existing token, P0 and observability checks remain controls.
- Native: repeat creation after a lost response and pickup after a lost synthetic response. Each retry converges on one stable native ID; pickup verifies source archive, empty new context and exactly one queued seed. No inference occurs during provisioning.
- Native: allow a first request in the old session, rotate with completed artifact evidence, and observe two separate fresh requests (checkpoint and queued operator continuation), neither carrying the old prompt nor raw artifact. Each consumes one shared commitment; a subsequent over-budget request and a request from a terminal session reach no mock sender.
- Keep the existing native permission, interruption, competing-lane, terminal denial and reopened event-contract receipt checks green. Run the repository validation workflow and separately capture the pinned networkless native run.

Scope: dispatcher budget/admission and event projection, existing native
boundary and probe, their tests, and this decision record. Stop after the
acceptance checks pass or two correction hypotheses fail without verified
progress. No provider inference is authorized.

## Investigation and RED

The two affected native checks share the fixture's create/register path at the
approved revision. In the create-loss arm, a second call created another native
ID because the local run identity was assigned after the native create returned.
In the pickup-loss arm, the injection never fired: registration discarded the
structured handoff and made no synthetic request. The dispatcher tests failed
separately because the budget policy had no attempt or duration settings.

Hypothesis: disconnected native provisioning explains both native failures.
The competing explanations were duplicate replay by the OpenCode server and
missing local checkpoint data. The paired intervention issued the same
scripted work against the same pinned runtime, with the native ID and seed
derived from the durable local pickup. Both loss injections then recovered.
The original local token/P0 tests and the native permission, interruption and
containment checks are controls. The budget-policy gap is independent.

The competing-lane control measures the winner by the physical send. A pickup
that gets the only remaining slot can send its synthetic seed but cannot also
send the queued operator prompt. The earlier assertion that one *turn* must
succeed assumed only one request per turn. The one-slot/one-send restriction
and the total commitment are unchanged.

A separate detector-input check found that the last physical slot and an
expired deadline still reported headroom. Both branches used the same
token/USD-only headroom calculation. The paired check keeps the healthy
control positive and verifies that neither exhausted limit supplies headroom.

## Verification

The native probe uses the existing [networkless launcher](README.md) with
the pinned Linux OpenCode 2.6.7 binary. It counts mock wire admissions with
the fixture's byte envelope; these values are not provider token counts.
Elapsed time is tested with a deterministic clock and a deadline-aware
sender contract; a local denial or archive does not prove cancellation of
an already-sent upstream request. Recovery covers the single-coordinator
fixture and its private native runtime.

```powershell
python -B -m unittest discover -s tests -p test_execution_budget.py
powershell -NoProfile -File distribution/opencode/native_containment/run.ps1 `
  -Binary <path-to-linux-opencode> -Wheelhouse <path-to-contract-wheels>
```
