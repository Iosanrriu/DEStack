# OpenCode execution governance: offline acceptance

**Passed:** run-wide budget admission, authorized native session rotation,
and primary OpenCode HTTP admission to a scripted loopback endpoint.
**Not enabled:** live provider inference or global OpenCode enforcement.

## Starting point and scope

Base `9cffc559badcc8ebfef26ed00e119985532cf1cf`. The original dispatcher
passed 10 of 11 context checks; the private retrospective check skipped. The
base verified local dispatch and local recovery only. This change is scoped to
the ledger, OpenCode bridge, deterministic tests and this evidence. The stop
condition is a clean repository validation plus the pinned, networkless
native probe. No provider inference, provider credentials or invoices are
needed. Historical replay assumptions remain unchanged.

Repository routing: local `destack-mode`, `change-with-evidence`, and the
vendored PStack principles for verifiable sequencing, context boundaries,
state/contract design, idempotency, serialized shared admission, and
behavioral verification. SQLite is the shared authority because budgets span
sessions; OpenCode's own stores remain responsible for native session state.

## What the supported interfaces can establish

| Path or fact | Enforcement and observation boundary |
|---|---|
| Local final-wire dispatcher | Enforces context admission and all configured run ceilings before its single-attempt sender. It relies on the trusted adapter for complete measurement and transport semantics. |
| V2 native create, pickup and finish | `session.create` accepts a stable ID, `session.synthetic` accepts a stable message ID and `resume:false`, and archive is idempotent. Verified on a private runtime through its management API. A fork copies history before the documented fork hook; the hook cannot be used as a pre-create veto. API access remains a security boundary. |
| Prompt and assembled model hooks | `prompt` observes/transforms admission before attachments and skills, once per submitted input. `context` covers the agent loop and continuations; `compaction`, `title` and `generate` are separate. Options are overrides, and protocol lowering and raw overlays can still change the request. A prompt hook or `options.maxTokens` alone cannot establish final input or reserve. |
| Native primary Chat Completions over HTTP | `http.request` identifies the issuing session/kind. A configured local provider URL receives actual immutable JSON after lowering. In the fixture the bridge admits the exact primary request or refuses it before the mock sender. Model metadata is observable; the final body establishes the requested `max_completion_tokens`. Model/provider compliance with that cap and actual effective capacity require provider-specific proof. |
| Retry, title, compaction, transient, warming and one-shot requests | Hooks can supply local title/compaction results and veto a proposed retry where those documented hooks apply. The bridge refuses non-primary traffic arriving at its route; native transient denial is exercised below. Request hooks, logs and retry events do not establish coverage for all retries, warming, automations, one-shot/media/voice calls, routed fallbacks or other clients. A gateway also cannot count provider-side retries it cannot see. |
| WebSocket and provider-managed state | HTTP hooks do not see WebSocket frames. Experimental frame hooks can observe the selected driver; a frame can omit a reused prefix. Reconstructed/cache context and provider-added context are not established by the bytes alone. The bridge does not admit those protocols. |
| Context usage and billing | `/api/model` and `/context/usage` expose model metadata and observed or estimated session usage. They do not supply a universally exact pre-send counter for the final request. Receipt counters and costs are useful where attributable to a physical attempt; provider spend, subscription debit and settlement can remain unknown. |

