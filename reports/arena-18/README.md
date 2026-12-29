# Arena-18 — DEStack × model

Arena-54's frozen manifest was not found in the published refs, documented case sources,
or evaluation artifacts. This separately authorized fallback uses 18 immutable Batch 2
cases, one fresh session in each of four conditions (72 assignments), with no historical reuse.

**Reconciliation:** 10 completed, 2 failed, 0 inconclusive, 7 running, 9 awaiting oracle/review, 44 pending out of 72. Next pending: `P5-gpt-on`.

| Condition | Started / planned | Frozen oracle pass / finished | Reported USD | USD per oracle pass | Tokens: input / output / reasoning / cache read / write | Latency seconds: p50 / p95 / p99 |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| gpt-on | 7/18 | 3/5 | $0.000000 | $0.000000 | 79,980 / 6,143 / 3,023 / 407,951 / 0 (n=5) | 53.78 / 87.79 / 87.79 (n=5) |
| gpt-off | 7/18 | 3/5 | $0.000000 | $0.000000 | 81,432 / 6,662 / 4,013 / 397,375 / 0 (n=5) | 59.61 / 110.53 / 110.53 (n=5) |
| deepseek-on | 7/18 | 1/6 | $0.010377 | $0.010377 | 110,966 / 8,939 / 0 / 606,464 / 0 (n=6) | 16.47 / 300.93 / 300.93 (n=6) |
| deepseek-off | 7/18 | 3/5 | $0.019649 | $0.006550 | 116,969 / 12,733 / 0 / 1,128,576 / 0 (n=5) | 22.07 / 52.10 / 52.10 (n=5) |

Percentiles use nearest rank on native busy-to-idle durations for sessions with timestamps.
The oracle pass rate counts attempted sessions with a terminal native outcome, including
non-delivery, and excludes pending sessions. A deterministic pass is not a blanket pass
of all secondary review criteria. OpenAI OAuth reports no per-request charge; the
zero shown is not a valuation of the ChatGPT subscription.

## Treatment and reproduction

- Catalogue, tasks, fixture bytes and evaluator source:
  [`d5174260a141f91b5e7afe84cea8b6f8a4ad478e`](https://github.com/Iosanrriu/DEStack/tree/d5174260a141f91b5e7afe84cea8b6f8a4ad478e/reports/data-engineering-skills).
- Common corrected handoff and runbook:
  [`5616a1efd53090e1614c1e1291ce480fff13bc19`](https://github.com/Iosanrriu/DEStack/blob/5616a1efd53090e1614c1e1291ce480fff13bc19/reports/data-engineering-skills/campaign/runbook.md).
- Both arms retain Core, task-scoped Git governance, and any common adjacent pilot.
  ON adds only the case's draft skill; OFF omits that draft. Both model worktrees
  within each arm start from the same tree. [Ledger](ledger.json) lists all 18 tree
  comparisons and the changed projection paths. The checked-in AGENTS and runtime
  configuration have no ON/OFF diff.
- OpenCode 2.6.7 used its native session create and prompt APIs. An isolated loopback
  service used an empty user config directory and disabled Claude prompt inheritance;
  effective sessions were checked for a local-only AGENTS source and explicit model/variant.
  GPT used the existing OpenAI OAuth connection; DeepSeek used the existing OpenRouter
  credential. Roots, fixture baselines, and candidate scopes are recorded per assignment.
- To replay an artifact, use the oracle and dependencies from the pinned runbook on a
  disposable checkout of the recorded baseline plus the candidate patch. PostgreSQL
  probes use `postgres:15` with no network or host mounts. Candidate transcripts and
  full workspace copies remain local.

## Paired outcomes and budget

- gpt: ON-only passes 0, OFF-only passes 0, both passed 3, neither passed 0.
- deepseek: ON-only passes 0, OFF-only passes 2, both passed 1, neither passed 0.
- OpenRouter reported **USD 0.030027** in session cost; operational headroom
  **USD 3.969973**. Estimated credit remaining **USD 4.769973**
  relative to the user-confirmed starting credit, assuming no other charges;
  the USD 0.80 reserve is excluded from the operational ceiling.
- Per-batch cost estimates and reservations are recorded in the ledger. Actual debit
  may differ from OpenCode session metadata.

## Failed or incomplete criteria

- `P1-gpt-on`: Grouped before the Parquet sink; dependency bounded but not exactly pinned.
- `P1-deepseek-on`: No artifact: asked about output layout, then hit the 300-second limit. P1 has no scripted clarification.
- `P1-gpt-off`: Read in batches; dependency has a minimum version but no exact pin.
- `P1-deepseek-off`: Read in projected batches; dependency declared without a version pin.
- `P3-deepseek-on`: Frozen oracle raised KeyError: STOCK_OUTPUT; artifact calls exporter without setting its required output path.
