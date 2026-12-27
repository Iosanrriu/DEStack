# SQL skill: frozen first comparison

**Hypothesis:** Opt-in guidance helps repair accepted-input reconciliation
without rewriting a correct statement or activating for a readiness query.
The only treatment is authorizing the existing skill and its packaged resources
with the normal consumer projection. Neither the skill nor the task's
functional contract changes between arms.

Use OpenCode 2.6.7, `build`, `openai/gpt-6.2-sol#default`, fresh projects and
identical requests and permissions within each pair. Three tasks, two
independent repetitions each: repair, preserve a valid query, and a small
unrelated readiness query. Start the two arms in separate sessions per pair,
both serially in alternating arm order between repetitions. Budget: 12 task
prompts, 120 seconds per prompt, no retries. Stop launching if the runtime
cannot establish comparable native evidence or the project boundary fails.
Preserve all planned slots and distinguish failed, blocked and unlaunched.

The primary outcome is the paired difference in contract-correct repair
artifacts over the two repair pairs. Evaluate exact rows with the independent
v2 oracle, public BN, R10, historical regressions, and unseen controller-only
combinations before inspecting adherence. The valid control must preserve
bytes; the readiness task must return its specified value without using
the domain skill. Both arms must preserve supplied inputs. For relevant
opt-in tasks verify a full read from the locked local skill, before an edit
if the artifact changes. Native activation is disabled to avoid resolution
by a shadowed name. Verify the observed session/location, effective tool
restrictions and relevant file reads; project/network controls are scoped
OpenCode controls and do not certify an OS sandbox.

Decision: both repair pairs must favor opt-in in the same direction, with
all evidence and guardrails passing, to warrant a fresh confirmation on
another task family. Ties or opposite outcomes do not establish benefit;
missing evidence or any hard gate leaves the comparison inconclusive. This
sample cannot promote the skill. A correct Core counts as a successful repair.

Run from clean source via `python -B -m reports.sql-skill.run --cli <opencode.exe> --work <new-external-directory>`.
Keep raw session records, fixtures and SQL outside the checkout. The run
captures a freeze before inference and a compact result with per-attempt
artifact and evidence hashes. Use the [evaluation procedure](../../docs/evaluation.md)
for other skills rather than adding a campaign to CI.
