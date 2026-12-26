# Context map — OpenCode 2.6.7, 2026-12-24

The runtime is the Windows [isolated profile](../distribution/opencode/README.md).
The ordering below describes this implementation, not an Agent Skills requirement.

| Layer | Owner and source | Discovery, load and scope | Overhead and limits |
|---|---|---|---|
| System | Provider, selected model and OpenCode built-ins | OpenCode assembles these at inference. DEStack selects model/variant in a run, and can configure an agent; provider policy and hidden instructions remain outside its control. | `baseline`, tool definitions and environment from context usage/index; estimates, not full system internals. |
| Agent | OpenCode built-in `build` plus repo `opencode.json` | Selected per root session; config appends agent permissions. No duplicate project prompt or custom system body. Built-in helper roles exist; delegation from `build` is denied in the profile. | Custom prompt overhead absent by configuration; built-in contributions can be bundled with system overhead. |
| Project | Repo `AGENTS.md`, OpenCode global/ancestor/nested discovery | V2 documents global and project assembly, plus nested instructions discovered on read. `CLAUDE.md` is a fallback. T1 loaded both repo `AGENTS.md` and global Claude guidance; private launcher disables the Claude fallback and uses fresh XDG config. | T1 estimates: 137 repo + 1,133 global Claude tokens. Inspect instruction source labels; no assumption that “nearest wins.” |
| Skill discovery | Local catalogue and pinned originals; OpenCode registry/policy/tool catalog | OpenCode documents built-ins, user/ancestor `.agents`, `.claude` and `.opencode` sources, explicit dirs/URLs, plugins, MCP or Console. Later sources may override IDs. `skill.use` limits the exposed list; the selected agent has its own permission check. `disable-model-invocation` hides originals from model guidance without blocking an allowed explicit load. | Count separate filesystem, available API, advertised IDs and successful calls. The policy-filtered API does not reveal every internally registered ID. |
| Skill instructions | Canonical `SKILL.md` under `catalog/` or `references/pstack/` | Read when routed, or call `skill` with an allowed ID. Direct file reads are a distinct path. Long resources stay out until needed. | Context `skills` and file/tool usage. Selection, read and functional proof differ. |
| Supporting references | `references/`, `docs/`, labs and local research checkouts | On demand through explicit local reads, except excluded reference clones in the private profile. No registered external references or MCP in the verified profile. | Check additional tool reads rather than attributing database or web docs to persistent context. |
| Task | User and active OpenCode session | Current ask, history, existing files, tool results. New sessions isolate task history; no forced compaction. | Measured occupancy and growth; distinguish cumulative usage from cache and input occupancy. |
| Tools | Built-ins, policy and `opencode.json`; MCP/plugins only when configured and authorized | Context assembly can include native definitions and Code Mode guidance. No external MCP/reference entries in the private audit. Keep read, skill and shell verification available; shell defaults to approval except the exact replay check. | Tool catalog estimates, tool count and output; shell permission is not OS-level containment. |

**Effective sources.** Before changes the shared service showed one user config
directory, no repo/ancestor OpenCode config, and 34 exposed skills (17 Claude,
14 `.agents`, 3 built-in or plugin). `~/.claude/CLAUDE.md` was an observed
instruction source; there was no configured Windows machine policy. The repo
profile points only to `catalog/core/skills` and `references/pstack/skills`,
denies unknown skill IDs and checks the resolved path of its three allowed
IDs. The private service keeps established model authentication; no credential
is copied into the repo. Built-in OpenCode plugins and underlying host access
remain part of the runtime. Unscanned tool/plugin variations or other local
clients require a new audit.

Sources: official [config](https://opencode.ai/docs/config/),
[instructions](https://opencode.ai/docs/instructions/),
[skills](https://opencode.ai/docs/skills/), [permissions](https://opencode.ai/docs/permissions/),
and [API](https://opencode.ai/docs/build/api/); `opencode --version`,
`opencode debug config`, location-scoped APIs and [session evidence](phase1.md).
Codex and Claude Code share only the portable file/contract design here.
