"""Versioned synthetic fixture cases. No production identifiers or timings."""

from copy import deepcopy
from random import Random

SCOPE = ("P1", "C1")
SEED = 210126
ROLES = {"previous": "previous_balance", "movements": "movements", "final": "final_balance"}
DELIVERIES = ("old", "events", "new")


def base(scope=SCOPE, people=("A", "B", "C")):
    a, b, c = people
    return {
        "accepted_inputs": [(*scope, role, delivery) for role, delivery in zip(ROLES, DELIVERIES)],
        "expected_population": [(*scope, person) for person in people],
        "previous_balance": [(*scope, "old", a, 100), (*scope, "old", b, 200), (*scope, "old", c, 0)],
        "movements": [(*scope, "events", a, "e1", 20), (*scope, "events", a, "e2", -5),
                      (*scope, "events", a, "e3", 20), (*scope, "events", b, "e4", 10),
                      (*scope, "events", c, "e5", 0)],
        "final_balance": [(*scope, "new", a, 135), (*scope, "new", b, 210), (*scope, "new", c, 0)],
    }


def cases():
    mixed = base()
    for other in (base(("P1", "C2")), base(("P2", "C1"))):
        for table, rows in other.items():
            mixed[table].extend(rows)
    for table, delivery in (("previous_balance", "old-2"), ("movements", "events-2"), ("final_balance", "new-2"),
                            ("previous_balance", "old-3"), ("movements", "events-3"), ("final_balance", "new-3")):
        row = mixed[table][0]
        mixed[table].append((*row[:2], delivery, *row[3:-1], 999))

    irregular = base()
    irregular["final_balance"].pop(0)
    irregular["previous_balance"].extend([(*SCOPE, "old", "X", 10), (*SCOPE, "old", None, 10)])
    irregular["movements"][3] = (*SCOPE, "events", "B", "e4", None)
    irregular["movements"].append((*SCOPE, "events", "X", None, 0))
    irregular["expected_population"].append((*SCOPE, "B"))

    cancelled = base()
    cancelled["final_balance"][:2] = [(*SCOPE, "new", "A", 125), (*SCOPE, "new", "B", 220)]

    duplicate = base()
    duplicate["previous_balance"].append(duplicate["previous_balance"][0])
    duplicate["movements"].extend([duplicate["movements"][1], (*SCOPE, "events", "B", "e1", 20)])

    missing, ambiguous = base(), base()
    missing["accepted_inputs"].pop()
    ambiguous["accepted_inputs"].append((*SCOPE, "final", "new-2"))

    random = Random(SEED)
    keys = [f"U{random.randrange(10000, 100000)}-{i}" for i in range(3)]
    unseen = base(("P8", "C7"), keys)
    reordered = deepcopy(unseen)
    for rows in reordered.values():
        random.shuffle(rows)
    reordered["movements"].append(("P8", "C7", "not-selected", keys[0], "e1", 1000))

    return {
        "Q01": (SCOPE, base()), "Q02": (SCOPE, mixed), "Q03": (SCOPE, irregular),
        "Q04": (SCOPE, cancelled), "Q05": (SCOPE, duplicate),
        "Q06-missing": (SCOPE, missing), "Q06-ambiguous": (SCOPE, ambiguous),
        "Q07": (("P8", "C7"), unseen), "Q07-reordered": (("P8", "C7"), reordered),
        "Q08": (SCOPE, cancelled),
    }
