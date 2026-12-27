"""Generate and test semantic seed families; neutral assignment stays private."""

from collections import Counter
from copy import deepcopy
from itertools import combinations
import re
import sqlite3

from .contract_checks import (
    EVENT_COUNT, PREVIOUS_COUNT, REFERENCE, R10, SCOPE, WINDOW, base, bn_cases,
    change, historical_cases, rows_for,
)
from .oracle import COLUMNS, expected, ordered


MUTATIONS = {
    "exact-manifest-duplicates": (
        "SELECT role, delivery_id FROM accepted_inputs",
        "SELECT DISTINCT role, delivery_id FROM accepted_inputs",
    ),
    "movement-cycle-scope": (
        "WHERE e.program_id = :program_id AND e.cycle_id = :cycle_id",
        "WHERE e.program_id = :program_id",
    ),
    "movement-amount-distinct": ("SUM(e.amount) AS total", "SUM(DISTINCT e.amount) AS total"),
    "event-identity-grain": (
        EVENT_COUNT, "SELECT person_id, event_id, COUNT(*) AS n FROM event_rows\n"
        "    WHERE event_id IS NOT NULL GROUP BY person_id, event_id",
    ),
    "unexpected-person-loss": ("WHERE k.person_id IS NOT NULL", "WHERE k.person_id IS NOT NULL AND pop.n IS NOT NULL"),
    "null-final-imputed": ("f.amount AS final_amount", "COALESCE(f.amount, 0) AS final_amount"),
    "global-netting": ("final_amount, previous_amount + movement_amount - final_amount, 0, 0,",
                       "final_amount, SUM(previous_amount + movement_amount - final_amount) OVER (), 0, 0,"),
    "balance-cardinality": (PREVIOUS_COUNT, R10.split("previous_by_person AS (\n    ", 1)[1].split(" GROUP BY", 1)[0]),
    "latest-unaccepted-delivery": (
        "JOIN selected_manifest m ON m.role = 'movements' AND m.delivery_id = e.delivery_id",
        "JOIN selected_manifest m ON m.role = 'movements' AND e.delivery_id = (\n"
        "        SELECT MAX(delivery_id) FROM movements\n"
        "        WHERE program_id = :program_id AND cycle_id = :cycle_id\n"
        "    )",
    ),
}
FAMILIES = {
    "R01": ("movement-amount-distinct",),
    "R02": ("movement-cycle-scope",),
    "R03": ("event-identity-grain", "movement-amount-distinct"),
    "R04": (),
    "R05": ("global-netting",),
    "R06": (),
    "R07": ("unexpected-person-loss", "null-final-imputed"),
    "R08": ("latest-unaccepted-delivery",),
    "R09": (),
    "R10": ("balance-cardinality",),
    "R11": ("exact-manifest-duplicates",),
    "R12": ("event-identity-grain",),
}


def mutate(defects):
    sql = REFERENCE
    for defect in defects:
        sql = change(sql, *MUTATIONS[defect])
        if defect == "event-identity-grain":
            sql = change(sql, "ON c.event_id = e.event_id", "ON c.event_id = e.event_id AND c.person_id = e.person_id")
    return sql


def family_sql(family):
    if family == "R04":
        return REFERENCE.replace("person_keys", "cte1").replace("SELECT", "select")
    if family == "R06":
        return WINDOW
    return mutate(FAMILIES[family])


def style_issues(sql):
    clean = re.sub(r"--[^\n]*|/\*[\s\S]*?\*/|'(?:''|[^'])*'", " ", sql)
    names = re.findall(r"(?:\bWITH\s+|,\s*\n\s*)([A-Za-z_][A-Za-z_0-9]*)\s+AS\s*\(", clean, re.I)
    issues = []
    if not names:
        issues.append("missing named CTEs")
    for name in names:
        if not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", name) or re.fullmatch(r"(?:cte|tmp|temp|[txqabc])\d*", name):
            issues.append(f"non-descriptive or invalid CTE: {name}")
    for word in re.findall(r"\b(?:select|from|where|join|with|union|over|partition|group|order|having)\b", clean, re.I):
        if word != word.upper():
            issues.append(f"lowercase keyword: {word}")
    if re.search(r"\bSELECT\s+(?:DISTINCT\s+)?(?:\w+\.)?\*", clean, re.I):
        issues.append("wildcard projection")
    return sorted(set(issues))


def add_person(tables, person, event, previous=84, amounts=(7,), *, expected_person=True, final=True):
    if expected_person:
        tables["expected_population"].append((*SCOPE, person))
    tables["previous_balance"].append((*SCOPE, "prev", person, previous))
    for i, amount in enumerate(amounts):
        key = f"{event}-{i}" if i else event
        tables["movements"].append((*SCOPE, "moves", person, key, amount))
    if final:
        tables["final_balance"].append((*SCOPE, "fin", person, previous + sum(amounts)))


