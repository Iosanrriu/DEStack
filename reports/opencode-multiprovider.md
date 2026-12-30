# OpenCode multiprovider capability test

**2026-12-29 · Windows · installed OpenCode 2.6.7 · PASS for one independent OpenRouter session.**

The installed `opencode models` and native model catalogue listed DeepSeek
V4.1 Flash 1214 as enabled. This test selected the newest listed standard
pinned DeepSeek Flash release, rather than the moving alias or a TEE variant.
The installed CLI also exposes `opencode run --model provider/model#variant
--format json`; the test used the shared OpenCode service instead.

| Evidence | Observed result |
|---|---|
| Invocation | `opencode api post /api/session` created a root session with an explicit location, model and fixture-read permissions. The coordinator sent one prompt via `tools.opencode.session.prompt`, then used the installed CLI API's session, wait and message endpoints to retrieve the persisted result. |
| Candidate | `ses_d3fd37d17ffeqiJ2iCu9FB9hzo`, agent `build`, separate disposable directory outside the checkout, no parent or fork. |
| Requested and effective model | `openrouter/deepseek/deepseek-v4.1-flash-1214#none` (`providerID=openrouter`, `id=deepseek/deepseek-v4.1-flash-1214`, `variant=none`) in the create request, saved session and both assistant messages. OpenCode recorded an existing credential for both messages. |
| Result verification | Session outcome `succeeded`; exactly one user prompt and one completed `read` of the intended fixture. The persisted assistant reply was exactly `cedar-7M4Q`. The coordinator independently read the fixture's `result=` value and confirmed an exact match. |
| OpenCode session usage | 2,410 input; 79 output; 0 reasoning; cache read 2,176 and cache write 0 (API fields reported separately). |
| OpenCode session cost | USD 0.000152046648 (rounded). OpenCode's reported session cost; provider billing was not independently queried. |
| Coordinator | Before and after, its saved session and latest assistant metadata showed `openai/gpt-6.2-sol#default`. Its model selection stayed unchanged. The catalogue exposes a separate `high` variant but did not map `default` to `high`, so the High effort label could not be independently confirmed. |
| Manual model selection | None. The DeepSeek model was selected in the candidate create request, through OpenCode and the existing OpenRouter connection. |

The disposable `fixture.txt` contained `control=maple-3Q2` and
`result=cedar-7M4Q` on separate lines. The prompt was:

> Use the read tool to read fixture.txt in this workspace. Return only the value after result=, with no other text or Markdown.

Base: `e11a114982639195a7096e3988050646f52b6eaa`. Publication scope:
this report only, on `evaluation/opencode-multiprovider`. Verification followed
the [change-control policy](../docs/change-control.md) and the local
`prove-it-works` and `test-behavior-not-implementation` principles.
The test stopped after the single candidate prompt; no Arena runs were launched.
