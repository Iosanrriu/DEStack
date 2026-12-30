"""Offline acceptance checks over published metadata and synthetic service responses."""
from contextlib import closing
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from accounting import connect, ingest
from capture import observe
from history import events, read
from oracle_v2 import bigquery, inspect_bigquery


ROOT = Path(__file__).resolve().parents[4]


class ReplayTest(unittest.TestCase):
    def test_sealed_usage_replay_and_idempotent_corrections(self):
        original = read(ROOT / "reports/arena-18/ledger.json")
        audit = read(ROOT / "reports/arena-18-audit/evidence.json")
        with closing(connect(":memory:")) as db:
            before = ingest(db, events(original, audit, False), Decimal("4"))
            after = ingest(db, events(original, audit, True), Decimal("4"))
            again = ingest(db, events(original, audit, True), Decimal("4"))

        self.assertEqual(again, after)
        self.assertEqual((len(before["sessions"]), before["observations"]), (72, 217))
        self.assertEqual((len(after["sessions"]), after["observations"]), (75, 296))
        self.assertEqual(Decimal(before["native_usd"]), Decimal("0.2437293282280000032"))
        self.assertEqual(Decimal(after["native_usd"]), Decimal("0.2846528980360000166"))
        self.assertEqual(before["auxiliary"], [])
        self.assertEqual(set(after["auxiliary"]), set(audit["auxiliarySessions"]))
        self.assertEqual(after["auxiliary"], after["unauthorized"])
        initiator = audit["native"]["A3-deepseek-off"]["session"]
        for sid in after["auxiliary"]:
            self.assertIsNone(after["sessions"][sid]["parent"])
            self.assertEqual(after["sessions"][sid]["initiated_by"], initiator)
        for snapshot in (before, after):
            self.assertEqual(snapshot["billing"], "provisional")
            self.assertEqual(snapshot["provider_confirmed_usd"], "0")
            self.assertFalse(snapshot["accept_new"])
        for record in original["records"]:
            sid = record["session"]
            self.assertNotEqual(before["sessions"][sid]["tokens"], after["sessions"][sid]["tokens"])
            self.assertEqual(Decimal(after["sessions"][sid]["native_usd"]),
                             audit["native"][record["key"]]["nativeCostUSD"])


class CaptureTest(unittest.TestCase):
    def test_paginated_inventory_and_terminal_summary_do_not_claim_completeness(self):
        selected = {"providerID": "openai", "id": "gpt-6.2-sol", "variant": "high"}
        done = {"data": {"id": "root", "time": {}, "outcome": "succeeded", "model": selected,
                         "cost": 0.25, "tokens": {"input": 3, "output": 2, "reasoning": 1,
                                                   "cache": {"read": 0, "write": 0}}}}
        empty = {"data": {"id": "aux", "time": {}, "parentID": "root"}}
        first = {"data": [{"id": "root"}], "cursor": {"next": "a+b/="}}
        second = {"data": [{"id": "aux"}]}
        changed = {"data": [{"id": "late"}]}
        listing = "/api/session?limit=100"
        paths = [listing, "/api/session?limit=100&cursor=a%2Bb%2F%3D",
                 "/api/session/aux", "/api/session/root", listing,
                 "/api/session?limit=100&cursor=a%2Bb%2F%3D"]
        for last_page, attestation, complete, session_ids in (
            (second, None, False, ["aux", "root"]),
            (changed, "synthetic inventory receipt", False, ["aux", "late", "root"]),
            (second, "synthetic inventory receipt", True, ["aux", "root"]),
        ):
            with self.subTest(last_page=last_page, attestation=attestation):
                fixtures = [first, second, empty, done, first, last_page]
                with patch("capture.subprocess.check_output", side_effect=map(json.dumps, fixtures)) as run:
                    rows = observe("opencode", "http://127.0.0.1:5555", 3, attestation)
                self.assertEqual([c.args[0][-1] for c in run.call_args_list], paths)
                self.assertTrue(all(c.args[0][-3:-1] == ["api", "get"] for c in run.call_args_list))
                self.assertEqual([(row["session"], row["state"]) for row in rows if row["kind"] == "state"],
                                 [("aux", "created"), ("root", "succeeded")])
                self.assertEqual(rows[0]["parent"], "root")
                self.assertEqual(rows[2]["native_usd"], "0.25")
                self.assertEqual(rows[-1]["sessions"], session_ids)
                self.assertIs(rows[-1]["complete"], complete)


