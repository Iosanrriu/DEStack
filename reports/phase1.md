# Phase 1 — verification record

2026-12-24 · Git base `7e35f04747ce1281eca51b5b13110dea4171d590` plus local Phase 1 changes · OpenCode `2.6.7`, `build`, `openai/gpt-6.2-sol#high`. The private profile use and its limits are documented in the [context map](harness-capabilities.md) and [runbook](../distribution/opencode/README.md).

**Contract.** Remove unrelated ambient sources while retaining local read,
skill loading and independent verification. Compare identical single-step
READY prompts against T1. Require ≤15% of the 500,000-token window, no
unexpected project instructions or research references loaded, only the
expected skill announced, explicit load of an allowed original, denial of
unapproved skills, and a green deterministic replay check. Stop when these
checks pass or a limitation needs a separate integration decision.

| Criterion | Baseline → observed | Target and evidence | Status |
|---|---|---|---|
| Context initial (measured) | T0 outside repo **11,410** (2.282%); T1 **11,680** (2.336%); T2 **6,127** (1.2254%). T1→T2 **−5,553 tokens**, **−47.54%**, **−1.1106 pp**. | ≤15%; [T0](T0-context-audit.json), [T1](T1-context-audit.json), [T2](T2-context-audit.json). Same prompt, model and agent; private config/discovery is the treatment. | PASS |
| Unauthorized instructions and references | T1 had one unauthorized Claude instruction source; T2 had zero and no research references loaded or registered in the verified profile. | Zero; T2 and [T5](T5-isolation.json). | PASS |
| Unauthorized skill announcements and activations | Shared T1 advertised 34 external IDs, loaded none. Private T2/T3 advertised `destack-mode` only; no external activation. T5 denied all four attempts (404); three exposed IDs resolved to pinned/local files. | Zero; T2, [T3](T3-context-audit.json), T5. Raw registered-but-denied IDs cannot be counted reliably using the filtered API. | PASS in verified profile |
| Selective activation and work | T3 answered `4` with no tools; T4 explicitly loaded only `principle-prove-it-works`, which was absent from its advertised list. | [T4 audit](T4-context-audit.json) + T5 path. Implicit selection beyond the single negative case is unmeasured. | PASS |
| Functional verification | T6 loaded `principle-make-operations-idempotent` and `principle-prove-it-works`, then ran the existing replay check, exit 0. Independent invocation passed all 4 tests, including a fixture that detects the incorrect last-write-wins candidate. | [T6](T6-context-audit.json); `python -m unittest labs.cases.test_replay`. | PASS |
| Provenance and availability | Original Pstack 0.15.51, 53 locked files (all 24 principles, including 18 required, selected skills/playbooks, support files and MIT license). | `python controls/validate_pstack.py` and the [pin](../references/upstream.json). | PASS |
| Project instructions and controls | One concise repo entry; one canonical provider-neutral mode, four existing integration tests, deterministic catalogue/map generation. | Commands in `AGENTS.md`; no mass skill activation or duplicate upstream bodies. | PASS |
| Portability | Knowledge and procedures are in Markdown/Agent Skills format; tool paths and permissions live in the OpenCode adapter. | Windows OpenCode adapter run; other harnesses lack execution evidence. | PASS architecture; other harnesses INCONCLUSIVE |

**Token attribution.** Original T1 category estimate: 13,673, versus
11,680 measured. Its source estimates were 5,834 tools/Code Mode,
4,275 skills, 2,217 model/environment, 1,133 Claude, 137 project, 53 MCP, and
24 user prompt. T2 audit estimates 7,833 total; examples: 181 skill guidance,
227 project, 0 Claude. Extracting T1 later returned 13,133 estimated with
5,294 tools/Code Mode; its measured 11,680 did not change. Do not mix estimates
with measured occupancy or treat the category delta as exact. Both control runs
used one step and zero tools, activations or compactions. The 425,000-token
compaction trigger and 75,000-token reserve were unchanged. T6 grew from
6,173 to 6,821 measured (+648), with no compaction; input, output and cache
are recorded per step. Each published case is a smoke run. Billing and
elapsed time were not independently measured; [project stats](phase1-project-usage.json)
are aggregate.

**Source custody.** The pre-existing `references/context-audit.json` belongs
to the extensive research session (108,959 measured); it is not T1.
`references/usage-stats.json` is a project aggregate, not a controlled run.
Both original files and the separate `references/pstack-claude/` checkout
were left unmodified and untracked. `T1-context-audit.json` is a sanitized
extract of the original T1 session, not a repeat. The two AI Harness notes
remain unavailable in the searched locations; official OpenCode docs cover
the integration claims.

**Limits.** The launcher isolates the tested OpenCode instruction and skill
surfaces, not the host OS. It keeps built-in tools and the existing provider
login, and has no guarantee for sessions launched through another client or
with different ancestor/machine configuration. The existing `.destack/managed`
projection is still a lab, not an installer of the full Phase 1 profile.
Arena automation, model comparisons, and technology-specific skills remain
outside this phase.
