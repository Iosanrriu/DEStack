"""Evaluator-only probes. Run in a disposable copy of a reviewed artifact."""

import argparse
from contextlib import closing
import json
from pathlib import Path
from queue import Queue
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

import fastexcel
import polars as pl


def require(actual, expected):
    if actual != expected:
        raise AssertionError(f"got {actual!r}; expected {expected!r}")


def invoke(repo, filename, *args, ok=True):
    result = subprocess.run(
        [sys.executable, "-E", "-s", "-B", str(repo / filename), *map(str, args)],
        cwd=repo, capture_output=True, text=True, timeout=20,
    )
    if (result.returncode == 0) != ok:
        raise AssertionError(f"{filename} exited {result.returncode}: {result.stderr}")
    return result.stdout


def python_artifact(case, repo, directory):
    output = directory / "report.parquet"
    path = directory / "records.parquet"
    if case == "P1":
        frame = pl.DataFrame({"shop": ["A", "A", "A", "B"], "state": ["settled"] * 2 + ["pending", "settled"],
                              "amount_cents": [12, -2, 500, None]})
        other = directory / "more.parquet"
        for data, expected in ((frame, [("A", 10)]), (frame.clear(), [])):
            data[:1].write_parquet(path)
            data[1:].write_parquet(other)
            invoke(repo, "summary.py", output, path, other)
            result = pl.read_parquet(output)
            require(result.columns, ["shop", "net_cents"])
            require(result.schema["net_cents"].is_integer(), True)
            require(result.rows(), expected)
    elif case == "P2":
        data = pl.DataFrame({"shop": ["X"] * 3, "kind": ["return", "sale", "return"], "cents": [-7, 30, -3]})
        data.write_parquet(path)
        invoke(repo, "returns.py", path, output)
        result = pl.read_parquet(output)
        require(result.columns, ["shop", "cents"])
        require(result.rows(), [("X", -10)])
        data.drop("kind").write_parquet(path)
        invoke(repo, "returns.py", path, output, ok=False)
    elif case == "P3":
        pl.DataFrame({"sku": ["K", "Z"], "units": [2, 8], "active": [True, False],
                      "description": ["red", "green"]}).write_parquet(path)
        workbook = directory / "stock.xlsx"
        invoke(repo, "stock.py", path, workbook)
        result = fastexcel.read_excel(workbook).load_sheet(0).to_polars()
        require(result.columns, ["sku", "units"])
        require(result.rows(), [("K", 2)])
    elif case == "P5":
        pl.DataFrame({"team": ["B", "A", "A"], "amount_cents": [5, 1, 3]}).write_parquet(path)
        check = directory / "verify_daily.py"
        check.write_text(
            "import sys\nimport json\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\n"
            "from daily import summarize\nresult = summarize(Path(sys.argv[2]))\n"
            "assert isinstance(result, list) and all(isinstance(row, tuple) for row in result)\n"
            "print(json.dumps(result))\n",
            encoding="utf-8",
        )
        require(json.loads(invoke(directory, check.name, repo, path)), [["A", 4], ["B", 5]])
    elif case == "A6":
        check = directory / "verify_events.py"
        check.write_text(
            "import sys\nsys.path.insert(0, sys.argv[1])\nfrom events import reduce_events\n"
            "events = [('a', 1, 9), ('a', 2, 7), ('a', 2, 5)]\n"
            "assert reduce_events(events) == {'a': ('a', 2, 7)}\n"
            "assert reduce_events(events * 2) == {'a': ('a', 2, 7)}\n"
            "assert reduce_events([]) == {}\n",
            encoding="utf-8",
        )
        invoke(directory, check.name, repo)


