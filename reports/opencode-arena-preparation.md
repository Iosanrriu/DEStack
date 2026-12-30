# OpenCode factorial Arena — preparation status

**2026-12-29 · Blocked on the previously defined 54-case Arena manifest.**
This is an operator record. No Arena prompts were sent and no Batch 2
results were imported.

## Verified inputs

| Input | Pinned evidence |
| --- | --- |
| Native session mechanism | [Verified capability test](https://github.com/Iosanrriu/DEStack/blob/a098fb838ca9d5bb43c7acde54209138b50cfa71/reports/opencode-multiprovider.md): create a root session with an explicit model and location, send the prompt, and read the session and assistant records. |
| Immutable catalogue and fixture source | [`d5174260a141f91b5e7afe84cea8b6f8a4ad478e`](https://github.com/Iosanrriu/DEStack/tree/d5174260a141f91b5e7afe84cea8b6f8a4ad478e), verified as an ancestor of the observed feature branch tip. Frozen case cards blob: `d21705efffdbe9e22065fc0e04c9c015f3ad6eb0`. |
| Corrected common preparation | [`5616a1efd53090e1614c1e1291ce480fff13bc19`](https://github.com/Iosanrriu/DEStack/blob/5616a1efd53090e1614c1e1291ce480fff13bc19/reports/data-engineering-skills/campaign/runbook.md), directly verified as `origin/feature/data-engineering-skills`. The catalogue has no diff from the pinned source. This commit publishes preparation, not Batch 2 outcomes. |
| Existing specialized cases | `P1–P6`, `A1–A6`, `M1–M6` in the frozen order. The local Batch 2 plan matches the published source and the frozen original assignment manifest digest. P1, slots `003–004`, is first **in Batch 2**. |
| OpenCode catalogue | Installed OpenCode 2.6.7 lists `openai/gpt-6.2-sol#high` and `openrouter/deepseek/deepseek-v4.1-flash-1214#none` as enabled model/variant combinations. Local Batch 2 final metadata records explicit GPT High, demonstrating programmatic selection there. There is no effective Arena model record yet. |

## Assignment preparation

For each confirmed Arena case, the four assignments are GPT ON, GPT OFF,
DeepSeek ON and DeepSeek OFF, using the explicit configurations above.
Use the same case card, literal prompt, fixture and oracle across all four.
Use separate clean consumer worktrees and root sessions, with the corrected
common handoff and Git governance in both arms. Keep the model fixed within
each ON/OFF pair and hold permissions and common context constant. The
specialized campaign's ON treatment adds only that case's authorized draft
skill; do not assume the Arena treatment is equivalent without the manifest.
Verify the effective model/variant in the assistant message records; grade
artifact delivery and the frozen oracle separately from session completion.

The 36 local Batch 2 finals are potential GPT reuse inputs. Reuse requires
matching case and repetition, literal prompt, fixture and corrected
handoff, governance, projection and routing exposure, effective tools and
permissions, model/variant, and evaluation criteria. The specialized
campaign records and branch do not identify the Arena's 54 ordered case
entries, its first assignment, or their treatment. No equivalence or
case-to-slot mapping is asserted.

## Conditional request and cost estimate

If the manifest contains 54 case entries each crossed with all four
conditions, the no-reuse plan is **216 initial candidate requests**,
including **108 OpenRouter requests**. Four requests belong to the first
case, leaving 212 after it, including 106 OpenRouter requests. These are
candidate prompts; tool steps, retries and any authorized clarification
continuations are separate. Verified GPT reuse would reduce only the GPT
count.

OpenCode's enabled DeepSeek listing at preparation time reported
USD 0.015 per million uncached input tokens, USD 0.06 per million output
tokens and USD 0.0003 per million cache-read tokens. As an illustrative
coding-workload estimate, price the 36 actual Batch 2 coding sessions'
token volumes at the DeepSeek rates, counting all input as uncached and
including reasoning in the output allowance. For 108 runs, median volumes
(74,542 input and 2,111 output per session) imply **USD 0.13**; the separate
observed maxima (147,012 and 8,412) imply **USD 0.29**. Neither scenario
measures DeepSeek coding behavior or caps spend. These estimates do not
use the fixture-read capability test.

**Required to resume:** the published SHA and path for the 54-case Arena
manifest, or the authoritative ordered case list and ON/OFF definition.
Until then, first-case execution, remaining case materialization and
Batch 2 reuse are unverified.
