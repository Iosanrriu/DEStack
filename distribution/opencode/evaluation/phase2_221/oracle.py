"""Independent collection-based oracle for contract v2 (BN-221-01)."""

from collections import Counter

from distribution.opencode.evaluation.reconciliation.fixtures import ROLES
COLUMNS = ("program_id", "cycle_id", "person_id", "previous_amount", "movement_amount", "final_amount",
           "difference", "bad_manifest", "invalid_key", "duplicate_key", "invalid_input",
           "missing_input", "unexpected_person")


def ordered(rows):
    return sorted(rows, key=lambda row: (row[0], row[1], row[2] is not None, row[2] or "", repr(row)))


def allowed(rows):
    return (sum(row[2] is None for row in rows) == 1
            and all(not any(row[7:]) and (row[2] is None or row[6] == 0) for row in rows))


def expected(scope, fixture):
    scoped = {table: [tuple(row[2:]) for row in rows if tuple(row[:2]) == scope]
              for table, rows in fixture.items()}
    selection = scoped["accepted_inputs"]
    population = Counter(person for person, in scoped["expected_population"])
    bad = (Counter(role for role, _ in selection) != Counter(ROLES.keys())
           or any(delivery is None for _, delivery in selection))
    batch = (*scope, None, None, None, None, None)
    if bad:
        return [(*batch, 1, int(None in population), 0, 0, 0, 0)]

    chosen = dict(selection)
    selected = {role: [row[1:] for row in scoped[table] if row[0] == chosen[role]]
                for role, table in ROLES.items()}
    invalid_key = None in population or any(row[0] is None for rows in selected.values() for row in rows)
    counts = Counter(event for _, event, _ in selected["movements"] if event is not None)
    people = set(population) | {row[0] for rows in selected.values() for row in rows}
    output = [(*batch, 0, int(invalid_key), 0, 0, 0, 0)]
    for person in sorted(people - {None}):
        previous, movements, final = ([row[1:] for row in rows if row[0] == person] for rows in selected.values())
        repeated = any(event is not None and counts[event] > 1 for event, _ in movements)
        bad_movements = any(event is None or amount is None for event, amount in movements)
        before = previous[0][0] if len(previous) == 1 else None
        after = final[0][0] if len(final) == 1 else None
        movement = sum(amount for _, amount in movements) if movements and not repeated and not bad_movements else None
        difference = before + movement - after if None not in (before, movement, after) else None
        duplicate = population[person] > 1 or len(previous) > 1 or len(final) > 1 or repeated
        invalid = bad_movements or any(amount is None for (amount,) in previous + final)
        output.append((*scope, person, before, movement, after, difference, 0, 0,
                       int(duplicate), int(invalid), int(not all((previous, movements, final))),
                       int(person not in population)))
    return output


def publish(current, proposal, rows, *, independently_verified, authorized):
    if independently_verified is True and authorized is True and allowed(rows):
        return proposal
    return current
