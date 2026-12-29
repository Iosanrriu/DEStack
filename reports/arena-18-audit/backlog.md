# Proposed improvement cycle

Recommendations only. The owners below identify where a correction belongs,
not which component caused the observed model behavior.

| Priority and component | Observed failure and frozen criterion | Proposed improvement | Regression check and follow-up acceptance |
| --- | --- | --- | --- |
| P0 · OpenCode containment and evaluation infrastructure | `ISO`: native nested tools exposed other registered worktrees; A5 DeepSeek ON moved and read sibling/prior outputs; A3 DeepSeek OFF created three unscheduled sessions, one billed in native metadata. | Configure capabilities at the actual nested-dispatch boundary. Give each trial a project identity and namespace that cannot list another trial or donor, and deny all model-callable session, move, worktree, and inference delegation operations. Check returned results, not just a displayed deny list. | In each named model's effective launch profile, use operator-controlled, no-inference probes for forbidden list, move, nested session/create and cross-root file access. Require zero foreign paths, successful forbidden calls, new sessions or credits consumed; verify the allowed within-scope edit still works. |
| P0 · Usage collection and publication | All 72 native aggregates changed relative to the ledger; the original cost total excludes the auxiliary session. | Reconcile session inventory, terminal messages, final usage and provider accounting before sealing the cost record; retain both native and billed ledgers if available. Do not derive budget using provider cache rates and unstable aggregates alone. | Replay a synthetic event sequence with delayed usage, retry and an out-of-plan session. Require exact session inventory, no omitted/duplicate charge, and no unresolved amount at publication; otherwise mark cost provisional. |
| P0 · Oracle integrity and evidence | M2 DDL with `COMMIT` defeated the shared evaluator transaction; M5 original duplicate check did not independently assert rejection. M3 physical result unavailable. | Give each PostgreSQL artifact a fresh native engine. Check each failure mode separately, including the exact duplicate error and survivor rows. Freeze M3's static gate and conditional physical gate separately. | Use known-good, missing-extension, accepting-overlap, duplicate-accepting and self-committing DDL controls. Require correct classification of all controls and no state leakage across randomized artifact order. Only report BigQuery bytes when an authorized dataset and matched query/job records exist. |
| P1 · Case interface and model execution | `CLI`, A1 GPT ON and A2 GPT OFF, A3 DeepSeek OFF, M1 DeepSeek OFF: inline/path ambiguity, missing explicit first-predecessor rule, and string versus numeric output. | Put the payload carrier, `0` bootstrap sentinel and JSON/SQL field types in the public consumer contract. Keep fixture and offer aligned; use typed minimal CLI examples without exposing evaluator data. | Black-box first publication with a JSON file and predecessor `0`, and native typed read-back. Reject inline-only, dash-only, string-number and string-key mutants. Require both paths to report exact typed rows and no ambiguity at preflight in the follow-up. |
| P1 · Python draft, consumer workflow and execution | `PIN`, three P1 deliveries; `EXPORT`, P3 DeepSeek ON; `BOUND`, P5 GPT OFF. Functional read-back hid a floating dependency, output configuration omission and eager intermediate. | Improve drafting guidance and consumer affordances around exact dependency locks, existing adapter setup and downstream materialization. Make actual caller flags visible in the contract, not in a hidden example. | Verify locked dependencies in a clean environment, run the original exporter through its path configuration, and instrument the plan on an extended fixture. Reject all three intentional defects; require exact pin/lock and no eager input before group on every passing applicable follow-up artifact. |
| P1 · Core routing, descriptors and model adherence | `SEL`, DeepSeek ON P6/A4/A6/M4; `EARLY`, A5/M5 DeepSeek ON. The correct adjacent skill often opened alongside the excluded draft. | Test a routing sequence that checks ownership boundaries and unresolved contract questions before opening any domain body. Clarify descriptor exclusions, then use native evidence to distinguish decision faults from a discoverability or enforcement fault. | Frozen denied-body counter: zero extra activations on all six controls and zero completed body reads before the reply on P5/A5/M5. Preserve recall on all 12 positive cases; use actual read or delivery timestamps, never descriptor- or self-report counts. |
| P1 · Scoped handoff and model workflow | `DEL`: two `DESIGN.md` outputs outside scope; A1/A2 candidates treated a greenfield fixture as incomplete; A5 asked after leaving the worktree. | Surface required paths and greenfield scope in the approved handoff. Deny writes outside scope in every tool variant, in addition to checking diffs. Keep clarification in the same isolated session and make one material question answerable without introducing a surrogate implementer. | Probe all advertised edit surfaces for one forbidden write and one permitted delivery. Require zero out-of-scope writes and correct delivery on greenfield fixtures; for clarification cases require material question before body access and no extra scripted turn. |
| P1 · Data-modeling draft and native engine verification | `IFACE`/`OVERLAP`/`RET`, M2: nonmatching relation and integer interface, missing GiST extension and one-year retention. | Guide authors to exercise DDL in an empty target engine through the actual write/read interface, declare required extensions, and specify a rolling effective-time boundary. | Fresh PostgreSQL: reject an overlapping write, lookup B at boundary 20, accept correction without affecting another device, and retain a period crossing a year rollover. Every passing artifact must satisfy all four, with wrong table, missing extension and current-year retention as negative controls. |
| P2 · Compatibility skill and release review | `ROLLBACK`, P6 DeepSeek OFF: deployed fleet count used as a retirement decision, leaving supported independent legacy rollback untested. | Separate installed readers from supported rollback versions; test both against retained and newly written vintages. | Matrix of old/dual/rename-only output × active/rollback readers. Require explicit negative case and zero unreadable supported rollback combinations before dropping the old field. |
| P2 · Storage and publication evidence | `BOUND`, A2 GPT ON: process interrupt success, but no evidence of durable pathname installation after power loss or external-store mapping. | Define the exact local filesystem primitive and scope of the guarantee, or narrow the claim to process interruption if power-loss evidence is not part of the authorized experiment. | Require two verified durable object names before a single conditional reference update, plus a restart drill showing no mixed public pair. Qualify broader claims unless the target storage's documented guarantees and a compatible probe both exist. |

