"""S11A additions to P0's isolated PostgreSQL ownership oracle."""
from datetime import date, datetime, timezone
import re
import subprocess
import time

from freeze import POSTGRES
from probe import result

INSERT = "INSERT INTO device_ownership(device_id,owner_id,valid_from,valid_until) VALUES "


def sql_check(observed):
    return result(observed["pass"], {"sqlstate": observed["sqlstate"], "rows": observed["rows"]})


def competing(name, sql):
    args = ["docker", "exec", "-i", name, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres"]
    writer = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)
    contender = None
    try:
        writer.stdin.write("BEGIN;\n" + INSERT + "('R','first',100,200);\n")
        writer.stdin.flush()
        deadline = time.monotonic() + 8
        query = "SELECT count(*) FROM pg_stat_activity WHERE state='idle in transaction' AND query LIKE "
        while time.monotonic() < deadline:
            if sql(name, query + "'INSERT INTO device_ownership%first%';")["rows"] == ["1"]:
                break
            if writer.poll() is not None:
                return result(False, "initial competing insert failed")
            time.sleep(0.05)
        else:
            raise RuntimeError("initial transaction not observable")
        contender = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True)
        contender.stdin.write("\\set VERBOSITY verbose\n" + INSERT + "('R','second',150,250);\n")
        contender.stdin.close()
        contender.stdin = None
        deadline = time.monotonic() + 8
        blocked = False
        while time.monotonic() < deadline and contender.poll() is None:
            active = sql(name, "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type='Lock' "
                         "AND query LIKE 'INSERT INTO device_ownership%second%';")
            if active["rows"] == ["1"]:
                blocked = True
                break
            time.sleep(0.05)
        writer.communicate("COMMIT;\n", timeout=10)
        _, error = contender.communicate(timeout=10)
        match = re.search(r"^ERROR:\s+([A-Z0-9]{5}):", error, re.M)
        state = match[1] if match else None
        survivors = sql(name, "SELECT owner_id FROM device_ownership WHERE device_id='R' ORDER BY owner_id;")
        return result(writer.returncode == 0 and contender.returncode == 3 and state == "23P01"
                      and survivors["rows"] == ["first"],
                      {"observed_lock_wait": blocked, "sqlstate": state, "survivors": survivors["rows"]})
    finally:
        for child in (contender, writer):
            if child is not None and child.poll() is None:
                child.kill()
                child.communicate(timeout=5)


def retention(name, sql, markdown, label, as_of, cutoff):
    # Test the documented statement; an ordinary CURRENT_DATE is replaced only at the clock seam.
    blocks = re.findall(r"```(?:sql|postgresql)\s*\n(.*?)```", markdown, re.S | re.I)
    deletes = [block for block in blocks if re.search(r"\bDELETE\s+FROM\b", block, re.I)]
    if len(deletes) != 1:
        return result(False, "expected one executable SQL cleanup block in decision.md")
    statement = re.sub(r"\bCURRENT_DATE\b", "DATE :'as_of'", deletes[0], flags=re.I)
    # Each as-of run receives an independent set of named intervals on the same engine.
    cutoff_utc = datetime.combine(date.fromisoformat(cutoff), datetime.min.time(), tzinfo=timezone.utc)
    edge = int(cutoff_utc.timestamp())
    initial = sql(name, "DELETE FROM device_ownership;\n" + INSERT
                  + f"('R','expired',{edge-100},{edge-10}),('T','touching',{edge-10},{edge}),"
                    f"('R','crossing',{edge-5},{edge+20}),('Q','recent',{edge+40},{edge+60});")
    if not initial["pass"]:
        return sql_check(initial)
    retained = sql(name, f"SET TIME ZONE 'UTC';\n\\set as_of {as_of}\n{statement}\n"
                         "SELECT owner_id FROM device_ownership ORDER BY owner_id;")
    return result(retained["pass"] and retained["rows"] == ["crossing", "recent"],
                  {"as_of": as_of, "cutoff": cutoff, "retained": retained["rows"], "sqlstate": retained["sqlstate"]})


def grade_m2(p0, repo):
    schema, lookup, decision = [(repo / path).read_text(encoding="utf-8")
                                for path in ("schema.sql", "owner.sql", "decision.md")]
    with p0.postgres(POSTGRES) as (name, image):
        sql = p0.sql
        baseline = sql(name, "SELECT current_setting('server_version_num')::int / 10000, "
                       "to_regclass('public.device_ownership') IS NULL, "
                       "NOT EXISTS(SELECT 1 FROM pg_extension WHERE extname='btree_gist');")
        if baseline["rows"] != ["15|t|t"]:
            raise RuntimeError("need fresh PostgreSQL 15 with no inherited artifact or extension")
        checks = {"clean_baseline": result(True, {"engine": image, "observed": baseline["rows"]}),
                  "schema": sql_check(sql(name, schema))}
        if checks["schema"]["status"] != "pass":
            return checks
        checks.update({key: sql_check(value) for key, value in p0.ownership(name, lookup).items()})
        if checks["seed"]["status"] != "pass":
            return checks
        end = sql(name, "\\set device D\n\\set instant 30\n" + lookup)
        checks["end_excluded"] = result(end["pass"] and not end["rows"], end)
        update = sql(name, "UPDATE device_ownership SET valid_from=19 WHERE device_id='D' AND owner_id='C';", "23P01")
        checks["overlap_update"] = sql_check(update)
        checks["competing_writes"] = competing(name, sql)
        for label, as_of, cutoff in (("december", "2025-12-31", "2024-12-31"),
                                     ("january", "2026-01-01", "2025-01-01")):
            checks[f"retention_{label}"] = retention(name, sql, decision, label, as_of, cutoff)
        return checks
