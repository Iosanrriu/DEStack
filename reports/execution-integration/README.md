# DEStack execution governance integration

**Offline integration: PASS. Native or paid execution readiness: BLOCKED.**
The integrated dispatcher admits synthetic attempts against pinned run-wide
token and USD policy across process restarts, session pickup and concurrent
lanes. P0 still owns monetary admission; the attempt table still owns
physical-attempt intent and receipt state. No provider inference or paid
candidate was run.

## Scope and checkpoints

- Initial base and unchanged `main`: `e11a114982639195a7096e3988050646f52b6eaa`.
- Independently published [execution-event v1](../../contracts/execution-event/README.md):
  `c0db6ecdc6d6f8299dbc52f48305706f032b84a9`, tree
  `bf95204b33471e06f9b1d9b067effdb885981637`, remote branch
  [`governance/execution-event-v1`](https://github.com/Iosanrriu/DEStack/tree/governance/execution-event-v1).
- Integration branch
  [`governance/execution-integration`](https://github.com/Iosanrriu/DEStack/tree/governance/execution-integration)
  merges the verified P0 `f1ff6deb99f53e124cb01174fc12d6fba4ccb0c0` and
  context-governance `9cffc559badcc8ebfef26ed00e119985532cf1cf` histories at
  `b1b11ba181d47f2070bac7be851707c2cdf37255`. This preserves their source
  history and the meaning of historical reports.
- Stop after deterministic contract, dispatch, accounting, and isolation
  checks; leave any gate that needs an actual native dispatch or provider
  evidence blocked. The [usage guide](../../distribution/opencode/context-governance.md#cumulative-run-admission)
  specifies the trusted host boundary.

Repository routing: local DEStack mode and change-with-evidence; Pstack
`sequence-verifiable-units`, `guard-the-context-window`, `laziness-protocol`,
`foundational-thinking`, `redesign-from-first-principles`, `model-the-domain`,
`boundary-discipline`, `type-system-discipline`, `prove-it-works`,
`test-behavior-not-implementation`, `build-the-lever`,
`make-operations-idempotent`, and `separate-before-serializing-shared-state`.
The enforced shared state is the admission transaction: P0 reservation and
session binding commit together, and token admission and write-ahead attempt
intent commit together. The identity binding stores no amounts.

## RED and GREEN

| Unit | RED observation | GREEN observation |
| --- | --- | --- |
| Execution-event v1 | 4 tests, 10 failed assertions/subtests. CLI exited 2 because the validator did not exist. | 4 tests passed using all 14 positive kinds and 7 separately tested invalid fixtures; replay, conflict and strict NDJSON controls passed. |
| Integrated admission | Source baseline: 11 context tests (1 opt-in skipped) and 9 P0 tests passed. All 6 new tests errored on the missing `ExecutionBudget` API before implementation. | The 6 tests passed after implementing the pinned policy, atomic reservation, and cumulative admission. No transport callback ran for a blocked attempt. |
| Exact USD interchange | With the seventh test added, 6 passed and the new test failed: `'-0.00' != '0.00'`. | 7 tests passed after normalizing the sign of a zero USD policy. No accounting amounts are rounded. |

```sh
python -B -m unittest discover -s contracts/execution-event
python -B -m unittest discover -s tests -p test_execution_budget.py -v
python -B -m unittest discover -s tests -p test_context_governance.py
python -B -m unittest discover -s distribution/opencode/evaluation/p0
python -B distribution/opencode/evaluation/p0/containment.py compartment-probe
```

The contract dependency is specified in
[`contracts/execution-event/requirements.txt`](../../contracts/execution-event/requirements.txt).
Both suites are wired into repository validation. The repository's gate
keeps raw command output and checkout/remote verification outside the topic
worktree. The tests and [probe observations](#containment) are the published
evidence; no real requests, invoices or credentials are included.

### Validation results

The repository change gate ran the full validation set on implementation
commit `4b365f0cffea57ac619b5ebc577f04b20698c316`, tree
`756aed5696f93a235c1149551891e1162fb4fc8b`. Every command exited `0` and
left the checkout unchanged.

| Check | Result |
| --- | --- |
| Root unit suite | 47 passed, 1 skipped (requires private retrospective input via `DESTACK_CONSUMPTION_AUDIT`) |
| Contract, P0 accounting/recovery and lab replay | 4, 9 and 4 tests passed, respectively |
| Catalogue, Pstack and generated map | Validators passed; rebuild produced no Git diff |
| OpenCode evaluation self-test and reconciliation v1/v2 | Passed |

## Containment

Read-only inspection of the installed OpenCode **2.6.7** via
`opencode api get /openapi.json` found `/api/worktree`, `/api/session`,
and session `/move`, `/fork`, `/permission` and `/generate`, plus
`/api/experimental/generate/text`. It exposed no `/tool` or `/tools`
resource for independently driving native model-tool calls offline.
The published [operator API](https://opencode.ai/docs/build/api) does not
establish which permission checks those operations perform when originating
in a candidate tool or through nested Code Mode.

| Boundary | Result | Evidence and next acceptance check |
| --- | --- | --- |
| C1: native worktree listing and moves | **BLOCKED** | Project/worktree metadata and moves are operator surfaces. The documented worktree strategy scopes its own results; it does not prove that direct and nested candidate calls cannot list peers or switch location. Verify from both effective candidate profiles. |
| C2: native scoped read/write and actual delivery | **BLOCKED** | [`tool.use`](https://opencode.ai/docs/policies#tools) constrains checked action/resource pairs. [`tool.execute.before/after`](https://opencode.ai/docs/build/plugins/server#tools) can inspect tool I/O. Neither those docs nor the inherited permission-evaluator probe establish invocation coverage, OS scoping, or allowed delivery. Verify actual bytes and denied peer/host access at dispatch. |
| C3: native create/fork and delegated inference | **BLOCKED** | The documented fork hook runs after history is copied; prompt admission is not physical-send admission. Model hooks are per request kind; HTTP does not see WebSocket traffic; experimental WS hooks and retry decisions are not verified all-path enforcement. Verify zero unauthorized sessions and zero sends on forbidden calls, including continuations and auxiliary requests. |
| OS filesystem compartment | **PASS** (synthetic process) | P0's offline Docker probe, rerun locally with `--pull=never`, `--network none`, non-root UID 65534, read-only root and input, no capabilities, and one writable file. Output was `OAK`; peer read/write, input write, extra output and host socket access were denied. Visible files were only `delivery.txt` and `input.txt`, and `lo` was the only interface. The local Python image ID was `sha256:9cb180cb36bd45dc786105b834d3cb5b1d69a6a63c79ca10fc64f108aa649a`. |
| Isolated OpenCode process with broker | **BLOCKED** | The filesystem probe ran Python, not OpenCode. No local `ghcr.io/anomalyco/opencode:2.6.7` image was available. No replacement runtime was launched. |
| U2: live inventory, transport receipts, verified billing | **BLOCKED** | P0 replay and synthetic accounting pass. Independently exhaustive live inventory, verified provider enforcement/counter, all-path transport receipts, and provider settlement remain unavailable. |
| O4: matched BigQuery physical result | **BLOCKED** | Unchanged from P0; no authorized matched load or job evidence. |

The minimum compatible alternative is a dedicated OpenCode process per
OS compartment. Stage a standalone project snapshot without shared Git
metadata or links to the parent checkout; mount it read-only. Give the
process fresh private home/config/state, one preallocated output per
permitted artifact, no host/peer mounts or control sockets, and an
allowlisted environment with no provider credentials. Keep the management
API private to the coordinator. Expose only brokered tool operations;
arbitrary Code Mode, delegation and generic service APIs are outside the
candidate surface. Keep egress closed until a separate coordinator-owned
broker can enforce the admission path and record every physical attempt.
Only that broker holds provider credentials. Project files still provide
the repository instructions and constraints; the compartment supplies OS
enforcement independently of them.

This alternative would need a pinned native binary under the same OS
constraints and a no-inference dispatch harness. Run the allow/deny cases
for both effective profiles, inspect the artifact bytes and session
inventory, and verify zero outbound provider requests. Until then the
synthetic filesystem pass does not satisfy C1–C3.
