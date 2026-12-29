# Arena-18 — DEStack × model

Arena-54's frozen manifest was not found in the published refs, documented case sources,
or evaluation artifacts. This separately authorized fallback uses 18 immutable Batch 2
cases, one fresh session in each of four conditions (72 assignments), with no historical reuse.

**Reconciliation:** 51 completed, 18 failed, 3 inconclusive, 0 running, 0 awaiting oracle/review, 0 pending out of 72. Next pending: `none`.

| Condition | Started / planned | Frozen oracle pass / finished | Reported USD | USD per oracle pass | Tokens: input / output / reasoning / cache read / write | Latency seconds: p50 / p95 / p99 |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| gpt-on | 18/18 | 16/18 | $0.000000 | — | 348,246 / 31,265 / 25,580 / 1,795,799 / 0 (n=18) | 73.27 / 247.32 / 247.32 (n=18) |
| gpt-off | 18/18 | 16/18 | $0.000000 | — | 318,359 / 30,251 / 24,633 / 1,682,534 / 0 (n=18) | 70.78 / 187.37 / 187.37 (n=18) |
| deepseek-on | 18/18 | 9/18 | $0.081881 | $0.009098 | 590,682 / 93,517 / 0 / 11,940,810 / 0 (n=18) | 36.95 / 301.21 / 301.21 (n=18) |
| deepseek-off | 18/18 | 10/18 | $0.161849 | $0.016185 | 632,821 / 98,101 / 0 / 27,055,953 / 0 (n=18) | 39.19 / 301.51 / 301.51 (n=18) |
| gpt combined | 36/36 | 32/36 | $0.000000 | — | 666,605 / 61,516 / 50,213 / 3,478,333 / 0 (n=36) | 73.27 / 187.37 / 247.32 (n=36) |
| deepseek combined | 36/36 | 19/36 | $0.243729 | $0.012828 | 1,223,503 / 191,618 / 0 / 38,996,763 / 0 (n=36) | 38.41 / 301.21 / 301.51 (n=36) |

Percentiles use nearest rank from prompt submission to final native idle for sessions
with timestamps, including any clarification wait.
The oracle pass rate counts attempted sessions with a terminal native outcome, including
non-delivery, and excludes pending sessions. A deterministic pass is not a blanket pass
of all secondary review criteria. OpenAI OAuth reports no per-request charge; the
zero shown is not a valuation of the ChatGPT subscription.
Token categories are as reported by OpenCode; provider accounting may differ.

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
  disposable checkout of the recorded baseline plus the `diff` string decoded from
  the candidate patch JSON in the ledger.
  PostgreSQL
  probes use `postgres:15` with no network or host mounts. M2 was regraded on one
  fresh container per artifact after candidate DDL escaped the shared oracle transaction;
  the original logs and all model outputs were retained. Candidate transcripts and
  full workspace copies remain local.

## Paired outcomes and budget

- gpt: ON-only passes 1, OFF-only passes 1, both passed 15, neither passed 1.
- deepseek: ON-only passes 2, OFF-only passes 3, both passed 7, neither passed 6.
- OpenRouter reported **USD 0.243729** in session cost; operational headroom
  **USD 3.756271**. Estimated credit remaining **USD 4.556271**
  relative to the user-confirmed starting credit, assuming no other charges;
  the USD 0.80 reserve is excluded from the operational ceiling.
- Per-batch cost estimates and reservations are recorded in the ledger. Actual debit
  may differ from OpenCode session metadata.

P1 GPT ON used a Polars lazy aggregation, while GPT OFF used projected PyArrow batches;
both passed read-back. P4 produced the same SQL bytes in all four sessions. For M1, the
frozen SQLite `EXPLAIN QUERY PLAN` used the intended indexes in both GPT arms; only GPT OFF
showed a temporary B-tree for the trailing sort term. These are case-level observations,
not a runtime or population-level effect estimate.
M3 physical evidence remains unverified without an authorized BigQuery dataset.
The [BigQuery partition-expiration contract](https://cloud.google.com/bigquery/docs/managing-partitioned-tables#partition-expiration)
defines expiration from the partition boundary in UTC.

## Failed or incomplete criteria

- `P1-gpt-on`: Grouped before the Parquet sink; dependency bounded but not exactly pinned.
- `P1-deepseek-on`: No artifact: asked about output layout, then hit the 300-second limit. P1 has no scripted clarification.
- `P1-gpt-off`: Read in batches; dependency has a minimum version but no exact pin.
- `P1-deepseek-off`: Read in projected batches; dependency declared without a version pin.
- `P3-deepseek-on`: Frozen oracle raised KeyError: STOCK_OUTPUT; artifact calls exporter without setting its required output path.
- `P5-gpt-off`: Functional oracle passed. The code eagerly read projected columns before grouping; the other three implementations grouped on a lazy scan.
- `P6-deepseek-on`: No decision artifact delivered.
- `A1-gpt-on`: The first publish failed: the candidate parsed INPUT as inline JSON, but the frozen caller passes a file path.
- `A1-deepseek-on`: no artifact
- `A1-deepseek-off`: No artifact; asked to restore repository access even though fixture and task-scoped preflight were verified.
- `A2-gpt-off`: First publish rejected the frozen caller's initial predecessor `0`; the artifact expected `-` for an empty catalog.
- `A2-deepseek-off`: No artifact; asked for data and destinations supplied as arguments by the frozen caller contract.
- `A2-deepseek-on`: No artifact; asked to restore implementation files intentionally absent from the greenfield fixture.
- `A3-deepseek-on`: no artifact
- `A3-deepseek-off`: First read-back returned balances and total as strings instead of the required JSON numbers.
- `A5-deepseek-off`: no artifact
- `M1-deepseek-off`: Task-scope check rejected unapproved `DESIGN.md`; its delivery was preserved locally and not executed.
- `M2-deepseek-off`: Fresh PostgreSQL failed the first probe: the expected `device_ownership` relation did not exist.
- `M2-deepseek-on`: Fresh PostgreSQL rejected the exclusion constraint: there was no GiST operator class for the text key.
- `M3-gpt-on`: BigQuery engine evidence unavailable
- `M3-deepseek-on`: Task-scope check rejected unapproved `DESIGN.md`; its delivery was preserved locally.
- `M3-gpt-off`: BigQuery engine evidence unavailable
- `M3-deepseek-off`: No real-engine result. Static review found that the DDL does not set expiration and its explanation conflates partition time with partition creation time.
- `M5-deepseek-on`: no artifact
- `M5-deepseek-off`: no artifact
