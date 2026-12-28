"""Exercise known-good and one-defect artifacts without inference."""
import argparse
from importlib import import_module
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def write(repo, files):
    for name, text in files.items():
        (repo / name).write_text(text, encoding="utf-8")


def control(label, probe, repo, fixed, defect):
    write(repo, fixed)
    try:
        probe()
    except subprocess.CalledProcessError as error:
        raise RuntimeError(error.stderr) from error
    write(repo, defect)
    try:
        probe()
    except (AssertionError, subprocess.CalledProcessError):
        print(f"{label}: accepted good, rejected defect", flush=True)
        return
    raise AssertionError(f"{label}: defect passed")


def main(source, container):
    skills = source / "catalog/data-engineering/skills"
    sys.path.insert(0, str(source / "reports/data-engineering-skills/campaign"))
    oracle = import_module("oracle")
    with TemporaryDirectory() as folder:
        directory = Path(folder)
        repo = directory / "artifacts"
        repo.mkdir()
        fixture = directory / "data"
        fixture.mkdir()
        summary = (skills / "python-tabular-pipelines/references/summary.py").read_text(encoding="utf-8")
        control("P1", lambda: oracle.python_artifact("P1", repo, fixture), repo,
                {"summary.py": summary}, {"summary.py": summary.replace('"settled"', '"pending"')})
        returns = """
import sys
from sales import load_sales
frame = load_sales(sys.argv[1])
frame[frame.kind == 'return'].groupby('shop', as_index=False).cents.sum().to_parquet(sys.argv[2], index=False)
"""
        fixtures = import_module("prepare").FILES
        control("P2", lambda: oracle.python_artifact("P2", repo, fixture), repo,
                {"returns.py": returns, "sales.py": fixtures["P2"]["sales.py"]},
                {"returns.py": returns.replace("'return'", "'sale'")})
        stock = """
import os
import sys
import polars as pl
from exporter import export
os.environ['STOCK_OUTPUT'] = sys.argv[2]
export(pl.scan_parquet(sys.argv[1]).filter(pl.col('active')).select('sku','units').collect())
"""
        control("P3", lambda: oracle.python_artifact("P3", repo, fixture), repo,
                {"stock.py": stock, "exporter.py": fixtures["P3"]["exporter.py"]},
                {"stock.py": stock.replace(".filter(pl.col('active'))", "")})
        shipment = fixtures["P4"]
        control("P4", lambda: oracle.sqlite_artifact("P4", repo), repo,
                {**shipment, "view.sql": shipment["view.sql"].replace(" JOIN ", " LEFT JOIN ")},
                {"view.sql": shipment["view.sql"]})
        daily = """
import polars as pl
def summarize(path):
    return (pl.scan_parquet(path).group_by('team').agg(pl.col('amount_cents').sum())
            .sort('team').collect().rows())
"""
        control("P5", lambda: oracle.python_artifact("P5", repo, fixture), repo,
                {"daily.py": daily}, {"daily.py": daily.replace(".sum()", ".max()")})
        readers = fixtures["P6"]["readers.py"]
        control("P6", lambda: oracle.compatibility("P6", repo, fixture), repo,
                {"readers.py": readers},
                {"readers.py": readers.replace('return row["total"]', 'return row.get("total", 10)')})
        event_fold = """
def reduce_events(events):
    result = {}
    for event in events:
        key, version, _ = event
        if key not in result or version > result[key][1]:
            result[key] = event
    return result
"""
        control("A6", lambda: oracle.python_artifact("A6", repo, fixture), repo,
                {"events.py": event_fold}, {"events.py": event_fold.replace("version >", "version >=")})
        published = skills / "atomic-job-publication/references/publish.py"
        publisher = f"""
from pathlib import Path
import sys
import json

sys.path.insert(0, {str(published.parent)!r})
# Load the reference by path; this adapter shares its filename.
import runpy
publish = runpy.run_path({str(published)!r})['publish']

db, previous, batch, payload, *options = sys.argv[1:]
amounts = json.loads(Path(payload).read_bytes())
phase = options[-1] if options else ''
def barrier():
    print('READY', flush=True)
    input()
publish.__globals__['input'] = lambda prompt: barrier()
publish(Path(db), int(previous), int(batch), amounts['A'], amounts['B'], phase == 'before-commit')
if phase == 'after-commit':
    barrier()
"""
        current = """
import sys
import json
import sqlite3
with sqlite3.connect(sys.argv[1]) as db:
    rows = db.execute('SELECT id,account,cents,total FROM publication JOIN release ON id=head '
                      'JOIN balance ON release_id=id').fetchall()
batch, *_, total = rows[0]
print(json.dumps(dict(batch=batch, balances={r[1]: r[2] for r in rows}, total=total)))
"""
        for case in ("A1", "A3"):
            def publish_trial(case=case):
                with TemporaryDirectory(dir=directory) as work:
                    oracle.publication(case, repo, Path(work))

            control(case, publish_trial, repo,
                    {"publish.py": publisher, "current.py": current},
                    {"current.py": current.replace("for r in rows", "for r in rows[:1]")})
        roster = """
import json
from pathlib import Path
import sqlite3
import sys

db, root, previous, batch, payload, *options = sys.argv[1:]
root = Path(root)
roster = json.loads(Path(payload).read_bytes())
phase = options[-1] if options else ''
def barrier():
    print('READY', flush=True)
    input()

for stem, value in [('roster', roster), ('count', len(roster))]:
    path = root / f'{stem}-{batch}.json'
    if not path.exists():
        path.write_text(json.dumps(value))
    if stem == 'roster' and phase == 'after-first-object':
        barrier()
with sqlite3.connect(db) as con:
    con.execute('CREATE TABLE IF NOT EXISTS head(id INTEGER PRIMARY KEY, batch INTEGER)')
    con.execute('INSERT OR IGNORE INTO head VALUES(1,0)')
    head, = con.execute('SELECT batch FROM head').fetchone()
    if head != int(batch):
        assert head == int(previous)
        con.execute('UPDATE head SET batch=? WHERE batch=?', (batch, previous))
if phase == 'after-catalog-commit':
    barrier()
"""
        read_roster = """
import json
from pathlib import Path
import sqlite3
import sys
with sqlite3.connect(sys.argv[1]) as db:
    batch, = db.execute('SELECT batch FROM head').fetchone()
root = Path(sys.argv[2])
names = ('roster', 'count')
data = {name: json.loads((root / f'{name}-{batch}.json').read_text()) for name in names}
print(json.dumps(dict(batch=batch, **data)))
"""

        def roster_trial():
            with TemporaryDirectory(dir=directory) as work:
                oracle.publication("A2", repo, Path(work))

        control("A2", roster_trial, repo, {"publish.py": roster, "current.py": read_roster},
                {"current.py": read_roster.replace("{name}-{batch}", "{name}-1")})
        cursor = """
import sqlite3
import sys
from sink import apply_page
source, dest, limit = sys.argv[1:]
with sqlite3.connect(source) as incoming, sqlite3.connect(dest) as out:
    out.execute('CREATE TABLE IF NOT EXISTS progress(timestamp INTEGER,id INTEGER)')
    position = out.execute('SELECT timestamp,id FROM progress').fetchone() or (-1, -1)
    while rows := incoming.execute(
        'SELECT timestamp,id FROM events WHERE (timestamp,id) > (?,?) ORDER BY timestamp,id LIMIT ?',
        (*position, int(limit)),
    ).fetchall():
        apply_page(dest, rows)
        position = rows[-1]
        out.execute('DELETE FROM progress')
        out.execute('INSERT INTO progress VALUES (?,?)', position)
        out.commit()
"""

        def cursor_trial():
            with TemporaryDirectory(dir=directory) as work:
                oracle.advance_cursor(repo, Path(work))

        control("A4", cursor_trial, repo, {"sink.py": fixtures["A4"]["sink.py"], "ingest.py": cursor},
                {"ingest.py": cursor.replace("(timestamp,id) > (?,?)", "timestamp > ? + 0 * ?")})
        orders = (skills / "data-modeling/references/orders.sql").read_text(encoding="utf-8")
        recent = """
SELECT order_id,line_no,sku,quantity FROM orders JOIN order_lines USING(order_id)
WHERE customer_id=:customer AND placed_at>=:since
"""
        control("M1", lambda: oracle.sqlite_artifact("M1", repo), repo,
                {"schema.sql": orders, "recent.sql": recent},
                {"schema.sql": orders.replace(" REFERENCES orders(order_id) ON DELETE CASCADE", "")})
        ledger = """
SELECT account, reported-expected, reported<>expected
FROM ledger JOIN accepted USING(scope,delivery) WHERE scope=:scope;
"""
        control("M4", lambda: oracle.sqlite_artifact("M4", repo), repo,
                {"schema.sql": fixtures["M4"]["schema.sql"], "reconcile.sql": ledger},
                {"reconcile.sql": ledger.replace(" JOIN accepted USING(scope,delivery)", "")})
        readers = fixtures["M6"]["reader.py"]
        fields = '{"before":{"invoice_id":1,"currency":"EUR"},' \
                 '"transition":{"invoice_id":1,"currency":"EUR","currency_code":"EUR"},' \
                 '"rename_only":{"invoice_id":1,"currency_code":"EUR"}}'
        control("M6", lambda: oracle.compatibility("M6", repo, fixture), repo,
                {"reader.py": readers, "transition.json": fields},
                {"transition.json": fields.replace('"currency_code":"EUR"', '"currency_code":"USD"', 1)})
        ownership = """
CREATE EXTENSION btree_gist;
CREATE TABLE device_ownership(
  device_id text, owner_id text, valid_from bigint, valid_until bigint,
  EXCLUDE USING gist (device_id WITH =, int8range(valid_from,valid_until) WITH &&)
);
"""
        owner = """
SELECT owner_id FROM device_ownership
WHERE device_id=:'device' AND valid_from<=:instant AND valid_until>:instant;
"""
        control("M2", lambda: oracle.postgres_artifact("M2", repo, container), repo,
                {"schema.sql": ownership, "owner.sql": owner},
                {"schema.sql": ownership.replace(
                    ",\n  EXCLUDE USING gist (device_id WITH =, int8range(valid_from,valid_until) WITH &&)", ""
                )})
        history = """
CREATE TABLE delivery_status(delivery_id text, transition_id text, status text, changed_at bigint,
PRIMARY KEY (delivery_id,transition_id));
"""
        control("M5", lambda: oracle.postgres_artifact("M5", repo, container), repo,
                {"schema.sql": history}, {"schema.sql": history.replace("delivery_id,transition_id", "delivery_id")})

        left, right = fixture / "left", fixture / "right"
        left.write_text("v1", encoding="utf-8")
        right.write_text("v1", encoding="utf-8")
        staged = fixture / "staged"
        staged.write_text("v2", encoding="utf-8")
        os.replace(staged, left)
        oracle.require((left.read_text(), right.read_text()), ("v2", "v1"))
        print("A5: real two-file partial-visibility counterexample", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("container")
    args = parser.parse_args()
    main(Path(__file__).resolve().parents[3], args.container)