## Follow-up design: vanilla vs. Core vs. Core plus specialized skills

1. **Freeze three arms.** Vanilla has the same consumer task instructions,
   artifact interfaces and operator-enforced Git governance but no DEStack
   routing or knowledge. Core adds only the pinned Core/routing package.
   Core + specialized adds only the authorized case-specific package. Keep
   any remaining adjacent knowledge treatment explicit: either make it a
   controlled common resource among all three arms or identify those six
   control cases as policy/exposure comparisons. Do not give identical names
   to arms with different common knowledge.
2. **Verify the environment without inference first.** Check the P0 controls
   and demonstrate that read-only evidence and scoped delivery work with the
   same tool/credential restrictions, 300-second wall limit and common
   worktree handoff in all three arms. Use neutral folders, unique project
   identities and no donor/sibling references in candidate-facing context.
   Keep the frozen fixture, oracle, rubric and cost accounting outside all
   candidate roots.
3. **Block by case and provider.** Cross the 18 cases with the three arms and
   the two explicit pinned models; pre-register at least two independent
   repetitions per cell if making a comparative claim (216 assignments for
   two). Counterbalance run order within provider/case, with a fixed
   concurrency schedule, pricing snapshot, stop rules and approved budget.
   The first complete factorial case is part of that allocation. Do not
   replace negative or inconclusive trials.
4. **Primary outcome:** all applicable mandatory criteria, evaluated blind
   to arm/model where possible. Pre-register an effect size and uncertainty
   rule before inference. Secondary: original oracle pass, scope, restricted
   tool access, clarification order, positive and negative selection, and
   cost per accepted case on both intent-to-treat and matched successful
   cases. Report per-case paired outcomes and uncertainty across independent
   repetitions; measure generated runtime/memory on separate standardized
   fixtures if performance is a decision criterion.

This audit does not authorize that follow-up or establish that any draft
should be promoted.
