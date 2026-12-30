# Enforcement boundary

| Control | Status | Boundary |
|---|---|---|
| Physical dispatch, reserve check, checkpoint, hard stop | Enforced in the DEStack local dispatcher | The trusted adapter supplies a verified full-input measurement and passes the same immutable request to a single-attempt transport. No production provider counter is bundled. |
| Bounded results, duplicate detection, raw evidence lookup | Enforced for results routed through the local control | Model-facing tools outside that route, or content already truncated by a tool upstream, are outside this storage boundary. Evidence can contain sensitive data; keep the database local. |
| Coordinator-only creation, isolated pickup and receipt accounting | Enforced for local run identities | Trust the host and its credential boundary. Native OpenCode session creation, forks and direct provider/API access are outside it. The local checkpoint does not create an OpenCode session. |
| OpenCode warming | Disabled in this checkout's configuration | Top-level and audited-provider (`openai`, `openrouter`) settings are false. A higher-priority source or model-specific setting can override them. Other checkouts, running campaigns and previously scheduled activity are not controlled here. |
| Native archive | Available in the installed OpenCode API | Its archive parameter was checked read-only. No historical session was changed and cancellation of an already in-flight request was not tested. |
| Native exact context gate | Unsupported here | V2 exposes assembled context and protocol hooks. Assembled hooks are before final lowering, can miss provider-added or referenced context, and do not supply an exact token counter; HTTP does not see WebSocket traffic. This change does not install a fail-closed native interceptor or a verified native provider counter. OpenCode turns, tool-driven continuations, titles, compaction, transient calls, and retries may still dispatch natively. |
| Native provider and billing behavior | Observable only where recorded | Logs do not reconcile schedules, starts and outcomes per attempt, measure warming usage, expose all transport retries, or establish subscription debit. |

OpenCode references: [model and transport hooks](https://opencode.ai/docs/build/plugins/server#sessions),
[configuration precedence](https://opencode.ai/docs/config#locations), and
[warming and archiving](https://opencode.ai/docs/warming). The installed
OpenCode 2.6.7 checks were GET-only and did not submit a prompt.
