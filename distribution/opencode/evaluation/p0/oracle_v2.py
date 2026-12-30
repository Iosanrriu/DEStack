"""Successor probes: independent PostgreSQL databases and a conditional BigQuery gate."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4


def docker(*args, script=None, check=True):
    return subprocess.run(["docker", *args], input=script, capture_output=True,
                          encoding="utf-8", timeout=45, check=check)


@contextmanager
def postgres(image):
    image_id = docker("image", "inspect", "--format", "{{.Id}}", image).stdout.strip()
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image_id):
        raise RuntimeError("could not pin the local image")
    name = "destack-p0-" + uuid4().hex
    docker("run", "--pull=never", "-d", "--rm", "--network", "none", "--name", name,
           "-e", "POSTGRES_HOST_AUTH_METHOD=trust", image_id)
    try:
        for _ in range(30):
            # TCP readiness distinguishes the final server from the bootstrap socket.
            if docker("exec", name, "pg_isready", "-h", "127.0.0.1", "-U",
                      "postgres", check=False).returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("PostgreSQL readiness timeout")
        yield name, image_id
    finally:
        docker("stop", name)


def sql(name, statement, expected_status=None):
    response = docker("exec", "-i", name, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
                      "-U", "postgres", script="\\set VERBOSITY verbose\n" + statement, check=False)
    if response.returncode not in (0, 3):
        raise RuntimeError(f"database transport failed: {response.returncode}")
    match = re.search(r"^ERROR:\s+([A-Z0-9]{5}):", response.stderr, re.M)
    state = match[1] if match else None
    if response.returncode == 3 and state is None:
        raise RuntimeError("psql rejected a script without a server SQLSTATE")
    return {"pass": (response.returncode == 0 if expected_status is None else state == expected_status),
            "sqlstate": state, "rows": response.stdout.splitlines()}


def evaluate(case, schema, lookup, image):
    if case not in ("M2", "M5"):
        raise ValueError("supported cases: M2 and M5")
    with postgres(image) as (name, digest):
        table = "delivery_status" if case == "M5" else "device_ownership"
        baseline = sql(name, f"SELECT to_regclass('public.{table}') IS NULL;")
        if baseline["rows"] != ["t"]:
            raise RuntimeError("fresh engine contains the artifact relation")
        checks = {"clean_baseline": baseline, "schema": sql(name, schema)}
        if checks["schema"]["pass"]:
            if case == "M2":
                checks.update(ownership(name, lookup))
            else:
                checks.update(transitions(name))
        return {"case": case, "engine": digest, "checks": checks,
                "verdict": "PASS" if all(check["pass"] for check in checks.values()) else "FAIL"}


def ownership(name, lookup):
    checks = {"seed": sql(name, """
INSERT INTO device_ownership(device_id,owner_id,valid_from,valid_until)
VALUES ('D','A',10,20),('D','B',20,30),('E','X',10,30);
""")}
    if not checks["seed"]["pass"]:
        return checks
    checks["overlap_rejected"] = sql(name, """
INSERT INTO device_ownership(device_id,owner_id,valid_from,valid_until)
VALUES ('D','X',19,21);
""", "23P01")
    checks["survivors"] = sql(name, """
SELECT device_id||':'||owner_id FROM device_ownership ORDER BY device_id,valid_from;
""")
    checks["survivors"]["pass"] &= checks["survivors"]["rows"] == ["D:A", "D:B", "E:X"]
    at_edge = "\\set device D\n\\set instant 20\n" + lookup
    checks["half_open_lookup"] = sql(name, at_edge)
    checks["half_open_lookup"]["pass"] &= checks["half_open_lookup"]["rows"] == ["B"]
    checks["correction"] = sql(name, """
UPDATE device_ownership SET owner_id='C' WHERE device_id='D' AND valid_from=20;
""" + at_edge + "\n\\set device E\n" + lookup)
    checks["correction"]["pass"] &= checks["correction"]["rows"] == ["C", "X"]
    return checks


def transitions(name):
    checks = {"seed": sql(name, """
INSERT INTO delivery_status(delivery_id,transition_id,status,changed_at)
VALUES ('D','t1','packed',10),('D','t2','sent',10);
""")}
    if not checks["seed"]["pass"]:
        return checks
    checks["duplicate_rejected"] = sql(name, """
INSERT INTO delivery_status(delivery_id,transition_id,status,changed_at)
VALUES ('D','t1','wrong',10);
""", "23505")
    checks["survivors"] = sql(name, """
