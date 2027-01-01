# Managed worktree admission

The restricted native adapter's `Boundary.open` requires a Git worktree and
a stable coordinator-supplied `assignment` by default. Use the same assignment
ID when delivering the same job to another campaign. A run lane, accounting
reservation and native session ID are separate identities. The launcher uses
the preallocated native session ID as the writer ID; it commits the write grant
before making the first native session-management request. A duplicate
assignment is denied even if the second run chooses a different worktree in
the same repository. Independent worktrees with different assignments can
operate in parallel.

Provision once with `Admission().provision(worktree)`, from a trusted
coordinator, before using managed launch. Git resolves the registered root,
its private Git directory and the repository common Git directory. The common
directory holds one SQLite authority for all linked worktrees and independent
run ledgers in that repository. The private Git directory identifies the
checkout independently of path spelling. Keep Git administrative storage,
the SQLite authority, run ledgers and the management credential writable only
by the coordinator. Use a local filesystem with SQLite locking. Do not remove,
recreate or replace these records or unregister and recreate occupied worktrees
as a recovery procedure. A missing or unreadable authority blocks new launches.

SQLite serializes claims and keeps admission and denial receipts. It commits
before entering the launcher, so a lost native acknowledgement leaves an
uncertain grant. Restart does not turn it into a new grant; do not retry the
assignment. A transfer of a confirmed launch requires the same assignment,
the current writer ID, a fresh writer ID and a trusted `verify_stopped`
adapter that returns an independent reference to permanent stop or access
revocation. The coordinator can supply that adapter to `Admission`. The
default adapter grants no transfers. Timeout, archive, interruption or an idle
response alone are insufficient. Unacknowledged launches remain blocked for
operator reconciliation. Transfer does not replay the original job; the new
session is empty. Native dispatch checks for a current managed grant and
retains the existing campaign accounting and context checks.

`Admission.review(worktree, artifact)` is a coordinator-side read of existing
artifact bytes; it starts no session and acquires no grant. The explicit
non-Git `scratch` mode is for the original isolated lifecycle fixture. It
preserves budget, model-pin, rotation and containment regression coverage and
cannot target a Git worktree. For managed worktrees, use an explicit transfer
instead of treating ordinary native rotation or archive as a release.

## Enforcement levels

- **Managed launch:** the restricted interface denies another writable native
  session before contacting the native management API. Independent campaigns
  share the repository authority, not their budgets.
- **Native filesystem:** the offline fixture still runs in its existing Linux
  compartment with a single writable artifact. The grant controls session
  creation and new managed sends; it does not install per-session filesystem
  permissions, cancel already-started operations, or revoke a native process.
  No filesystem enforcement is claimed for an independently running contender.
- **Unmanaged:** a caller with native management credentials, an ordinary
  OpenCode process, or any host process allowed to write the worktree is
  outside this boundary. Separate repositories have separate authorities.

## Reproduction

```powershell
python -B -m unittest discover -s tests -p test_worktree_admission.py -v
powershell.exe -NoProfile -File distribution/opencode/native_containment/run.ps1 `
  -Binary <pinned-linux-opencode> -Wheelhouse <local-contract-wheels>
```

The local tests use disposable Git worktrees and independent run databases.
The native check uses the pinned network-isolated runtime, verifies the first
writer's exact delivery, checks native inventory, and reopens the authority to
read the competing campaigns' denials. The transport is scripted; no provider
inference is used.