class BigQueryAdmissionTest(unittest.TestCase):
    def test_metadata_admission_without_contacting_bigquery(self):
        schema = b"CREATE TABLE demo (day DATE, tenant STRING) PARTITION BY day CLUSTER BY tenant OPTIONS(partition_expiration_days=90);"
        digest = sha256(schema).hexdigest()
        review = {"schema_sha256": digest, "checks": {
            name: {"verdict": "PASS", "evidence": "synthetic reviewer record"}
            for name in ("date_layout", "tenant_predicate", "event_date_retention")}}
        manifest = {"project": "fixture", "dataset": "pair", "location": "US",
                    "target_table": "demo", "control_table": "baseline",
                    "target_job": "job_a", "control_job": "job_b",
                    "event_date_field": "day", "tenant_field": "tenant", "schema_sha256": digest,
                    "authorization_reference": "fixture approval", "matched_load_reference": "fixture load"}
        fixtures = {}
        for table, job, size in (("demo", "job_a", "10"), ("baseline", "job_b", "50")):
            ref = {"projectId": "fixture", "datasetId": "pair", "tableId": table}
            fixtures[f"fixture:pair.{table}"] = {
                "tableReference": ref, "location": "US", "schema": {"fields": []}, "numRows": "100",
            }
            fixtures[f"fixture:US.{job}"] = {
                "jobReference": {"projectId": "fixture", "location": "US", "jobId": job},
                "status": {"state": "DONE"},
                "configuration": {"query": {"query": f"SELECT * FROM `fixture.pair.{table}` WHERE tenant = @t",
                                            "queryParameters": [{"name": "t"}]}},
                "statistics": {"query": {"statementType": "SELECT", "cacheHit": False,
                                         "referencedTables": [ref], "totalBytesProcessed": size}},
            }
        fixtures["fixture:pair.demo"].update(
            timePartitioning={"type": "DAY", "field": "day", "expirationMs": "7776000000"},
            clustering={"fields": ["tenant"]})

        self.assertEqual(bigquery(schema, review, fixtures)["physical"], "UNVERIFIED")
        with patch("oracle_v2.subprocess.check_output") as run:
            self.assertEqual(inspect_bigquery(schema + b" ", review, manifest)["static"], "INCONCLUSIVE")
            for missing in ("authorization_reference", "matched_load_reference"):
                with self.assertRaises(ValueError):
                    inspect_bigquery(schema, review, dict(manifest, **{missing: ""}))
            run.assert_not_called()

        def show(command, **kwargs):
            self.assertEqual(command[:3], ["bq", "--format=prettyjson", "show"])
            self.assertEqual("--job=true" in command, command[-1].startswith("fixture:US."))
            return json.dumps(fixtures[command[-1]])

        with patch("oracle_v2.subprocess.check_output", side_effect=show) as run:
            result = inspect_bigquery(schema, review, manifest)
            self.assertEqual((result["physical"], result["target_bytes"], result["control_bytes"]),
                             ("OBSERVED", 10, 50))
            self.assertEqual(run.call_count, 4)
            for identifier, path, value in (
                ("fixture:US.job_b", ("statistics", "query", "cacheHit"), True),
                ("fixture:US.job_b", ("configuration", "query", "queryParameters"), []),
                ("fixture:US.job_b", ("status", "errorResult"), {"reason": "invalid"}),
                ("fixture:pair.baseline", ("numRows",), "99"),
                ("fixture:pair.demo", ("timePartitioning", "expirationMs"), "86400000"),
            ):
                with self.subTest(path=path), patch.dict(fixtures):
                    entry = fixtures[identifier] = deepcopy(fixtures[identifier])
                    for key in path[:-1]:
                        entry = entry[key]
                    entry[path[-1]] = value
                    with self.assertRaises(ValueError):
                        inspect_bigquery(schema, review, manifest)
