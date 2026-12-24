# Harness capability matrix — observed 2026-12-24

| Capability | Scope / evidence | Status |
|---|---|---|
| Project instructions | This session supplied an `AGENTS.md` instruction block; repo `AGENTS.md` is created for future work. | Observed here; general discovery order not inferred. |
| Skills | Current skill catalogue exposes local, system and plugin skills; `SKILL.md` has name/description frontmatter. | Observed availability, not automatic loading. |
| Explicit routing | `scripts/destack.py route` is a repository command; a natural-language request may explicitly ask for `destack-mode`. | Implemented / testable. No slash command claimed. |
| Delegation | Native role types are exposed to this session; `list_agent_models` exposes permitted model overrides. | Observed; native role activation must be evidenced per call. |
| Model selection | Available: gpt-6.3/6.2 Astra, 6.2/6.1 Sol, 6.1 Terra, 6/5.6 Luna with listed efforts. `mao doctor` reports root observed model UNKNOWN. | Observed availability; no identity/cost telemetry assumed. |
| CLI version | `codex --version` returned `codex-cli 0.177.4`; the Active Work client version is not exposed. | Observed CLI only. |
| Isolation | No documented per-session switch exposed here to suppress inherited skills. | Contamination potential; lab is catalogue-isolated, not harness-clean. |

Sources: tool metadata observed in this session; `python C:/Users/espin/.codex/mao/mao.py doctor`; OpenAI skill guidance consulted on 2026-12-24. Do not infer hidden prompts or traces.
