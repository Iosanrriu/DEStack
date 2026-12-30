# Context governance validation

The [local dispatcher](../../controls/context_governance.py) was exercised
through its public interface using a deterministic transport and a
byte-token fixture. The [historical replay](replay.json) is a retrospective
policy simulation. No validation step submitted an OpenCode prompt or started
a paid candidate session. See [harness limits](harness-limits.md) for native
enforcement and observability.

## Deterministic checks

| Check | Observed |
|---|---|
| Capacity and thresholds | The 32,768-token worker case assigned 4,915 tokens; the 500,000-token coordinator case assigned 125,000; both 2,500,000-token cases hit the 300,000 ceiling. A 250-token budget checkpointed at 200, dispatched at 249 and blocked at 250, including the reserve. |
| Gate and checkpoint | A second connection read the proactive checkpoint before the mock transport ran. A hard stop persisted the checkpoint and prevented another dispatch with a smaller payload. Missing verified measurement or a reserve beyond the model limit prevented a send. |
| Bounded evidence | Four synthetic tool results produced **2,415 returned bytes** including headers versus **90,066 raw bytes** before bounding. A requested marker survived truncation, an unchanged read and an identical result from a different tool returned references, a changed result remained visible, and bounded retrieval reproduced the complete raw file byte-for-byte. These are fixture bytes, not token or billing savings. |
| Cold pickup | A separate Python process used the authorized key to create one new session from the checkpoint. Repeating the operation returned the same ID. Existing work, verification references, decisions, pending action and consumption survived; raw history was absent from the seed. The retired identity was denied. |
| Interrupted work and accounting | A subprocess exited after dispatch intent and before a receipt. A restarted host blocked both replay and new sends until reconciliation. A previously claimed task stayed claimed and an independently recovered artifact settled it without rerunning it. Known input, cache and output counters summed across fresh sessions; an unknown attempt stayed unknown. |
| Authority, concurrency and terminal activity | A wrong coordinator key and an unregistered identity were rejected and logged. A second host could neither send nor complete a session with an in-flight attempt. Cache maintenance and terminal requests never reached the fixture transport. An explicit retry of a known rejection passed the gate; a duplicate retry link did not. |

Run the deterministic suite from the checkout:

```powershell
$env:DESTACK_CONSUMPTION_AUDIT = '<restricted directory containing the 2026-12-29 export>'
python -B -m unittest discover -s tests -p test_context_governance.py -v
python -B distribution/opencode/evaluation/context_replay.py $env:DESTACK_CONSUMPTION_AUDIT
```

Without the private export the synthetic tests run and the historical fixture
assertions skip. The original export was read in place and its SHA-256 hashes
matched before and after validation. Only derived counts and hashes are
published. A second calculation, independent of the replay implementation,
summed raw event counters and compared native idle timestamps; it reproduced
the prompt totals, the first crossing steps, and all 70 post-completion
rejections. No cross-model reviewer was called.

The change gate verified implementation commit
`4909425df17d46c65b77da085da69b844f4c9118`, tree
`6f4183e1d93e84fc15bdf2955aaff9854cb17f5d`, at base
`e11a114982639195a7096e3988050646f52b6eaa`. The configured checks passed:
catalogue and PStack locks, unchanged generated views, 41 repository tests
(including 11 governance checks with the frozen export), four lab tests,
Repository First offline self-test, reconciliation suite, and reconciliation
v2 (702/702 BN, 5/5 R10, 42/42 historical, 4/4 mutants killed).
[Native configuration evidence](native-config.json) comes from read-only
`opencode --standalone api get /api/config` and `GET /openapi.json`.

## Replay and terminal investigation

The coordinator’s measured prompt grew from **12,152** to **401,500** tokens
(**80.3%** of 500,000). Its cumulative retained prompt volume was
**50,285,320** tokens over 250 recorded steps, three without usage.
The export preserves a native-minus-retained residual; the replay does not
assign it to warming, retries, or quota. Retained tools and history were the
main visible contributors. The audit did not establish a coordinator retry loop.

| Replay assumption | First checkpoint | First hard limit |
|---|---|---|
| Measured input; no historical generation reserve known | Step 40, 106,812 tokens, resume | Step 53, 125,994 tokens, Arena execution |
| Sensitivity: add OpenCode’s 75,000-token compaction reserve | Step 6, 100,985 occupied | Step 16, 125,387 occupied |

The second row is a sensitivity check: the compaction reserve is not a
record of the actual output cap on any historical request. No observed
non-coordinator session crossed the assumed worker budget on measured input
alone. Catalog-only capacities in that comparison are proxies. Neither row
measures savings or predicts what a resumed session would have produced.

The 2,337 rows include **1,659 retained inference records** (1,649 completed,
seven aborted, three quota rejections) and **678 warming log rows** (76
schedules, 532 starts, 70 warnings). A schedule is not a request; a start and
a warning are not two requests. For 476 starts and all 70 warnings the export
shows a successful session outcome and a timestamp after both the last
retained inference and native idle. All 70 warnings affected **23 OpenAI
Arena assignments**; 20 had repeated warnings, up to six per assignment.
Warming is background provider traffic when sent. The repeated warnings
evidence successive warming intervals, not an identified transport retry
chain. The dataset does not record explicit retry events or prove their
absence. No per-attempt warming usage, successful-warming count, or evidence
of subscription debit for the rejections was available.

## Upstream provenance

Read the vendored `references/pstack/skills/principle-guard-the-context-window/SKILL.md`
and `references/pstack/skills/show-me-your-work/SKILL.md`, and the following
originals from the local upstream Git object at DEStack’s existing pin
`b4dd22336193349fc85f21956cda8abb8e7ae0cb`:

- `pstack/skills/poteto-mode/playbooks/session-pickup.md`
- `pstack/skills/poteto-mode/playbooks/pause-safely.md`
- `orchestrate/skills/orchestrate/references/handoffs.md`
- `orchestrate/skills/orchestrate/schemas/state.schema.json` and the checkpoint
  restart test for persistent identity, state and recovery.

The portable patterns are implemented in the ledger, without adding a skill
or importing the upstream runtime.