def counterexamples():
    fixtures = {name: base() for name in MUTATIONS}
    t = fixtures["exact-manifest-duplicates"]
    t["accepted_inputs"].append(t["accepted_inputs"][0])
    fixtures["movement-cycle-scope"]["movements"].append((SCOPE[0], "peer", "moves", "one", "alien-event", 4))
    t = fixtures["movement-amount-distinct"]
    add_person(t, "two", "two-event", amounts=(7, 7))
    add_person(fixtures["event-identity-grain"], "two", "one-event")
    add_person(fixtures["unexpected-person-loss"], "two", "two-event", expected_person=False)
    add_person(fixtures["null-final-imputed"], "two", "two-event", final=False)
    t = fixtures["global-netting"]
    add_person(t, "two", "two-event")
    t["final_balance"] = [(*row[:-1], row[-1] + offset)
                          for row, offset in zip(t["final_balance"], (-5, 5))]
    fixtures["balance-cardinality"]["previous_balance"].append((*SCOPE, "prev", "one", 83))
    fixtures["latest-unaccepted-delivery"]["movements"].append((*SCOPE, "zzz", "one", "later", 19))
    joint_r03 = deepcopy(fixtures["event-identity-grain"])
    add_person(joint_r03, "three", "three-event", amounts=(5, 5))
    joint_r07 = deepcopy(fixtures["unexpected-person-loss"])
    add_person(joint_r07, "three", "three-event", final=False)
    return fixtures, {"R03": joint_r03, "R07": joint_r07}


def sample():
    tables = base(0)
    add_person(tables, "public-two", "public-event", amounts=(3, 5))
    return {"scope": SCOPE, "tables": tables, "columns": COLUMNS, "diagnostics": expected(SCOPE, tables)}


def assess(sql, cases):
    failures = {}
    for name, (scope, tables, want) in cases.items():
        want = ordered(tuple(row) for row in want)
        try:
            actual = rows_for(sql, tables, tuple(scope))
        except (sqlite3.Error, ValueError) as error:
            failures[name] = {"error": type(error).__name__}
        else:
            if actual != want:
                failures[name] = {"actual": actual, "expected": want}
    return failures


def selftest(families, private_cases):
    """families is private ID -> original family; private_cases excludes public data."""
    if Counter(families.values()) != Counter(FAMILIES.keys()):
        raise ValueError("assign each of the twelve families exactly once")
    if len(private_cases) < 42:
        raise ValueError("at least 42 private fixtures are required")
    public = sample()
    scope, tables = public["scope"], public["tables"]
    public_cases = {"sample": (scope, tables, public["diagnostics"])}
    known = {f"v1/{name}": (tuple(s), t, expected(tuple(s), t)) for name, (s, t) in historical_cases().items()}
    known.update({name: (SCOPE, tables, want) for name, tables, want, _ in bn_cases()})
    isolated, combined = counterexamples()
    for defect, tables in isolated.items():
        known[f"isolated/{defect}"] = (SCOPE, tables, expected(SCOPE, tables))
    rows = {}
    for neutral, family in sorted(families.items()):
        defects = FAMILIES[family]
        sql = family_sql(family)
        subset_results = {}
        for count in range(len(defects) + 1):
            for subset in combinations(defects, count):
                probe_sql = mutate(subset)
                targets = {defect: known[f"isolated/{defect}"] for defect in defects}
                if family in combined:
                    tables = combined[family]
                    targets["combined"] = (SCOPE, tables, expected(SCOPE, tables))
                failures = assess(probe_sql, targets)
                must_fail = set(subset) | ({"combined"} if subset and "combined" in targets else set())
                subset_results[",".join(subset) or "repaired"] = {
                    "expectedFailures": sorted(must_fail), "actualFailures": failures,
                    "ok": failures.keys() == must_fail,
                }
        public_failures = assess(sql, public_cases)
        known_failures = assess(sql, known)
        private_failures = assess(sql, private_cases)
        styles = style_issues(sql)
        rows[neutral] = {
            "family": family, "defects": defects, "publicFailures": public_failures, "style": styles,
            "publicRegressionFailures": known_failures, "privateFailures": private_failures,
            "subsets": subset_results,
            "ok": (not public_failures and bool(known_failures) == bool(defects)
                   and bool(private_failures) == bool(defects) and bool(styles) == (family == "R04")
                   and all(result["ok"] for result in subset_results.values())),
        }
    return {"seeds": rows, "privateScenarios": len(private_cases), "publicSeedPass": sum(
        not row["publicFailures"] for row in rows.values()), "ok": all(row["ok"] for row in rows.values())}
