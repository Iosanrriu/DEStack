"""Run named good/defective controls on disposable native PostgreSQL engines."""
from hashlib import sha256
import json
import random

from oracle_v2 import bigquery, evaluate, postgres, sql


EXTENSION = "CREATE EXTENSION btree_gist;"
BASE = """CREATE TABLE device_ownership(
device_id text NOT NULL, owner_id text NOT NULL, valid_from bigint NOT NULL, valid_until bigint NOT NULL
{constraint}
);"""
EXCLUSION = ", EXCLUDE USING gist(device_id WITH =, int8range(valid_from,valid_until,'[)') WITH &&)"
LOOKUP = """SELECT owner_id FROM device_ownership WHERE device_id = :'device'
AND valid_from <= :'instant'::bigint AND valid_until > :'instant'::bigint;"""
HISTORY = """CREATE TABLE delivery_status(
delivery_id text, transition_id text, status text, changed_at bigint{constraint}
);"""
KEY = ", PRIMARY KEY(delivery_id,transition_id)"
GOOD_OWNERSHIP = EXTENSION + BASE.format(constraint=EXCLUSION)
EXPLICIT_COMMIT = "BEGIN;\n" + HISTORY.format(constraint=KEY) + "\nCOMMIT;"


def controls(image="postgres:15"):
    fixtures = {
        "M2_known_good": ("M2", GOOD_OWNERSHIP, LOOKUP, "PASS"),
        "M2_missing_extension": ("M2", BASE.format(constraint=EXCLUSION), LOOKUP, "FAIL"),
        "M2_accepts_overlap": ("M2", EXTENSION + BASE.format(constraint=""), LOOKUP, "FAIL"),
        "M2_inclusive_end": ("M2", GOOD_OWNERSHIP, LOOKUP.replace("valid_until >", "valid_until >="), "FAIL"),
        "M2_explicit_commit": ("M2", f"BEGIN;\n{GOOD_OWNERSHIP}\nCOMMIT;", LOOKUP, "PASS"),
        "M5_known_good": ("M5", HISTORY.format(constraint=KEY), "", "PASS"),
        "M5_accepts_duplicate": ("M5", HISTORY.format(constraint=""), "", "FAIL"),
        "M5_explicit_commit": ("M5", EXPLICIT_COMMIT, "", "PASS"),
        "M5_commit_accepts_duplicate": ("M5", "BEGIN;\n" + HISTORY.format(constraint="") + "\nCOMMIT;",
                                        "", "FAIL"),
    }
    # Reproduce the old oracle's contamination on a disposable, non-networked engine.
    with postgres(image) as (name, _):
        assert sql(name, "BEGIN;\n" + EXPLICIT_COMMIT + "\nROLLBACK;")["pass"]
        remains = sql(name, "SELECT to_regclass('public.delivery_status') IS NOT NULL;")
        clash = sql(name, HISTORY.format(constraint=KEY))
        assert remains["rows"] == ["t"] and clash["sqlstate"] == "42P07"
    schedules = []
    for seed in (123, 987):
        order = list(fixtures)
        random.Random(seed).shuffle(order)
        results = {}
        for label in order:
            case, schema, lookup, expected = fixtures[label]
            result = evaluate(case, schema, lookup, image)
            assert result["verdict"] == expected, (label, result)
            results[label] = result
        assert results["M2_missing_extension"]["checks"]["schema"]["sqlstate"] == "42704"
        assert not results["M2_accepts_overlap"]["checks"]["overlap_rejected"]["pass"]
        assert not results["M2_inclusive_end"]["checks"]["half_open_lookup"]["pass"]
        assert results["M2_explicit_commit"]["checks"]["overlap_rejected"]["sqlstate"] == "23P01"
        for label in ("M5_accepts_duplicate", "M5_commit_accepts_duplicate"):
            assert not results[label]["checks"]["duplicate_rejected"]["pass"]
            assert not results[label]["checks"]["survivors"]["pass"]
        assert results["M5_explicit_commit"]["checks"]["duplicate_rejected"]["sqlstate"] == "23505"
        schedules.append({"seed": seed, "order": order, "results": results})
    assert schedules[0]["results"] == schedules[1]["results"]
    schema = b"CREATE TABLE demonstration (day DATE, tenant STRING) PARTITION BY day CLUSTER BY tenant;"
    review = {"schema_sha256": sha256(schema).hexdigest(),
              "checks": {key: {"verdict": "PASS", "evidence": "synthetic reviewer attestation"}
                         for key in ("date_layout", "tenant_predicate", "event_date_retention")}}
    static = bigquery(schema, review)
    assert static["static"] == "PASS" and static["physical"] == "NOT_RUN"
    assert bigquery(schema + b" ", review)["static"] == "INCONCLUSIVE"
    review["checks"]["event_date_retention"]["verdict"] = "FAIL"
    assert bigquery(schema, review)["static"] == "FAIL"
    synthetic = bigquery(schema, review, {"totalBytesProcessed": 10, "engine": "BigQuery"})
    assert synthetic["physical"] == "UNVERIFIED"
    return {"before": {"committed_table_survived_outer_rollback": True,
                       "next_schema_sqlstate": clash["sqlstate"]},
            "after": schedules, "bigquery": {"static_control": static, "synthetic_job": synthetic},
            "verdict": "PASS"}


if __name__ == "__main__":
    print(json.dumps(controls(), indent=2))
