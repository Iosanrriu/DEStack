import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from queue import Queue
from threading import Thread

import polars as pl


SKILLS = Path(__file__).resolve().parents[2] / "catalog/data-engineering/skills"
SUMMARY = SKILLS / "python-tabular-pipelines/references/summary.py"
PUBLISH = SKILLS / "atomic-job-publication/references/publish.py"
ORDERS = SKILLS / "data-modeling/references/orders.sql"


class ExampleChecks(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.database = self.directory / "releases.sqlite"

    def test_summary_reads_multiple_inputs_and_round_trips_types(self):
        sales = pl.DataFrame(
            {
                "shop": ["A", "A", "A", "B"],
                "state": ["settled", "settled", "pending", "settled"],
                "amount_cents": [12, -2, 500, None],
            }
        )
        schema = {"shop": pl.String, "net_cents": pl.Int64}
        first, second, output = (self.directory / f"{name}.parquet" for name in ("a", "b", "out"))
        for rows, expected in ((sales, [("A", 10)]), (sales.clear(), [])):
            rows[:1].write_parquet(first)
            rows[1:].write_parquet(second)
            subprocess.run(
                [sys.executable, "-B", str(SUMMARY), str(output), str(first), str(second)],
                check=True,
                timeout=15,
            )
            result = pl.read_parquet(output)
            self.assertEqual(result.schema, schema)
            self.assertEqual(result.rows(), expected)

        sales.drop("state").write_parquet(second)
        invalid = subprocess.run(
            [sys.executable, "-B", str(SUMMARY), str(output), str(second)],
            capture_output=True,
            timeout=15,
        )
        self.assertNotEqual(invalid.returncode, 0)

    def publisher(self, previous, batch, a, b, *options):
        return [
            sys.executable, "-B", str(PUBLISH), str(self.database),
            str(previous), str(batch), str(a), str(b), *options,
        ]

    def paused_publisher(self, phase, previous, batch, a, b):
        child = self.enterContext(subprocess.Popen(
            self.publisher(previous, batch, a, b, "--pause", phase),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ))
        self.addCleanup(child.kill)
        lines = Queue()
        Thread(target=lambda: lines.put(child.stdout.readline()), daemon=True).start()
        message = "Prepared" if phase == "before-commit" else "Durable"
        self.assertTrue(lines.get(timeout=10).startswith(message))
        return child

    def published_state(self):
        with closing(sqlite3.connect(self.database)) as reader:
            visible = reader.execute(
                """
                SELECT release.id, balance.account, balance.cents, release.total
                FROM publication JOIN release ON release.id = publication.head
                JOIN balance ON balance.release_id = release.id
                ORDER BY balance.account
                """
            ).fetchall()
            releases = reader.execute("SELECT id FROM release ORDER BY id").fetchall()
            amounts = reader.execute(
                "SELECT release_id, account, cents FROM balance ORDER BY release_id, account"
            ).fetchall()
        return visible, releases, amounts

    def test_kill_and_retry_on_both_sides_of_commit(self):
        first = self.publisher(0, 1, 2, 3)
        next_batch = self.publisher(1, 2, 7, -1)
        subprocess.run(first, check=True, timeout=15)
        old = ([(1, "A", 2, 5), (1, "B", 3, 5)], [(1,)], [(1, "A", 2), (1, "B", 3)])
        new = (
            [(2, "A", 7, 6), (2, "B", -1, 6)],
            [(1,), (2,)],
            [(1, "A", 2), (1, "B", 3), (2, "A", 7), (2, "B", -1)],
        )
        self.assertEqual(self.published_state(), old)

        interrupted = self.paused_publisher("before-commit", 1, 2, 7, -1)
        self.assertEqual(self.published_state(), old)
        interrupted.kill()
        self.assertNotEqual(interrupted.wait(timeout=10), 0)
        self.assertEqual(self.published_state(), old)

        lost_ack = self.paused_publisher("after-commit", 1, 2, 7, -1)
        self.assertEqual(self.published_state(), new)
        lost_ack.kill()
        self.assertNotEqual(lost_ack.wait(timeout=10), 0)
        for command in (next_batch, next_batch, first):
            subprocess.run(command, check=True, timeout=15)
            self.assertEqual(self.published_state(), new)

        reused_id = subprocess.run(
            self.publisher(1, 2, -1, 7), capture_output=True, timeout=15
        )
        self.assertNotEqual(reused_id.returncode, 0)
        self.assertEqual(self.published_state(), new)

        with closing(sqlite3.connect(self.database)) as reader, reader:
            reader.execute("DELETE FROM balance WHERE release_id = 2 AND account = 'B'")
        self.assertNotEqual(self.published_state(), new)

    def test_competing_writer_cannot_replace_winner(self):
        subprocess.run(self.publisher(0, 1, 2, 3), check=True, timeout=15)
        winner = self.paused_publisher("before-commit", 1, 2, 7, -1)
        loser = self.enterContext(subprocess.Popen(
            self.publisher(1, 3, 90, 80), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        ))
        self.addCleanup(loser.kill)
        with self.assertRaises(subprocess.TimeoutExpired):
            loser.wait(timeout=0.5)
        _, errors = winner.communicate("\n", timeout=10)
        self.assertEqual(winner.returncode, 0, errors)
        _, errors = loser.communicate(timeout=10)
        self.assertEqual(loser.returncode, 1)
        self.assertIn("previous release is no longer current", errors)
        self.assertEqual(
            self.published_state(),
            (
                [(2, "A", 7, 6), (2, "B", -1, 6)],
                [(1,), (2,)],
                [(1, "A", 2), (1, "B", 3), (2, "A", 7), (2, "B", -1)],
            ),
        )

    def test_order_identity_retention_and_access_path(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(ORDERS.read_text(encoding="utf-8"))
            db.executemany(
                "INSERT INTO orders VALUES (?, ?, ?)",
                [(1, "C", 40), (2, "C", 10)]
                + [(number, f"other-{number % 50}", number) for number in range(3, 10_003)],
            )
            db.executemany(
                "INSERT INTO order_lines VALUES (?, ?, ?, ?)",
                [(1, 1, "A", 2), (1, 2, "A", 1), (2, 1, "Z", 5)],
            )
            for invalid in ((1, 1, "B", 1), (99_999, 1, "B", 1), (1, 3, "B", 0)):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO order_lines VALUES (?, ?, ?, ?)", invalid)
            db.execute("ANALYZE")
            query = """
                SELECT order_lines.line_no, sku, quantity
                FROM orders JOIN order_lines USING (order_id)
                WHERE customer_id = ? AND placed_at >= ?
                ORDER BY placed_at, order_lines.line_no
                """
            self.assertEqual(db.execute(query, ("C", 30)).fetchall(), [(1, "A", 2), (2, "A", 1)])
            plan = db.execute("EXPLAIN QUERY PLAN " + query, ("C", 30)).fetchall()
            self.assertTrue(any("SEARCH orders " in row[3] for row in plan), plan)
            db.execute("DELETE FROM orders WHERE order_id = 2")
            self.assertEqual(db.execute("SELECT order_id FROM order_lines").fetchall(), [(1,), (1,)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
