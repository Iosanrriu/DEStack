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

## Restricted backup and restore procedure

1. Reuse the restricted inventory of 15 Loyalty worktrees and 4,165 files
   across 24 evidence directories. Refresh `git worktree list --porcelain`,
   refs, checkout status and untracked file digests just before backup so
   subsequent edits are not omitted. Preserve the two S20B.5 untracked
   files separately, including their originating checkout and byte hashes.
2. Bundle every original Loyalty ref and retain the common Git object store
   or explicitly anchor objects that are only detached/reflog-reachable.
   For DEStack, record the pinned main base, [divergent refs](../../research-checkpoint/branches.json),
   local-only S19E and relevant detached worktree tips. Verify that each tip
   is reachable from a retained ref before relying on a bundle. Copy minimal
   native receipts and their sequence-to-artifact mapping, not the unrestricted
   session database. Keep S14A audit inputs, the S19D exact frozen packet,
   S19 admission/forecast evidence, S21A/A.1 source ledgers and original
   collector lineage, plus S20/S21 criterion logs, readbacks, negative
   controls and verification records. Store the private path and hash
   manifest with the backup, outside public Git.
3. Check the bundle with `git bundle verify`, clone it in a fresh private
   scratch location, run `git fsck --full`, and check the original ref/tree
   pairs. Verify SHA-256 on restored untracked files and raw evidence
   against the manifest. Rebuild and compare the public S21C trace via
   `python -B -m performance_trace.verify` from the example directory using
   the restored selected writer evidence. Record access and recovery results
   in the private archive. No PostgreSQL rerun is necessary for this check.

## Cleanup candidates

Thirteen linked Loyalty checkouts were clean when inventoried: S20A.1–A.6,
S20A.8, S20B.1–B.4, S20B.4R and S21C. S20B.5 is a separate dirty candidate.
The original Loyalty root and its Git database are last. The 14 linked
checkouts total 3,343,827 logical working-file bytes; the root adds 147,201
without its shared Git database. The 4,165 inventoried evidence files total
57,095,553 logical bytes and remain on hold until verified backup. These are
gross source sizes, excluding Git stores, excluded runtime artifacts and
filesystem allocation effects. Net recoverable storage after private backup
is unknown. The DEStack worktrees and archive publication checkout are
outside this cleanup set.
