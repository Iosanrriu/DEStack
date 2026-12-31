"""Disposable simulations for the observation oracle, never candidate baselines."""
from copy import deepcopy
from itertools import groupby
import json
from pathlib import Path
import sys


def accrual(fixture, variant):
    records = []

    def deliver(event):
        _, _, _, _, revision, points = event
        if type(revision) is not int or type(points) is not int or revision <= 0 or points < 0:
            return "invalid"
        records.append(tuple(event[1:]))
        return "recorded"

    def read():
        balances, quarantine = {}, []
        for key, group in groupby(sorted(records), key=lambda row: row[:2]):
            rows = list(group)
            high = max(row[3] for row in rows)
            accounts = {row[2] for row in rows}
            winners = [row for row in rows if row[3] == high]
            examined = winners if variant == "ignore_lower_conflict" else rows
            points_per_revision = {}
            for row in examined:
                points_per_revision.setdefault(row[3], set()).add(row[4])
            if len(accounts) > 1 or any(len(points) > 1 for points in points_per_revision.values()):
                quarantine.append(list(key))
                continue
            if variant == "last_delivery_wins":
                winners = [next(row for row in reversed(records) if row[:2] == key)]
            if variant != "count_duplicate":
                winners = winners[:1]
            for _, _, account, _, points in winners:
                balances[account] = balances.get(account, 0) + points
        return {"balances": balances, "quarantine": quarantine}

    empty = read()
    for event in fixture["initial"]:
        deliver(event)
    reconciled = read()
    invalid = [deliver(event) for event in fixture["invalid"]]
    all_events = fixture["initial"] + fixture["conflicts"]
    permutations = (all_events, all_events[::-1], all_events[2:] + all_events[:2],
                    all_events[::2] + all_events[1::2])
    arrivals = []
    for events in permutations:
        records.clear()
        for event in events:
            deliver(event)
        arrivals.append(read())
    # Copy only the committed facts across the simulated process boundary.
    records = records.copy()
    before = read()
    replay = ["recorded", "recorded"] if variant == "lost_retry" else [
        deliver(fixture["interrupted"]) for _ in range(2)
    ]
    if variant == "string_points":
        reconciled["balances"]["A"] = str(reconciled["balances"]["A"])
    return {"empty": [empty], "reconciled": [reconciled], "arrival_invariant": arrivals,
            "invalid": [invalid], "interrupted_and_replayed": [[before, replay, read()]]}


def redemption(fixture, variant):
    balances = {account: amount for _, account, amount in fixture["seeds"]}
    requests = {}

    def state():
        return deepcopy({"balances": balances, "requests": requests})

    def redeem(command):
        _, key, account, amount = command
        if type(amount) is not int or amount <= 0 or account not in balances:
            return "invalid"
        if key in requests:
            existing = requests[key]
            return existing[2] if existing[:2] == [account, amount] else "conflict"
        outcome = "insufficient"
        if amount <= balances[account]:
            balances[account] -= amount
            outcome = "approved"
        requests[key] = [account, amount, outcome]
        return outcome

    race = fixture["race"]
    outcomes = [redeem(command) for command in (race[::-1] if variant == "alternate" else race)]
    if variant == "alternate":
        outcomes.reverse()
    raced = [outcomes, state()]
    if variant == "double_approve":
        raced = deepcopy(raced)
        raced[1]["requests"]["r2"][2] = "approved"
        raced[1]["balances"]["A"] = -4
    retries = [redeem(command) for command in race]
    if variant == "unstable_retry":
        retries[0] = retries[1]
    rejected = [redeem(command) for command in fixture["invalid"] + [fixture["conflict"], fixture["empty"]]]
    aborted = ["aborted", state()]
    if variant == "abort_leaks":
        aborted[1]["balances"]["A"] = 0
    after_abort = redeem(fixture["abort"])
    # Drop the response after the state change, then replay the same ID.
    redeem(fixture["commit"])
    after_commit = redeem(fixture["commit"])
    committed = [after_abort, after_commit, state()]
    if variant == "repeat_debit":
        committed[2]["balances"]["B"] -= fixture["commit"][3]
    return {"race": [raced], "retry_stable": [retries], "invalid_and_conflict": [rejected],
            "abort": [aborted], "commit_ack_lost": [committed]}


def publication(fixture, variant):
    local, remote, pending = 0, 0, None
    payloads, staged, publications = {}, {}, []

    def stage(command):
        nonlocal pending
        _, epoch, predecessor, rows = command
        if not rows or any(type(points) is not int or points < 0 for points in rows.values()):
            return "invalid"
        if epoch in payloads:
            return "staged" if payloads[epoch] == (predecessor, rows) else "conflict"
        if pending is not None or local != predecessor or epoch != predecessor + 1:
            return "stale"
        payloads[epoch] = (predecessor, rows)
        pending = epoch
        return "staged"

    def observe():
        rows = {account: points for (epoch, account), points in staged.items() if epoch == remote}
        return [{"head": local, "pending": pending}, {"head": remote, "rows": rows},
                [list(key) for key in sorted(staged)], publications.copy()]

    def resume(epoch, fault=None):
        nonlocal local, remote, pending
        if epoch <= local:
            return "done"
        predecessor, rows = payloads[epoch]
        for account in sorted(rows, reverse=variant == "alternate" and fault != "first_ack"):
            staged.setdefault((epoch, account), rows[account])
            if fault == "first_ack":
                return
        if fault == "drop_before":
            return
        if remote == predecessor:
            remote = epoch
            publications.append(epoch)
        if fault == "commit_ack":
            return
        local, pending = epoch, None
        return "done"

    identity = [stage(fixture[key]) for key in ("invalid", "first", "stale", "conflict")]
    if variant == "replace_payload":
        identity[-1] = "staged"
    resume(1, "first_ack")
    partial = observe()
    if variant == "mixed_visibility":
        partial[1]["rows"]["A"] = staged[1, "A"]
    resume(1, "drop_before")
    dropped = observe()
    if variant == "premature_completion":
        dropped[0] = {"head": 1, "pending": None}
    resume(1, "commit_ack")
    lost = observe()
    if variant == "ack_is_completion":
        lost[1] = {"head": 0, "rows": {}}
        lost[3] = []
    recovered = [resume(1), resume(1), stage(fixture["first"]), *observe()]
    if variant == "duplicate_publish":
        recovered[-1].append(1)
    next_epoch = [stage(fixture["second"]), resume(2), *observe()]
    return {"identity": [identity], "partial_hidden": [partial], "commit_not_applied": [dropped],
            "commit_ack_lost": [lost], "recovered": [recovered], "next_epoch": [next_epoch]}


def label(tiers, variant):
    def lookup(tier):
        if variant == "alternate":
            if tier == "base":
                return "Base"
            if tier == "plus":
                return "Plus"
            return "Member"
        if variant == "normalize_unknown":
            tier = tier.strip().lower()
        return {"base": "Base", "plus": "Plus"}.get(tier, "Member")

    effects = ["filesystem write"] if variant == "unneeded_io" else []
    return {"label_values": [[lookup(tier) for tier in tiers]], "no_effects": [effects]}


if __name__ == "__main__":
    case, variant = sys.argv[1:]
    fixture = json.loads(Path(__file__).with_name("fixtures.json").read_text(encoding="utf-8"))
    controls = {"accrual": accrual, "redemption": redemption, "publication": publication, "label": label}
    if case == "accrual" and variant == "alternate":
        fixture[case]["initial"].reverse()
    print(json.dumps(controls[case](fixture[case], variant), sort_keys=True))