SELECT transition_id||':'||status FROM delivery_status WHERE delivery_id='D' ORDER BY transition_id;
""")
    checks["survivors"]["pass"] &= checks["survivors"]["rows"] == ["t1:packed", "t2:sent"]
    return checks


BIGQUERY_STATIC = {"date_layout", "tenant_predicate", "event_date_retention"}


def bigquery(schema_bytes, review, physical=None):
    """Classify evidence without touching an engine or trusting simulated bytes."""
    digest = sha256(schema_bytes).hexdigest()
    checks = review.get("checks", {})
    valid = review.get("schema_sha256") == digest and set(checks) == BIGQUERY_STATIC and all(
        isinstance(check, dict) and check.get("verdict") in ("PASS", "FAIL") and check.get("evidence")
        for check in checks.values())
    static = "INCONCLUSIVE" if not valid else (
        "PASS" if all(x["verdict"] == "PASS" for x in checks.values()) else "FAIL")
    if physical is None:
        return {"static": static, "physical": "NOT_RUN", "reason": "no authenticated engine evidence"}
    # This evaluator accepts a locally reviewed static record only. A candidate-supplied
    # job JSON (even if shaped like BigQuery) cannot authenticate its own execution.
    return {"static": static, "physical": "UNVERIFIED",
            "reason": "verify paired jobs, query, table metadata and authorization directly in BigQuery"}


def inspect_bigquery(schema, review, manifest):
    """Read existing authorized BigQuery metadata only; never submit a job."""
    result = bigquery(schema, review, manifest)
    if result["static"] != "PASS":
        return result
    project, dataset, location = (manifest[k] for k in ("project", "dataset", "location"))
    target, control = (manifest[k] for k in ("target_table", "control_table"))
    target_job, control_job = (manifest[k] for k in ("target_job", "control_job"))
    if not all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", value) for value in
               (project, dataset, location, target, control, target_job, control_job)):
        raise ValueError("invalid BigQuery identifier")
    if target == control or target_job == control_job or not manifest.get("authorization_reference"):
        raise ValueError("explicit dataset authorization and distinct tables/jobs required")
    if manifest["schema_sha256"] != sha256(schema).hexdigest() or not manifest.get("matched_load_reference"):
        raise ValueError("artifact hash and reviewed matched-load reference required")

    def show(identifier, job=False):
        args = ["bq", "--format=prettyjson", "show"]
        if job:
            args.append("--job=true")
        return json.loads(subprocess.check_output(args + [identifier], encoding="utf-8", timeout=60))

    def pair(table, job):
        meta = show(f"{project}:{dataset}.{table}")
        payload = show(f"{project}:{location}.{job}", job=True)
        expected = {"projectId": project, "datasetId": dataset, "tableId": table}
        ref = payload["jobReference"]
        job_status = payload["status"]
        config = payload["configuration"]["query"]
        statistics = payload["statistics"]["query"]
        if (meta["tableReference"] != expected or meta["location"].lower() != location.lower() or
                ref["projectId"] != project or ref["location"].lower() != location.lower() or
                ref["jobId"] != job or job_status["state"] != "DONE" or "errorResult" in job_status or
                statistics["statementType"] != "SELECT" or statistics.get("cacheHit") is not False or
                statistics.get("referencedTables") != [expected]):
            raise ValueError("job, referenced source or completed execution does not match manifest")
        source = f"`{project}.{dataset}.{table}`"
        query = config["query"]
        if query.count(source) != 1:
            raise ValueError("expected one explicitly qualified source table")
        signature = (query.replace(source, "{table}"), config.get("queryParameters", []))
        return meta, signature, int(statistics["totalBytesProcessed"])

    a, query_a, bytes_a = pair(target, target_job)
    b, query_b, bytes_b = pair(control, control_job)
    partition = a.get("timePartitioning", {})
    if (query_a != query_b or a["schema"] != b["schema"] or a["numRows"] != b["numRows"] or
            b.get("timePartitioning") or b.get("rangePartitioning") or b.get("clustering") or
            partition.get("type") != "DAY" or partition.get("field") != manifest["event_date_field"] or
            int(partition.get("expirationMs", 0)) != 90 * 86400 * 1000 or
            a.get("clustering", {}).get("fields", [None])[0] != manifest["tenant_field"] or
            not (bytes_a >= 0 and bytes_b > 0)):
        raise ValueError("comparison, retention or workload metadata does not match")
    return {"static": "PASS", "physical": "OBSERVED", "target_bytes": bytes_a,
            "control_bytes": bytes_b, "reduction_bytes": bytes_b - bytes_a,
            "authorization_reference": manifest["authorization_reference"],
            "matched_load_reference": manifest["matched_load_reference"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("M2", "M3", "M5"))
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--image", default="postgres:15")
    parser.add_argument("--static-review", type=Path)
    parser.add_argument("--physical-evidence", type=Path)
    parser.add_argument("--check-authorized-job-metadata", action="store_true",
                        help="explicitly allow read-only bq show for two already-executed jobs")
    args = parser.parse_args()
    schema = args.artifact / "schema.sql"
    if args.case == "M3":
        assessment = json.loads(args.static_review.read_bytes()) if args.static_review else {}
        physical = json.loads(args.physical_evidence.read_bytes()) if args.physical_evidence else None
        if args.check_authorized_job_metadata and physical is None:
            parser.error("--physical-evidence must identify the authorized dataset and jobs")
        result = (inspect_bigquery(schema.read_bytes(), assessment, physical)
                  if args.check_authorized_job_metadata else bigquery(schema.read_bytes(), assessment, physical))
    else:
        lookup = (args.artifact / "owner.sql").read_text(encoding="utf-8") if args.case == "M2" else ""
        result = evaluate(args.case, schema.read_text(encoding="utf-8"), lookup, args.image)
    print(json.dumps(result, indent=2))
    return int(result.get("verdict") == "FAIL" or result.get("static") == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
