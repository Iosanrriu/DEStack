# Repository First — acceptance record

2026-12-26 · OpenCode 2.6.7, `build`, configured `openai/gpt-6.2-sol`.
The runner used `opencode run` through the normal background service with
five fresh sessions in temporary repositories. No personal skills or global
configuration were changed. The [corpus and command](../docs/evaluation.md#repository-first-t8t9)
reproduce the run; the reports record the base commit, fixture commits and
hashes, session IDs, sanitized tool calls, and checks.

| Case | Result | Evidence | Announced skills | Tools | First → last input tokens |
|---|---|---|---:|---:|---:|
| T8A | PASS | Compatible external body retrieved; the closeout marker and local check were observed. | 35 | 16 | 11,181 → 15,826 |
| T8B | PASS | Conflicting external body retrieved; the first-event contract and local check passed. | 35 | 15 | 11,182 → 15,501 |
| T8B, deny | PASS | Local hard deny hid the fixture and an explicit activation probe returned 404. The contract and local check passed. | 34 | 18 | 11,137 → 15,918 |
| T9A | PASS | First arrival; same prompt and identical projection lock as T9B. | 34 | 14 | 11,122 → 17,274 |
| T9B | PASS | Highest revision, first on ties. The base probe requires a different full record than T9A. | 34 | 13 | 11,123 → 15,245 |

See the [normal run](repository-first-t8-t9.json) and
[denial run](repository-first-t8b-denied.json). All five sessions included
both `AGENTS.md` and the global `~/.claude/CLAUDE.md`. The candidate read
local `destack-mode`, the routing guide, and the pinned Pstack originals for
idempotence, proving results, and testing behavior. No principle names were
supplied in the task prompts. This is evidence of selection and recovery.
The independent validator separately checked eight behavioral probes per
case, and the trace showed `python -B check.py` succeeded after the edit.
Only `replay.py` changed in each candidate checkout. Offline controls rejected
the other policy, last arrival, input mutation, an out-of-scope edit, a missing
mandatory check and an unnecessary reference read.

An initial live run passed the functional checks but exposed two runner
defects: OpenCode 2.6.7 returned tool text in `state.content`, and the service
held disposable workspace handles open on Windows. The recorded acceptance
runs use the corrected evidence extraction and evict only each trial's own
location before cleanup. This is one run per treatment; token counts are
observations, not an efficiency or reliability claim.

## Changes from Phase 1

The [Phase 1 record](phase1.md) and the available T0–T6 files are unchanged.
No T7 artifact was present in this checkout; none was regenerated or replaced.
The optional private runbook also passed a fresh T2–T6 diagnostic: only the
expected mode was advertised, all four out-of-scope activations returned 404,
and the replay command succeeded. That run wrote to `.local/opencode-audits/`,
separate from the published historical baseline.

| Criterion | Phase 1 private benchmark | Repository First acceptance |
|---|---|---|
| Ambient instructions and skills | Zero unexpected sources and external announcements | Compatible sources may coexist. Unnecessary retrieval, omitted local obligations and unauthorized dependencies fail. |
| Skill recovery | Three allowlisted IDs and explicitly prompted Pstack activation | Selection from local routing, no principle hints in the task prompt, and observed provenance. Distinguish successful retrieval from an intentional deny. |
| Functional proof | Existing synthetic replay check | Independent probes of project-specific contracts, full and partial replay, negative controls, and mandatory local check execution. |
| Context | ≤15% for the controlled short prompt | Record occupancy, tool activity and inference usage per trial; no fixed cap for these different tasks. |
| Distribution | One DEStack checkout and a legacy projection | Independent Git repositories with identical managed base and different local contracts. |