References: OpenCode V2 [server hooks](https://opencode.ai/docs/build/plugins/server/#sessions),
[provider settings, overlays and timeouts](https://opencode.ai/docs/providers/),
and [API schemas](https://opencode.ai/docs/openapi.json). The earlier published
[native lifecycle checkpoint](https://github.com/Iosanrriu/DEStack/tree/5c6b9f2/reports/native-opencode-lifecycle)
also separates admission, an OpenCode interrupt, and transport settlement.

## Acceptance evidence

| Check | Observed result |
|---|---|
| Authorized physical HTTP attempts | Pinned OpenCode 2.6.7 issued a primary request, executed its real `read` tool, and issued a continuation containing the read result. The two fresh-session requests brought the total to four admitted mock sends. All four final JSON bodies carried `max_completion_tokens:128`. Reported fixture capacities were input 500,000, combined 510,000 and output 10,000. The fixture counter counts serialized bytes in its own units; these are not provider tokens. |
| Forbidden paths and terminal state | Wrong coordinator key did not create a session; unauthenticated native create and fork returned 401. The transient request, a primary request after completion/archive, and a primary request from a native session created through the raw operator API but absent from the ledger all reached loopback and added no mock send. Unit tests also refuse unsupported kinds/protocols, conflicting or missing caps, a false 75,000 reserve, and a call that omits the pinned binding. |
| Cumulative limits | The primary request after four admissions was refused after rotation. With the other three refusals, there were eight HTTP arrivals total, of which four entered the mock sender. Unit tests verify prompt/cache accounting, attempt/retry limits, shared reservations, spend exhaustion and missing price bounds, an immutable wall-clock deadline, and a sealed run when a receipt exceeds a bound. Unknown fixture usage stays unknown on all four sends. |
| Recovery and handoff | The native probe lost the response after the seed was accepted, reopened the ledger and recovered the same fresh native root and exactly one seed. No HTTP provider arrival occurred during rotation. The first fresh wire contained the evidence reference; neither fresh wire contained the old transcript canary or raw artifact bytes. Queued operator input preserved order and caused its own physical request. |

The actual wire cap is the generation reserve for this route. OpenCode's
75,000-token compaction reserve is neither a limit on these requests nor
evidence of the generation cap on any historical request.

The implementation checkpoint `900dabe4de6961aa7e07182e96c4891320d2a5b9`
(tree `488bd486ea8f9cc5e8faf927de3315ffb0116358`) passed the repository
validation workflow locally: 50 root tests passed and one private replay
skipped; four lab tests passed; the catalogue and PStack validators, unchanged
generated views, offline evaluation self-test and both reconciliation suites
passed. The final revision adds raw native bypass coverage to the probe.

## Reproduce the native probe

Use the Linux x64 binary from `@opencode/cli-linux-x64@2.6.7`, executable
SHA-256 `e92f7128630d206bd32ae5a8e9adfed106b1c97082ffdc591e742ae6a396d34f`,
and the locally available Ubuntu/Python 3.11.18 image below. No external
network, host credentials or shared OpenCode service are used. Run from the
repository root (PowerShell):

```powershell
$binary = (Resolve-Path '<path-to-linux-opencode>').Path
$root = (Get-Location).Path
docker run --rm --pull never --network none --read-only --cap-drop ALL `
  --cap-add SETUID --cap-add SETGID --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add KILL `
  --security-opt no-new-privileges --pids-limit 128 --memory 2g --cpus 2 `
  --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 `
  --mount "type=bind,source=$binary,target=/opt/opencode,readonly" `
  --mount "type=bind,source=$root/controls,target=/src/controls,readonly" `
  --mount "type=bind,source=$root/distribution/opencode/evaluation/governed_open_code.py,target=/src/probe.py,readonly" `
  --env PYTHONPATH=/src sha256:461c834c0e2b2160e06463add8de63158c04018dcb94a285c90e92d49816a3d2 `
  python -B /src/probe.py -v
```

## Production limitations

There is no production ingress service, provider counter, price attestation,
credential compartment or real provider transport in this branch. Nothing
automatically installs a plugin or blocks the general-purpose OpenCode
service. Before enabling live inference, a trusted deployment must prove that
each allowed route has a full-input count or upper bound, effective limits,
an enforced final generation cap, usable deadline and spending bounds when
configured, and an attributable receipt per physical attempt. It must deny
alternate egress, unbrokered model/tool access and untrusted management API
access. Archiving closes local admission and supports native lifecycle
management; neither archive nor a local timeout proves the upstream request
was cancelled or settles its billing.
