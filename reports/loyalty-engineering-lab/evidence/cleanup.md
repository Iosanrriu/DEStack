# Cleanup manifest — operator review required

No deletion is approved by this manifest. The public projection is insufficient
to restore the original experiment. No durable private backup has been verified.

| Scope | Preserve before cleanup | Disposition |
| --- | --- | --- |
| Original Loyalty root and 14 linked worktrees | Full private Git history, refs and objects, including the original Core projection and unmerged S20B.4R and S20B.5 branches. Capture checkout status, index, tracked changes and any relevant untracked content. | Hold. The primary checkout owns the shared Git database; handle it last. |
| S20B.5 dirty worktree | Both untracked trace outputs (`performance_trace/commands.csv`, `performance_trace/trace.json`), mixed-writer commit, original and recovered verification materials. | Hold separately from clean worktrees. A Git bundle alone omits both untracked files. |
| S20A.0–S21C research evidence | Original lineage and gates, criterion outputs and RED/GREEN logs, forecast and consumption records, publication attempt/retry and recovery receipts, raw trace artifacts for both writers, and minimal session/tool receipts for attribution. Include earlier referenced S19 preflight and shared-worktree investigation evidence. | Keep restricted in an operator-approved, access-controlled archive. Do not publish private transcripts or session databases. |
| Runtime qualification | Resolver and package provenance, wheel digests, PostgreSQL runtime pin, image provenance, and first/repeat qualification outputs. Confirm the pinned artifacts can still be obtained; arrange restricted retention if reacquisition fails. | Venvs, wheelhouse, containers, volumes and other regenerable data are excluded from this publication. |
| DEStack checkouts used for the experiments | Original base, relevant task refs, any detached commits and evidence held outside the worktrees; clean checkout status is not proof of remote reachability. | Do not remove DEStack worktrees as part of Loyalty cleanup. A separate review is required. |
| DEStack archive topic worktree | Reviewed archive commit and clean verification output, tree and size; verify the exact remote ref if later authorized to publish. | Keep this worktree through review. |

Before recommending removal, restore the private Git history into a separate
location and verify the original refs and trees. Restore the selected untracked
and raw evidence, verify the recorded hashes, and run the S21C offline
verifier against the restored evidence. Confirm the archived SQLite acceptance
still runs and the dbt runtime pins remain usable. Record what was restored,
where access is governed, and any retention exceptions; then obtain explicit
operator approval for the exact cleanup targets.
