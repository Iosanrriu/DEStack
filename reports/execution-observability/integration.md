# Execution observability: trusted local integration

**Offline enforcement: PASS for the protected DEStack dispatcher.** A mandatory
detector finding seals local run admission and writes its receipt in the same
SQLite transaction. Native OpenCode containment, isolated broker execution,
and provider billing reconciliation remain **BLOCKED**.

## Inputs and boundary

| Published input | Pinned commit |
| --- | --- |
| [Observability pilot](README.md) | `6d53d98164c82db7839a6201dd3cd6193ce9d53c` |
| [Context governance](../context-governance/validation.md) | `9cffc559badcc8ebfef26ed00e119985532cf1cf` |
| [Arena-18 P0 remediation](../arena-18-p0/README.md) | `f1ff6deb99f53e124cb01174fc12d6fba4ccb0c0` |
| [Phase B](../execution-integration/README.md), integration base | `4450be89de436c291f7a5816e958d849fa14a45b` |
| [Execution-event v1 schema](../../contracts/execution-event/schema.v1.json), [valid](../../contracts/execution-event/fixtures/valid.ndjson) and [invalid](../../contracts/execution-event/fixtures/invalid.ndjson) fixtures | `c0db6ecdc6d6f8299dbc52f48305706f032b84a9` |

The integration branch is `governance/observability-checkpoint`. The pilot
history was merged at `36c10d6`; the Phase B base already contains the other
pinned histories. Original reports, oracle labels, historical input and the
contract fixtures were preserved. No candidate sessions, inference or paid
experiments were launched.

`Run.create(..., execution_budget=..., require_observability=True)` pins
protection in the existing run policy. The trusted host owns one ordered
`Observer` per execution, a monotonic seconds clock, the coordinator key,
telemetry, and the only transport callback. Its `observe(headroom)` callback
passes the sample and host clock to `assess_step` in
[`controls/execution_observability.py`](../../controls/execution_observability.py)
and returns that function's `ObservationDecision`. The callback runs inside the
dispatcher transaction; keep it local and bounded, without ledger reentry.
Use `Run.observe_execution(key, observe)` for host heartbeats, observations
of terminal activity, or other events independent of a proposed send. No
timer or telemetry collector is installed by this integration. Resume
diagnostic observation only with trusted ordered evidence for the epoch;
the in-memory observer does not restore soft windows after process failure.

The dispatcher combines measured token headroom (after the proposed
admission) with P0's resolved exposure state and host-attested diagnostic
headroom. Zero unreserved USD does not by itself invalidate an already
reserved lane. Legacy run policies keep their established behavior.
Mandatory findings take precedence even when a valid dispatch preflight
already denies the proposed request. The receipt is the
`execution_contained` audit row; it is also the run-wide admission seal.
The v1 adapter exports the primary reason as a `governance_decision` and
links the receipt with a compact evidence reference. The audit row retains
all mandatory reasons. This outbound interchange does not take in
authorization, assert settlement, or invent a transport receipt.

The admission guarantee starts at the committed seal. Pre-existing
write-ahead intents may still be in flight; this checkpoint establishes no
physical cancellation of old sends. No native tool, nested dispatch or
provider path is inferred from the local guarantee.

## Acceptance

| # | Verdict | Evidence |
| --- | --- | --- |
| 1 | PASS | The existing `Run.dispatch`, detector, P0 reservation and accounting ledger are used. The published v1 validator accepts the durable-decision projections. |
| 2 | PASS | All three labeled mandatory samples produce a committed receipt before the triggering operation returns or raises. Separate tests cover mandatory precedence over a budget rejection. |
| 3 | PASS | Zero synthetic transport callbacks or newly admitted tokens after the seal, including calls from concurrent lanes on a reopened run. Session pickup cannot bypass it. |
| 4 | PASS | Productive samples complete via the local transport. Pickup retains cumulative token and USD commitments. The unchanged Phase B suite separately races two lanes for the same remaining capacity. |
| 5 | PASS | The trusted-clock control replaces a forged source time. Time-, sample- and headroom-bounded controls pass, including closure in the step that consumes remaining token headroom. |
| 6 | PASS | Missing or repeatedly incomplete required telemetry, unavailable clock or transport, absent verdict, and missing coordinator authority admit no request. Independent Phase B tests retain P0 inventory/reservation rejection. |
| 7 | PASS | The 11 scenarios replay through protected dispatch and trusted heartbeat/terminal event entry points; all 17 labels match with three mandatory receipts. The private historical replay reproduced all 2,337 events separately, with pinned input hashes. |
| 8 | PASS | Local enforcement is verified. Native OpenCode containment, isolated OpenCode with a broker, and authoritative provider reconciliation remain **BLOCKED** as in [Phase B](../execution-integration/README.md#containment). |

## Reproduce RED and GREEN

From a clean checkout with Python 3.11:

```sh
python -m pip install -r contracts/execution-event/requirements.txt
python -B -m unittest discover -s contracts/execution-event -p test_observability_integration.py -v
python -B -m unittest discover -s contracts/execution-event
python -B -m unittest discover -s tests -p test_execution_budget.py
python -B -m unittest discover -s distribution/opencode/evaluation/p0
```

For RED, check out each GREEN commit's parent in a disposable worktree and
apply only `git diff <green>^ <green> -- contracts/execution-event/test_observability_integration.py`.
Run the focused command above before applying any implementation diff.
For GREEN, run it on the listed commit.

| Increment | RED | GREEN |
| --- | --- | --- |
| Trusted sample adapter and v1 projection | Three tests errored because the adapter was absent. | `4a8ebf9`: 3 passed |
| Run seal and protected replay | The original three passed; protected fixture setup rejected the unsupported `require_observability` policy. | `90e9586`: 7 passed |
| Mandatory decision during ordinary denial; missing transport | Two errors: no mandatory receipt on overlapping denial and a non-callable transport reached after admission. | `920c81a`: 9 passed |

The historical replay requires the authorized private directory described in
the [pilot report](README.md#reproduce). Set `DESTACK_CONSUMPTION_AUDIT` to that
directory, then run `python -B -m unittest discover -s tests`. Both historical
tests run with that setting. Their inputs were hash-checked against the pilot
report before and after verification. No raw history is published by this branch.

## CI bytecode regression

[Run 52686424330](https://github.com/Iosanrriu/DEStack/actions/runs/52686424330)
on `98971b53e10f0ca83bdee437b98956d1f2b00192` failed five root tests.
To reproduce RED, use a fresh checkout of that SHA with Ubuntu 26.04 and
CPython 3.11.18. Leave `PYTHONDONTWRITEBYTECODE` unset and run the workflow
steps in order. `python -m unittest discover -s tests` imported the
historical adapter and created `opencode_history.cpython-311.pyc` under the
catalogue skill's `__pycache__` before the snapshot and projection tests ran.
The strict path checks correctly rejected the resulting input.

For CI-equivalent local validation, start from a fresh checkout, set
`PYTHONDONTWRITEBYTECODE=1` in the shell (`export PYTHONDONTWRITEBYTECODE=1`
in Bash or `$env:PYTHONDONTWRITEBYTECODE = '1'` in PowerShell), and run the
updated [`validate.yml`](../../.github/workflows/validate.yml) commands in
order. The job variable also reaches Python subprocesses; keep `-B` for the
documented standalone commands. The workflow installs the pinned contract
dependency before testing. The contract integration suite raises an import
error when `jsonschema` is absent.
