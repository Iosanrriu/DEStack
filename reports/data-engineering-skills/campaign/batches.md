# Skill ON/OFF — frozen batch allocation

Candidate and prepared consumer source: `d5174260a141f91b5e7afe84cea8b6f8a4ad478e`.
Frozen [case cards](../cases.md) blob: `d21705efffdbe9e22065fc0e04c9c015f3ad6eb0`.
Prepared operator record `destack-skill-assignments-d517426-r2.json` SHA-256:
`72d0ac5b1d359612e8525f0ba4de4a6b536e7966a5628138c70e24f6670fff9f`.
Selection uses the record's one-based slots and preserves its relative order.

| Batch | Assignment filter | Slots | Pairs | Sessions | Clarifications | Authorization |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 1 | `repetition == 1` | 001–002, 005–006, …, 069–070 | 18 | 36 | Up to 6 | Available credits only; no additional spend |
| 2 | `repetition == 2` | 003–004, 007–008, …, 071–072 | 18 | 36 | Up to 6 | Pending separate authorization |

Both arms use OpenCode 2.6.7, `build`, and `openai/gpt-6.2-sol#high`.
Use the existing [runbook](runbook.md) for per-assignment time limits, scripted
replies, independent evaluation and evidence capture. The [Core High evidence][core]
records provider availability and the [containment remediation][containment].
The unit of concurrency is a complete pair, with at most four pairs in flight.
Stop launching on credit exhaustion or a general provider failure; retain every
attempt. Do not replace assignments or change the frozen criteria between batches.

Publish the Batch 1 individual and paired evidence under
`reports/data-engineering-skills/`, verify the exact remote commit and stop.
One observation per arm and case supports preliminary comparisons only.
Promotion, consolidation and Arena are outside this batch.

[core]: https://github.com/Iosanrriu/destack-3.1.1-review/tree/6b7440a68068bc9ff837cf49406d5698ed419627/core-on-off-high
[containment]: https://github.com/Iosanrriu/DEStack/blob/0aada1d6e18aeb708179d473542cb8474f051a61/docs/evaluation.md
