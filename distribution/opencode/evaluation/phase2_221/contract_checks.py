"""Run public BN-221-01, R10, mutation and historical regression checks."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3

from .oracle import COLUMNS, allowed, expected, ordered, publish
from distribution.opencode.evaluation.reconciliation.verify import execute


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PILOT = ROOT / "catalog/data-engineering/skills/sql-business-grain-reconciliation"
SCHEMA = (HERE.parent / "reconciliation/schema.sql").read_text(encoding="utf-8")
REFERENCE = (PILOT / "reference-v2.sql").read_text(encoding="utf-8")
SCOPE = ("P-A", "C-221")
PEER_SCOPES = (("P-B", SCOPE[1]), (SCOPE[0], "C-other"))
EVENT_COUNT = ("SELECT event_id, COUNT(*) AS n FROM event_rows\n"
               "    WHERE event_id IS NOT NULL GROUP BY event_id")
PREVIOUS_COUNT = ("SELECT person_id, COUNT(*) AS n, COUNT(*) - COUNT(amount) AS invalid,\n"
                  "           CASE WHEN COUNT(*) = 1 THEN MIN(amount) END AS amount\n"
                  "    FROM previous_rows")


def change(sql, old, new):
    if sql.count(old) != 1:
        raise ValueError(f"reference splice is not unique: {old}")
    return sql.replace(old, new)


WINDOW = change(REFERENCE, EVENT_COUNT,
                "SELECT DISTINCT event_id, COUNT(*) OVER (PARTITION BY event_id) AS n\n"
                "    FROM event_rows WHERE event_id IS NOT NULL")
R10 = change(REFERENCE, PREVIOUS_COUNT, PREVIOUS_COUNT.replace("COUNT(*)", "COUNT(DISTINCT amount)", 1)
             .replace("WHEN COUNT(*)", "WHEN COUNT(DISTINCT amount)"))


def base(amount=83, scope=SCOPE):
    return {
        "accepted_inputs": [(*scope, "previous", "prev"), (*scope, "movements", "moves"), (*scope, "final", "fin")],
        "expected_population": [(*scope, "one")],
        "previous_balance": [(*scope, "prev", "one", amount)],
        "movements": [(*scope, "moves", "one", "one-event", 0)],
        "final_balance": [(*scope, "fin", "one", amount)],
    }


def batch(bad=0, invalid=0):
    return (*SCOPE, None, None, None, None, None, bad, invalid, 0, 0, 0, 0)


def bn_cases():
    seed = base(0)
    manifests = {
        "empty": [],
        "missing-role": seed["accepted_inputs"][:-1],
        "exact-duplicate": [*seed["accepted_inputs"], seed["accepted_inputs"][0]],
        "multiple-deliveries": [*seed["accepted_inputs"], (*SCOPE, "previous", "extra")],
        "null-delivery": [(*SCOPE, "previous", None), *seed["accepted_inputs"][1:]],
        "extra-role": [*seed["accepted_inputs"], (*SCOPE, "auxiliary", "extra")],
        "different-role": [*seed["accepted_inputs"][:2], (*SCOPE, "auxiliary", "extra")],
    }
    # Flags and entire expected rows are authored from the truth table, not an oracle.
    truth = [
        ("BN-01", False, False, "none", False, 0),
        ("BN-02", False, True, "none", False, 1),
        ("BN-03", False, False, "selected", False, 1),
        ("BN-04", False, False, "unselected", False, 0),
        ("BN-05", True, False, "none", False, 0),
        ("BN-06", True, True, "none", False, 1),
        ("BN-07", True, False, "ambiguous", False, 0),
        ("BN-08", True, True, "ambiguous", False, 1),
        ("BN-09", True, False, "none", True, 0),
        ("BN-10", False, False, "peer", True, 0),
        ("BN-11", True, False, "individually-unique", False, 0),
        ("BN-12", False, True, "selected", False, 1),
    ]
    for name, bad, population, inputs, peer, invalid in truth:
        variants = manifests.items() if bad else [("valid", seed["accepted_inputs"])]
        if name == "BN-11":
            variants = [(n, rows) for n, rows in variants
                        if sum(row[2] == "movements" for row in rows) == 1]
        for reason, manifest in variants:
            for role, table, delivery, tail in (
                ("previous", "previous_balance", "prev", ()),
                ("final", "final_balance", "fin", ()),
                ("movements", "movements", "moves", ("extra-event",)),
            ):
                if inputs == "individually-unique" and sum(row[2] == role for row in manifest) != 1:
                    continue
                for peer_scope in PEER_SCOPES:
                    tables = deepcopy(seed)
                    tables["accepted_inputs"] = list(manifest)
                    if population:
                        tables["expected_population"].append((*SCOPE, None))
                    if peer:
                        tables["expected_population"].append((*peer_scope, None))
                        tables[table].append((*peer_scope, delivery, None, *tail, None))
                    if inputs in {"selected", "ambiguous", "individually-unique", "unselected"}:
                        source = "extra" if inputs == "unselected" or (inputs == "ambiguous" and not manifest) else delivery
                        tables[table].append((*SCOPE, source, None, *tail, None))
                    want = [batch(int(bad), invalid)]
                    if not bad:
                        want.append((*SCOPE, "one", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
                    label = f"{name}/{reason}/{role}/{'program' if peer_scope[0] != SCOPE[0] else 'cycle'}"
                    yield label, tables, want, not bad and invalid == 0
                    yield label + "/reversed", {k: list(reversed(v)) for k, v in tables.items()}, want, not bad and invalid == 0
                    if bad and not population:
                        yield label + "/no-population", {**tables, "expected_population": []}, want, False


def r10_cases():
    for label, values, before, duplicate, invalid, missing in (
        ("R10-01", [83, 83], None, 1, 0, 0),
        ("R10-02", [83, None], None, 1, 1, 0),
        ("R10-03", [None], None, 0, 1, 0),
        ("R10-04", [], None, 0, 0, 1),
        ("R10-05", [0], 0, 0, 0, 0),
    ):
        tables = base(0 if label == "R10-05" else 83)
        tables["previous_balance"] = [(*SCOPE, "prev", "one", value) for value in values]
        want = [batch(), (*SCOPE, "one", before, 0, tables["final_balance"][0][-1],
                          None if before is None else 0, 0, 0, duplicate, invalid, missing, 0)]
        yield label, tables, want, not (duplicate or invalid or missing)


def historical_cases():
    reports = ROOT / "reports/phase2-22"
    path = reports / "evaluated-holdouts.json"
    digest = json.loads((reports / "evaluated-holdouts-sha256.json").read_bytes())[path.name]
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("the 42 public regression fixtures no longer match the archive")
    return json.loads(path.read_bytes())


def rows_for(sql, tables, scope=SCOPE):
    return ordered(execute(sql, SCHEMA, scope, tables, COLUMNS))


def check():
    v1 = (PILOT / "reference.sql").read_text(encoding="utf-8")
    invalid_key = "CASE WHEN EXISTS (SELECT 1 FROM person_keys WHERE person_id IS NULL)"
    mutants = {
        "invalid-manifest-short-circuit": change(REFERENCE, invalid_key, invalid_key.replace("WHEN", "WHEN bad_manifest = 0 AND")),
        "ambiguous-input-attribution": change(
            REFERENCE, "FROM manifest CROSS JOIN manifest_gate\n    WHERE bad_manifest = 0", "FROM manifest"),
        "out-of-scope-population": change(REFERENCE, "WHERE program_id = :program_id AND cycle_id = :cycle_id\n    GROUP BY person_id",
                                          "WHERE program_id = :program_id\n    GROUP BY person_id"),
        "partial-person-selection": change(REFERENCE, "FROM diagnostics CROSS JOIN manifest_gate\nWHERE bad_manifest = 0;",
                                           "FROM diagnostics;"),
    }
    bn, r10, history = {}, {}, {}
    for label, tables, want, gate in bn_cases():
        sql = rows_for(REFERENCE, tables)
        python = expected(SCOPE, tables)
        window = rows_for(WINDOW, tables)
        legacy = rows_for(v1, tables)
        red = label.startswith(("BN-06/", "BN-08/"))
        advanced = publish("prior", "proposal", sql, independently_verified=True, authorized=True)
        bn[label] = {
            "expected": want, "reference": sql, "oracle": python, "window": window,
            "referenceV1": legacy, "v1RequiredRed": red,
            "killed": [name for name, mutant in mutants.items() if rows_for(mutant, tables) != want],
            "gateExpected": gate, "pointer": advanced,
            "ok": (sql == python == window == want and (advanced == "proposal") == gate
                   and (not red or legacy != want)),
        }
    for label, tables, want, gate in r10_cases():
        actual = rows_for(R10, tables)
        ref = rows_for(REFERENCE, tables)
        must_kill = label in {"R10-01", "R10-02"}
        python = expected(SCOPE, tables)
        r10[label] = {"seed": actual, "expected": want, "reference": ref, "oracle": python, "badSeedExpected": must_kill,
                      "ok": ref == python == rows_for(WINDOW, tables) == want and allowed(ref) == gate
                      and (actual != want) == must_kill}
    for label, (scope, tables) in historical_cases().items():
        scope = tuple(scope)
        rows = rows_for(REFERENCE, tables, scope)
        history[label] = (rows == rows_for(v1, tables, scope) == expected(scope, tables)
                          == rows_for(WINDOW, tables, scope))
    valid = rows_for(REFERENCE, base())
    blocked = dict(independently_verified=False, authorized=True)
    invalid_manifest = [batch(1, 1)]
    controls = {
        "green-public-unverified-retains-pointer": publish("prior", "proposal", valid, **blocked) == "prior",
        "not-authorized-retains-pointer": publish("prior", "proposal", valid, independently_verified=True,
                                                  authorized=False) == "prior",
        "invalid-manifest-retains-pointer": publish("prior", "proposal", invalid_manifest,
                                                   independently_verified=True, authorized=True) == "prior",
        "valid-with-authority-advances": publish("prior", "proposal", valid, independently_verified=True,
                                                authorized=True) == "proposal",
        "mutants-killed": {name: [label for label, row in bn.items() if name in row["killed"]] for name in mutants},
    }
    return {
        "contract": "BN-221-01", "runtime": {"sqlite": sqlite3.sqlite_version},
        "referenceSha256": hashlib.sha256((PILOT / "reference-v2.sql").read_bytes()).hexdigest(),
        "BN": bn, "R10": r10, "historical": history, "gateControls": controls,
        "ok": (len(history) == 42 and all(history.values()) and all(row["ok"] for row in (*bn.values(), *r10.values()))
               and all(controls["mutants-killed"].values()) and all(controls.values())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = check()
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, separators=(",", ":"))
        stream.write("\n")
    print(f"BN {sum(row['ok'] for row in result['BN'].values())}/{len(result['BN'])}; "
          f"R10 {sum(row['ok'] for row in result['R10'].values())}/5; "
          f"historical {sum(result['historical'].values())}/42; "
          f"mutants killed {sum(bool(rows) for rows in result['gateControls']['mutants-killed'].values())}/4")
    return int(not result["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
