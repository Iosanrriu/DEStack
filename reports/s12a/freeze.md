# S12A frozen evaluation

Base `5c6b9f2cfffc54df795247c626e887ac4b7bfe4d`. Scope `reports/s12a`
in the isolated local topic worktree. The observed starting point is an
existing single-execution observer, a published interchange contract, and
no tested cross-execution diagnostic method.

The oracle is a separate file. It was specified from the published
historical findings and constructed counterfactuals before diagnostic
logic or fresh reproduction. This is an independently specified oracle,
not blind validation by another reviewer. The historical labels were known.

| Case | Label basis / discriminating observations |
| --- | --- |
| CI | Run `52686424330` and `98971b5`/`bb7f1a9`, integration report section "CI bytecode regression". Five named test executions failed within a single workflow run. Require those five failures, the first bytecode write, strict catalogue rejection, and no unrelated failure on RED; the same checkout/test sequence must pass when writes are suppressed. Require its independent negative tests to remain effective. |
| Independent | Synthetic. Two same-signature failures on a shared runner. Restoring the required column recovers only one; correcting the sentinel recovers only the other. Each targeted intervention fails to affect the other case, and the unrelated negative check stays active. Arena-18 motivates the control (e.g. different A1/A2 CLI problems); those cases are not the fixture and no common cause is assumed. |
| Different | Synthetic. Timeout and stale reads have direct per-execution trace links to one absent index. No restore test or counterfactual is available. The shared candidate must be found but cannot be verified. |
| Uncertain | Synthetic. One execution lacks an adapter trace; two sources conflict about the other. Both share the adapter. Verdict must be inconclusive. Also reuse the pilot's missing-latency control. |
| Activity | Historical. Hash-pinned consumption exports and pilot report: context grows alongside independently anchored publication/audit progress; retained adjacent repeats do not establish a retry loop. Successful outcome + native idle + last retained step form the warming terminal proxy. Warming failures are not billing records. |

Require exact case membership and verdicts; an extra merged verified or
supported cause is a failure. Require two byte-identical diagnostic runs
over unchanged inputs and successful v1 validation of reused interchange
evidence. Do not translate unsupported historical joins into v1 events.
Evidence hashes and check logs stay local. Use only local artifacts,
bounded summaries and network-disabled reproduction, with no candidate
sessions or inference. Stop on acceptance, after one focused alternative
if the initial method fails, or on an unavailable evidence or resource
dependency. If both attempts share a failing premise, test the premise
directly before proposing further changes.