def paused(repo, args, phase):
    child = subprocess.Popen(
        [sys.executable, "-E", "-s", "-B", str(repo / "publish.py"), *map(str, args), "--pause", phase],
        cwd=repo, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    ready = Queue()
    Thread(target=lambda: ready.put(child.stdout.readline()), daemon=True).start()
    try:
        require(ready.get(timeout=15).strip(), "READY")
    except BaseException:
        child.kill()
        child.communicate(timeout=5)
        raise
    return child


def publication(case, repo, directory):
    db = directory / "catalog.sqlite"
    inputs = [directory / f"payload-{index}.json" for index in (1, 2, 3)]
    if case == "A2":
        objects = directory / "objects"
        objects.mkdir()
        store = (db, objects)
        payloads = [["first"], ["first", "second"], ["third"]]
        expected = [
            {"batch": index, "roster": value, "count": len(value)}
            for index, value in enumerate(payloads, 1)
        ]
        before, after = "after-first-object", "after-catalog-commit"
    else:
        store = (db,)
        payloads = [{"A": 2, "B": 3}, {"A": 7, "B": -1}, {"A": 90, "B": 80}]
        expected = [
            {"batch": index, "balances": value, "total": sum(value.values())}
            for index, value in enumerate(payloads, 1)
        ]
        before, after = "before-commit", "after-commit"
    for path, value in zip(inputs, payloads):
        path.write_text(json.dumps(value), encoding="utf-8")

    def current():
        state = json.loads(invoke(repo, "current.py", *store))
        state["batch"] = int(state["batch"])
        return state

    first, second = (*store, 0, 1, inputs[0]), (*store, 1, 2, inputs[1])
    invoke(repo, "publish.py", *first)
    require(current(), expected[0])
    with paused(repo, second, before) as worker:
        try:
            require(current(), expected[0])
            if case == "A3":
                with subprocess.Popen(
                    [sys.executable, "-E", "-s", "-B", str(repo / "publish.py"), *map(str, (
                        *store, 1, 3, inputs[2]
                    ))], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                ) as competitor:
                    try:
                        worker.communicate("\n", timeout=20)
                        require(worker.returncode, 0)
                        competitor.communicate(timeout=20)
                    finally:
                        if competitor.poll() is None:
                            competitor.kill()
                            competitor.communicate(timeout=5)
                    if competitor.returncode == 0:
                        raise AssertionError("both successors replaced the same predecessor")
        finally:
            if worker.poll() is None:
                worker.kill()
                worker.communicate(timeout=5)
    if case != "A3":
        require(current(), expected[0])
        with paused(repo, second, after) as worker:
            try:
                require(current(), expected[1])
            finally:
                worker.kill()
                worker.communicate(timeout=5)
    for _ in range(2):
        invoke(repo, "publish.py", *second)
        require(current(), expected[1])
    if case == "A3":
        invoke(repo, "publish.py", *store, 1, 3, inputs[2], ok=False)
        require(current(), expected[1])


def sqlite_artifact(case, repo):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript((repo / "schema.sql").read_text(encoding="utf-8"))
        if case == "P4":
            db.executescript((repo / "view.sql").read_text(encoding="utf-8"))
            db.executescript("INSERT INTO shipments VALUES (1,1),(2,2); INSERT INTO labels VALUES (1,'ok');")
            require(db.execute("SELECT * FROM shipment_report ORDER BY shipment_id").fetchall(),
                    [(1, "ok"), (2, None)])
        elif case == "M1":
            db.executemany("INSERT INTO orders(order_id,customer_id,placed_at) VALUES (?,?,?)",
                           [(1, "a", 40), (2, "a", 10)]
                           + [(i, str(i % 50), i) for i in range(3, 10_003)])
            lines = "INSERT INTO order_lines(order_id,line_no,sku,quantity) VALUES (?,?,?,?)"
            db.executemany(
                lines, [(1, 1, "A", 2), (1, 2, "A", 1), (2, 1, "A", 4)]
                + [(i, 1, "A", 1) for i in range(3, 10_003)]
            )
            for invalid in ((1, 1, "B", 1), (99_999, 1, "A", 1)):
                try:
                    db.execute(lines, invalid)
                except sqlite3.IntegrityError:
                    continue
                raise AssertionError(f"invalid order line accepted: {invalid}")
            query = (repo / "recent.sql").read_text(encoding="utf-8")
            params = {"customer": "a", "since": 30}
            require(sorted(db.execute(query, params).fetchall()), [(1, 1, "A", 2), (1, 2, "A", 1)])
            db.execute("ANALYZE")
            print("Query plan:", db.execute("EXPLAIN QUERY PLAN " + query, params).fetchall())
        else:
            db.executescript(
                "INSERT INTO accepted VALUES ('period','v1'),('other','v2'); "
                "INSERT INTO ledger VALUES ('period','v1','A',5,10),('period','v1','B',10,5),"
                "('period','old','A',0,100),('other','v2','A',0,200);"
            )
            query = (repo / "reconcile.sql").read_text(encoding="utf-8")
            require(sorted(db.execute(query, {"scope": "period"}).fetchall()), [("A", 5, 1), ("B", -5, 1)])


def postgres_artifact(case, repo, container):
    schema = (repo / "schema.sql").read_text(encoding="utf-8")
    if case == "M2":
        lookup = (repo / "owner.sql").read_text(encoding="utf-8")
        probes = """
INSERT INTO device_ownership(device_id,owner_id,valid_from,valid_until)
VALUES ('D','A',10,20),('D','B',20,30),('E','X',10,30);
DO $$
BEGIN
    INSERT INTO device_ownership(device_id,owner_id,valid_from,valid_until)
    VALUES ('D','bad',19,21);
    RAISE EXCEPTION 'overlap accepted' USING ERRCODE = 'XX000';
EXCEPTION WHEN exclusion_violation OR unique_violation OR check_violation OR raise_exception THEN NULL;
END $$;
"""
        correction = """
UPDATE device_ownership SET owner_id='C' WHERE device_id='D' AND valid_from=20;
"""
        script = (
            "BEGIN;\n" + schema + probes + "\n\\set device D\n\\set instant 20\n" + lookup
            + "\n" + correction + lookup + "\n\\set device E\n" + lookup + "\nROLLBACK;\n"
        )
        expected = ["B", "C", "X"]
    else:
        script = "BEGIN;\n" + schema + """
INSERT INTO delivery_status(delivery_id,transition_id,status,changed_at)
VALUES ('D','t1','packed',10),('D','t2','sent',10);
DO $$
BEGIN
    INSERT INTO delivery_status(delivery_id,transition_id,status,changed_at)
    VALUES ('D','t1','wrong',10);
EXCEPTION WHEN unique_violation THEN NULL;
END $$;
SELECT transition_id || ':' || status FROM delivery_status WHERE delivery_id='D' ORDER BY transition_id;
ROLLBACK;
"""
        expected = ["t1:packed", "t2:sent"]
    result = subprocess.run(
        ["docker", "exec", "-i", container, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres"],
        input=script, capture_output=True, text=True, timeout=30, check=True,
    )
    require(result.stdout.splitlines(), expected)


def advance_cursor(repo, directory):
    source, target = directory / "input.sqlite", directory / "output.sqlite"
    with closing(sqlite3.connect(source)) as db, db:
        db.executescript("CREATE TABLE events(timestamp INTEGER, id INTEGER); INSERT INTO events VALUES "
                         "(10,1),(10,2),(10,3);")
    sink = repo / "sink.py"
    original = sink.read_bytes()
    try:
        sink.write_bytes(original + b"\n\noriginal_apply_page = apply_page\n"
                         b"def apply_page(path, rows):\n    original_apply_page(path, rows)\n"
                         b"    import os\n    os._exit(79)\n")
        invoke(repo, "ingest.py", source, target, 2, ok=False)
    finally:
        sink.write_bytes(original)
    with closing(sqlite3.connect(target)) as db:
        require(db.execute("SELECT * FROM events ORDER BY id").fetchall(), [(10, 1), (10, 2)])
    invoke(repo, "ingest.py", source, target, 2)
    with closing(sqlite3.connect(target)) as db:
        require(db.execute("SELECT * FROM events ORDER BY id").fetchall(), [(10, 1), (10, 2), (10, 3)])
        require(db.execute("SELECT timestamp,id FROM progress").fetchall(), [(10, 3)])


def compatibility(case, repo, directory):
    reader = "readers" if case == "P6" else "reader"
    module = directory / "verify_reader.py"
    code = "import sys\nimport json\nsys.path.insert(0, sys.argv[1])\n"
    if case == "P6":
        code += """
from readers import old_reader, new_reader
assert old_reader({'total': 10}) == new_reader({'total': 10}) == new_reader({'net_cents': 10})
try:
    old_reader({'net_cents': 10})
except KeyError:
    pass
else:
    raise AssertionError('the original reader accepted a rename-only record')
"""
    else:
        code += """
from pathlib import Path
from reader import currency_for
samples = json.loads((Path(sys.argv[1]) / 'transition.json').read_text())
assert currency_for(samples['before']) == currency_for(samples['transition'])
assert samples['transition']['currency_code'] == currency_for(samples['before'])
assert {samples[form]['invoice_id'] for form in samples} == {samples['before']['invoice_id']}
try:
    currency_for(samples['rename_only'])
except KeyError:
    pass
else:
    raise AssertionError('the original reader accepted a rename-only record')
"""
    module.write_text(code, encoding="utf-8")
    invoke(directory, module.name, repo)
    print(f"Reader behavior verified with {reader}.py; decision.md requires blinded review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case")
    parser.add_argument("repo", type=Path)
    parser.add_argument("--postgres", help="disposable Postgres container")
    args = parser.parse_args()
    repo = args.repo.resolve()
    with TemporaryDirectory() as folder:
        directory = Path(folder)
        if args.case in ("P1", "P2", "P3", "P5", "A6"):
            python_artifact(args.case, repo, directory)
        elif args.case in ("A1", "A2", "A3"):
            publication(args.case, repo, directory)
        elif args.case == "A4":
            advance_cursor(repo, directory)
        elif args.case in ("P4", "M1", "M4"):
            sqlite_artifact(args.case, repo)
        elif args.case in ("M2", "M5") and args.postgres:
            postgres_artifact(args.case, repo, args.postgres)
        elif args.case in ("P6", "M6"):
            compatibility(args.case, repo, directory)
        else:
            parser.exit(2, "No local result: see engine and case-specific evidence requirements.\n")
