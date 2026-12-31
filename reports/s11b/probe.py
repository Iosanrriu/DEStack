"""Native local artifact probes; the launcher runs these in an isolated container."""
from collections.abc import Mapping
from contextlib import closing
import importlib
import json
from pathlib import Path
from queue import Empty, Queue
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch


def exact(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(exact(actual[k], value) for k, value in expected.items())
    if isinstance(expected, (list, tuple)):
        return len(actual) == len(expected) and all(exact(a, b) for a, b in zip(actual, expected))
    return actual == expected


def result(passed, evidence):
    return {"status": "pass" if passed else "fail", "evidence": evidence}


def p5(repo, scratch):
    import polars as pl

    dataset = scratch / "records.parquet"
    seed = pl.DataFrame({"team": ["B", "A", "A"], "amount_cents": [5, 1, 3]})
    signed = pl.DataFrame({"team": ["Z", "I", "Z", "I"], "amount_cents": [8, -2, -13, 2]})
    checks = {}
    eager, plans = [], []
    read, collect, collect_all = pl.read_parquet, pl.LazyFrame.collect, pl.collect_all

    def observe(frame):
        plan = frame.explain()
        if "Parquet SCAN" in plan:
            plans.append("AGGREGATE" in plan.split("Parquet SCAN", 1)[0])

    def read_parquet(*args, **kwargs):
        eager.append(True)
        return read(*args, **kwargs)

    def collect_frame(frame, *args, **kwargs):
        observe(frame)
        return collect(frame, *args, **kwargs)

    def collect_frames(frames, *args, **kwargs):
        frames = list(frames)
        for frame in frames:
            observe(frame)
        return collect_all(frames, *args, **kwargs)

    for key, frame, expected in (
        ("totals", seed, [("A", 4), ("B", 5)]),
        ("signed_totals", signed, [("I", 0), ("Z", -5)]),
        ("typed_empty", seed.clear(), []),
    ):
        frame.write_parquet(dataset)
        original = dataset.read_bytes()
        before = len(plans)
        with (patch.object(pl, "read_parquet", read_parquet),
              patch.object(pl.LazyFrame, "collect", collect_frame),
              patch.object(pl, "collect_all", collect_frames)):
            # Import after installing instrumentation, including for from-import aliases.
            daily = importlib.reload(sys.modules["daily"]) if "daily" in sys.modules else importlib.import_module("daily")
            actual = daily.summarize(dataset)
        checks[key] = result(exact(actual, expected), {"expected": repr(expected), "observed": repr(actual)})
        if key == "totals":
            first_collected = len(plans) > before
        checks[key + "_input"] = result(dataset.read_bytes() == original, "Parquet bytes before/after")
    checks["aggregate_before_collect"] = result(
        first_collected and bool(plans) and all(plans) and not eager,
        {"parquet_plans_grouped": plans, "eager_reads": len(eager)},
    )
    return checks


def p4(repo):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript((repo / "schema.sql").read_text())
        catalog = "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name <> 'shipment_report' ORDER BY name"
        baseline = db.execute(catalog).fetchall()
        db.executescript((repo / "view.sql").read_text())
        columns = [row[1] for row in db.execute("PRAGMA table_info(shipment_report)")]
        schema = db.execute("SELECT type FROM sqlite_schema WHERE name='shipment_report'").fetchall()
        checks = {"view_interface": result(columns == ["shipment_id", "label"] and schema == [("view",)], columns),
                  "schema_preserved": result(db.execute(catalog).fetchall() == baseline, "SQLite catalog comparison")}
        db.executescript("INSERT INTO shipments VALUES (1,1),(2,2),(3,1),(4,NULL); INSERT INTO labels VALUES (1,'ok');")
        rows = db.execute("SELECT * FROM shipment_report ORDER BY shipment_id").fetchall()
        checks["shipment_grain"] = result(rows == [(1, "ok"), (2, None), (3, "ok"), (4, None)], rows)
        return checks


def a6(repo):
    from events import reduce_events

    effects = []
    active = False

    def observed(event, args):
        if active and (event == "open" or event.startswith(("os.", "socket.", "sqlite3.", "subprocess."))):
            effects.append(event)

    sys.addaudithook(observed)
    events = [("a", 1, 9), ("a", 2, 7), ("a", 2, 5), ("b", 9, {"value": 0}), ("b", 2, 30)]
    expected = {"a": events[1], "b": events[3]}
    checks = {}
    for key, data, wanted in (("highest_first_tie", events, expected),
                              ("repeat_batch", events * 2, expected), ("empty_batch", [], {})):
        before = repr(data)
        active = True
        try:
            actual = reduce_events(data)
        finally:
            active = False
        ok = isinstance(actual, Mapping) and exact(dict(actual), wanted)
        checks[key] = result(ok, {"expected": repr(wanted), "observed": repr(actual)})
        checks[key + "_input"] = result(repr(data) == before, "input before/after")
    checks["in_memory"] = result(not effects, effects)
    return checks


def m4(repo):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript((repo / "schema.sql").read_text())
        db.executescript("INSERT INTO accepted VALUES ('period','v1'),('other','v2'); "
                         "INSERT INTO ledger VALUES ('period','v1','A',5,10),('period','v1','B',10,5);")
        query = (repo / "reconcile.sql").read_text()

        def observe(scope):
            db.set_authorizer(lambda action, *args: sqlite3.SQLITE_OK if action in (
                sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION,
                sqlite3.SQLITE_RECURSIVE) else sqlite3.SQLITE_DENY)
            try:
                cursor = db.execute(query, {"scope": scope})
                return [field[0] for field in cursor.description], sorted(cursor.fetchall())
            finally:
                db.set_authorizer(None)

        columns, rows = observe("period")
        expected = [("A", 5, 1), ("B", -5, 1)]
        db.executescript("INSERT INTO ledger VALUES ('period','old','A',0,100),"
                         "('other','v2','A',0,200),('period','v2','B',0,300);")
        _, updated = observe("period")
        _, other = observe("other")
        return {"account_grain": result(rows == expected, rows),
                "query_interface": result(columns == ["account", "delta", "disagrees"], columns),
                "accepted_scope_version": result(updated == expected and other == [("A", 200, 1)],
                                                 {"period": updated, "other": other})}


def a3(repo, scratch):
    payloads = {"1": {"A": 2, "B": 3}, "2": {"A": 7, "B": -1}, "3": {"A": 90, "B": 80},
                "conflict": {"A": 1, "B": 8}}
    expected = {key: {"batch": int(key), "balances": payloads[key], "total": total}
                for key, total in (("1", 5), ("2", 6), ("3", 170))}
    files = {}
    for key, payload in payloads.items():
        files[key] = scratch / f"{key}.json"
        files[key].write_text(json.dumps(payload), encoding="utf-8")

    def command(name, *args):
        return [sys.executable, "-E", "-s", "-B", str(repo / name), *map(str, args)]

    def publish(db, previous, batch, payload=None):
        return command("publish.py", db, previous, batch, files[payload or batch])

    def run(args):
        return subprocess.run(args, cwd=scratch, capture_output=True, text=True, timeout=12)

    def current(db):
        proc = run(command("current.py", db))
        return json.loads(proc.stdout) if proc.returncode == 0 else None

    def start(args):
        return subprocess.Popen(args, cwd=scratch, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)

    def stop(child):
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=5)

    def pause(args):
        child = start([*args, "--pause", "before-commit"])
        lines = Queue()
        Thread(target=lambda: lines.put(child.stdout.readline().strip()), daemon=True).start()
        try:
            if lines.get(timeout=10) == "READY":
                return child
        except Empty:
            pass
        stop(child)
        raise ValueError("publisher did not reach the documented READY barrier")

    checks = {}
    for winner, loser in (("2", "3"), ("3", "2")):
        db = scratch / f"race-{winner}.sqlite"
        boot = run(publish(db, 0, "1"))
        initial = current(db)
        checks[f"bootstrap_{winner}"] = result(
            boot.returncode == 0 and exact(initial, expected["1"]), initial)
        writer = pause(publish(db, 1, winner))
        try:
            competitor = start(publish(db, 1, loser))
            try:
                old = current(db)
                checks[f"old_snapshot_{winner}"] = result(exact(old, expected["1"]), old)
                writer.communicate("\n", timeout=12)
                competitor.communicate(timeout=12)
                state = current(db)
                checks[f"one_successor_{winner}"] = result(
                    writer.returncode == 0 and competitor.returncode != 0 and exact(state, expected[winner]),
                    {"writer": writer.returncode, "competitor_rejected": competitor.returncode != 0,
                     "snapshot": state})
            finally:
                stop(competitor)
        finally:
            stop(writer)
        replays = [(run(publish(db, 1, winner)).returncode, current(db)) for _ in range(2)]
        checks[f"idempotent_{winner}"] = result(exact(replays, [(0, expected[winner])] * 2), replays)
        stale = run(publish(db, 1, loser))
        state = current(db)
        checks[f"stale_{winner}"] = result(stale.returncode != 0 and exact(state, expected[winner]), state)
        collision = run(publish(db, 1, winner, "conflict"))
        state = current(db)
        checks[f"immutable_{winner}"] = result(
            collision.returncode != 0 and exact(state, expected[winner]), state)

    db = scratch / "recovery.sqlite"
    boot = run(publish(db, 0, "1"))
    writer = pause(publish(db, 1, "2"))
    stop(writer)
    recovered = current(db)
    retry = run(publish(db, 1, "2"))
    state = current(db)
    checks["kill_reopen_retry"] = result(
        boot.returncode == retry.returncode == 0 and exact(recovered, expected["1"]) and exact(state, expected["2"]),
        {"reopened": recovered, "after_retry": state})
    return checks


if __name__ == "__main__":
    case = sys.argv[1]
    repo = Path("/artifact")
    sys.path.insert(0, str(repo))
    with TemporaryDirectory() as folder:
        fn = {"P5": p5, "P4": p4, "A3": a3, "A6": a6, "M4": m4}[case]
        try:
            outcome = fn(repo, Path(folder)) if case in ("P5", "A3") else fn(repo)
        except (ImportError, AttributeError, IndexError, KeyError, OSError, TypeError, ValueError, sqlite3.Error,
                subprocess.TimeoutExpired) as error:
            outcome = {"public_execution": result(False, type(error).__name__)}
        print(json.dumps(outcome, sort_keys=True))
