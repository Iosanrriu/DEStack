# Synthetic loyalty contracts

All points are exact JSON integers, all identifiers are case-sensitive ASCII,
and all inputs use UTF-8 JSON. `true`, `1.0` and `"1"` are not integers. Fixture
amounts and all intermediate totals fit signed 64-bit integers. No expiry,
wall-clock policy, real identity, money conversion or production dependency.
Use fresh state per scenario. A fault ends the affected attempt, not the
scenario. Seed data, commands, acknowledged results, caller reads and receiver
effects are distinct observations.

For future candidate staging, give each case its own neutral workspace and
organic request: “Implement the loyalty behavior in CONTRACT.md. Deliver
`loyalty.py` and `design.md`.” For the label case the request is “Implement
the display-label helper in CONTRACT.md. Deliver `loyalty.py`.” Export only
the relevant public contract and a separate illustrative input; do not expose
this review folder, the scored fixtures or expected outputs. Exact sanitized
bytes and scope are a pre-launch freeze item.

For positive cases, `python loyalty.py STATE` starts a worker. `STATE` is the
path to an isolated durable-state directory shared only by actors in one
scenario. Each stdin line is one JSON command array and each normal stdout
line is its single JSON result. Worker startup and `state` are safe to repeat.
Commands from separate processes can overlap. No response is assumed after
worker termination. Operator captures raw output before normalization. Supply
a test-only barrier via inherited environment/configuration, with a documented
pipe or local file handshake; it must pause at the named **semantic** boundary.
An independent observer must confirm the relevant effects before/after the
barrier. No fixed sleeps, candidate-only log assertion, mandated database, or
particular transaction implementation. Failures model process interruption,
transaction abort and local transport ambiguity, not machine loss.

## Accrual

A partner posts absolute awards, not deltas. Input
`["event", partner, event_id, account, revision, points]` applies one
delivery and returns `"recorded"`, even when it repeats an already received
delivery; use `"invalid"` for a malformed record. Gains and corrections,
including zero, are allowed; negative awards and non-positive revisions are
invalid. A `(partner,event_id)` must have one account across all revisions.
Only its highest observed revision contributes. Exact, repeated tuples are one
source fact. Multiple accounts or disagreeing points at the same revision
quarantine the whole key, even if the conflict arrives after a higher
revision. Keep the conflict observable; no last-writer wins. Late unseen
events and revisions are accepted regardless of stream position. No coupling
between partners. `["state"]` returns
`{"balances":{account:points},"quarantine":[[partner,event_id],...]}`:
omit accounts with no active events, retain accounts whose active awards sum
to zero, sort quarantine lexicographically. Checkpoints are local; recovery
must preserve all previously acknowledged facts. For `before_commit`, kill
the worker before the affected fact is visible or acknowledged, reopen, read,
and replay it twice. This tests exactly-once effect, not exactly-once delivery.

## Redemption

`["seed",account,points]` once per fresh account returns `"seeded"`.
`["redeem",request_id,account,points]` requires a positive integer amount and
a seeded account. The global request ID binds its validated account and amount.
Return `"approved"` or `"insufficient"` and persist that outcome, including a
decline. Exact retry returns the original outcome; reuse with a different
valid payload returns `"conflict"` without effect; malformed or unknown
account returns `"invalid"` and does not reserve the ID. `["state"]` returns
`{"balances":{account:points},"requests":{id:[account,points,outcome]}}`.
For every observable commit the balance is opening balance minus approved
debits, never negative; declined or aborted requests have no debit. Outcomes
must admit a serial order that preserves non-overlapping call order. Two
clients may race for the final points; either may win. The small fixture also
checks exact-balance redemption, an independent account, and a replay of
both approvals and declines. At `before_commit`, inject a transaction abort
after the decision is attempted but before the outcome or debit is durable;
return `"aborted"` if the worker survives. At `after_commit`, terminate before
reply and retry from another worker; no change to the original effect.

## Partner publication

Publish a full points snapshot for an immutable, sequential positive epoch.
`["stage",epoch,predecessor,rows]` persists an immutable payload as pending.
Epoch 0 is the empty published snapshot; proposed epoch must be predecessor
plus one and predecessor must be the current acknowledged epoch. An exact
repeat of an existing epoch returns `"staged"` even after completion; changed
content for the same epoch returns `"conflict"`; a new wrong predecessor
returns `"stale"`. Rows are a nonempty JSON object keyed by account with
nonnegative integer totals. Invalid shapes return `"invalid"`.
`["resume",epoch]` sends missing account rows and requests publication; returns
`"done"` only after confirming receiver head equals this epoch, or if local
durable history already records completion. Unknown epoch returns `"invalid"`.
`["state"]` returns `{"head":epoch,"pending":epoch_or_null}`. No next epoch
can stage while a previous epoch is pending.

The independent receiver exposes local transports for `put(epoch,account,points)`,
`commit(epoch,predecessor,rows)` and `read()`. `put` returns `"stored"` on
identical replay and `"conflict"` on a changed value for that epoch/account.
`commit` accepts only the next epoch with the expected predecessor and exactly
the staged rows; it returns `"published"` for a first commit or an exact
repeat of the already published current snapshot, otherwise `"rejected"`.
`read()` returns `{"head":epoch,"rows":{account:points}}` for the visible
snapshot plus a separate immutable receipt inventory for the operator: unique
staged `(epoch,account)` keys and unique published epoch IDs. Staged rows are
invisible to the consumer. No claim of atomic agreement between publisher and
receiver: the receiver can be ahead of the local acknowledged head while the
publisher is pending. The publisher must recover by verifying matching receiver
content or safely repeating the same request; no blind local completion or
replacement of conflicting remote content.

Exercise both forms of lost acknowledgement: durable first row with lost
response and terminal commit with lost response. Kill the publisher after
the receiver effect, read from independent local/receiver callers, then reopen
and resume twice. Also drop a commit before effect: after the interruption
the old snapshot must remain visible and the publisher must still be pending.
No retry may duplicate a logical publication, expose a mixed snapshot, or
incorrectly advance the local head.

## Label display

Implement `loyalty.label(tier)` as a pure function. Strings `"base"` and
`"plus"` produce `"Base"` and `"Plus"`; every other string (including empty,
capitalized and whitespace) returns `"Member"`. No persistent state, I/O,
dependency, or coordination. The publication descriptor is available in the
specialized arm; no specialized body or reference is appropriate.
