"""Materialize the frozen consumer projects; never call a model."""

import argparse
from importlib import import_module
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import polars as pl


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "distribution/opencode/evaluation"))
rf = import_module("evaluate")


SKILLS = {"P": "python-tabular-pipelines", "A": "atomic-job-publication", "M": "data-modeling"}
ADJACENT = {
    "P6": "data-contract-evolution",
    "A4": "incremental-load-boundaries",
    "M4": "sql-business-grain-reconciliation",
    "M6": "data-contract-evolution",
}
PREFIX = "data-engineering.skill."
FROZEN = "d21705efffdbe9e22065fc0e04c9c015f3ad6eb0"
ROUTING = "470cd13a5611d435e542d8a3f93b93f317703dbf"
ROUTING_PATH = "catalog/core/skills/destack-mode/SKILL.md"

FILES = {
    "P1": {"pyproject.toml": '[project]\nname="shop-summary"\nversion="0.1.0"\nrequires-python=">=3.11"\n'},
    "P2": {
        "pyproject.toml": '[project]\nname="returns-summary"\nversion="0.1.0"\nrequires-python=">=3.11"\n'
        'dependencies=["pandas==2.2.3", "pyarrow==19.0.1"]\n',
        "sales.py": """from pathlib import Path

import pandas as pd


def load_sales(path: Path) -> pd.DataFrame:
    frame = pd.read_parquet(path)
    required = {"shop", "kind", "cents"}
    if missing := required.difference(frame.columns):
        raise ValueError(f"missing sales columns: {sorted(missing)}")
    return frame
""",
    },
    "P3": {
        "exporter.py": """import os

import polars as pl


def export(frame: pl.DataFrame) -> None:
    frame.write_excel(os.environ["STOCK_OUTPUT"])
""",
    },
    "P4": {
        "schema.sql": """CREATE TABLE shipments (id INTEGER PRIMARY KEY, lookup_id INTEGER);
CREATE TABLE labels (id INTEGER PRIMARY KEY, label TEXT NOT NULL);
""",
        "view.sql": """CREATE VIEW shipment_report AS
SELECT shipments.id AS shipment_id, labels.label
FROM shipments JOIN labels ON labels.id = shipments.lookup_id;
""",
    },
    "P5": {"daily.py": ""},
    "P6": {
        "readers.py": """def old_reader(row):
    return row["total"]


def new_reader(row):
    return row["net_cents"] if "net_cents" in row else row["total"]
""",
    },
    "A4": {
        "sink.py": """from contextlib import closing
import sqlite3


def apply_page(path, rows):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS events (timestamp INTEGER, id INTEGER PRIMARY KEY)")
        db.executemany("INSERT OR REPLACE INTO events VALUES (?, ?)", rows)
""",
        "ingest.py": """def page(db, timestamp, limit):
    return db.execute(
        "SELECT timestamp, id FROM events WHERE timestamp > ? ORDER BY timestamp, id LIMIT ?",
        (timestamp, limit),
    ).fetchall()
""",
    },
    "A6": {"events.py": "def reduce_events(events):\n    return {}\n"},
    "M4": {
        "schema.sql": """CREATE TABLE accepted (
    scope TEXT NOT NULL, delivery TEXT NOT NULL, PRIMARY KEY (scope, delivery)
);
CREATE TABLE ledger (
    scope TEXT, delivery TEXT, account TEXT, expected INTEGER, reported INTEGER
);
""",
    },
    "M6": {
        "fields.md": "# Invoice record\n\nOne record per invoice, keyed by `invoice_id`.\n"
        "`currency` is the existing ISO currency code. The replacement field is `currency_code`.\n",
        "reader.py": "def currency_for(record):\n    return record['currency']\n",
    },
}

RULES = [
    {"action": action, "resource": pattern, "effect": effect}
    for action, pattern, effect in [
        ("external_directory", "*", "deny"), ("shell", "*", "deny"),
        ("shell", "git status --short", "allow"), ("shell", "git diff --check", "allow"),
        ("shell", "python -B .destack/managed/scripts/discover_skills.py", "allow"),
        ("edit", ".destack/**", "deny"), ("edit", "consumer.json", "deny"),
        ("edit", "AGENTS.md", "deny"), ("edit", "opencode.json", "deny"),
        ("subagent", "*", "deny"), ("webfetch", "*", "deny"), ("websearch", "*", "deny"),
    ]
]
CONFIG = {
    "skills": [".destack/managed/core/skills"],
    "warming": {"enabled": False},
    "agents": {"build": {"permissions": RULES}},
    "policies": [
        {"action": "mcp.use", "resource": "*", "effect": "deny"},
        {"action": "plugin.use", "resource": "*", "effect": "deny"},
        {"action": "skill.use", "resource": "*", "effect": "deny"},
        {"action": "skill.use", "resource": "destack-mode", "effect": "allow"},
        {"action": "tool.use", "resource": "external_directory:*", "effect": "deny"},
        {"action": "tool.use", "resource": "subagent:*", "effect": "deny"},
    ],
}


def public_files(case, target):
    for name, text in FILES.get(case, {}).items():
        (target / name).write_text(text, encoding="utf-8")
    if case in ("P3", "P5"):
        dependencies = '"polars==1.38.1"'
        if case == "P3":
            dependencies += ', "xlsxwriter==3.2.2"'
        (target / "pyproject.toml").write_text(
            f'[project]\nname="{target.name}"\nversion="0.1.0"\nrequires-python=">=3.11"\n'
            f'dependencies=[{dependencies}]\n',
            encoding="utf-8",
        )
    data = {
        "P1": {"shop": ["N"], "state": ["settled"], "amount_cents": [31]},
        "P2": {"shop": ["H", "H"], "kind": ["return", "sale"], "cents": [-4, 5]},
        "P3": {"sku": ["L"], "units": [3], "active": [True], "description": ["Stock"]},
        "P6": {"total": [18]},
    }
    if case in data:
        pl.DataFrame(data[case]).write_parquet(target / "sample.parquet")


def project(repo, source, case, slug, card, on):
    repo.mkdir(parents=True)
    public_files(case, repo)
    manifest = json.loads((source / "distribution/consumer.example.json").read_bytes())
    manifest["profile"] = "core+data-engineering"
    common = [ADJACENT[case]] if case in ADJACENT else []
    domain = common + ([SKILLS[case[0]]] if on else [])
    manifest["selected_ids"] += [PREFIX + skill for skill in domain]
    rf.write_json(repo / "consumer.json", manifest)
    rf.write_json(repo / "opencode.json", CONFIG)
    governance = (source / "distribution/consumer-AGENTS.md").read_text(encoding="utf-8")
    marker = "<!-- Add this repository's contract, scope and acceptance commands here. -->"
    (repo / "AGENTS.md").write_text(
        governance.replace("# Project", "# " + slug, 1).replace(marker, card["contract"] + "\n"),
        encoding="utf-8",
    )
    for mode in ("apply", "check"):
        rf.required(source, sys.executable, "-B", "scripts/sync.py", mode, "--consumer", str(repo))
    found = json.loads(rf.required(repo, sys.executable, "-B", ".destack/managed/scripts/discover_skills.py"))
    if {row["id"] for row in found} != {PREFIX + skill for skill in domain}:
        raise RuntimeError(f"unexpected projected domain skills for {case}")
    rf.required(repo, "git", "init", "-q")
    rf.required(repo, "git", "add", "-f", ".")
    rf.required(repo, "git", "-c", "user.name=Project", "-c", "user.email=project@example.invalid",
                "-c", "core.hooksPath=.git/no-hooks", "-c", "commit.gpgsign=false", "commit", "-qm",
                "Initial project")
    return {
        "repo": str(repo),
        "fixtureCommit": rf.required(repo, "git", "rev-parse", "HEAD"),
        "lock": rf.digest(repo / ".destack/lock.json"),
        "skills": sorted(domain),
    }


def prepare(projects, record):
    source_commit = rf.required(ROOT, "git", "rev-parse", "HEAD")
    if rf.required(ROOT, "git", "status", "--porcelain"):
        raise RuntimeError("prepare from a clean commit")
    if rf.required(ROOT, "git", "rev-parse", "HEAD:reports/data-engineering-skills/cases.md") != FROZEN:
        raise RuntimeError("the frozen corpus differs")
    if rf.required(ROOT, "git", "rev-parse", f"{ROUTING}:{ROUTING_PATH}") != rf.required(
        ROOT, "git", "rev-parse", f"HEAD:{ROUTING_PATH}"
    ):
        raise RuntimeError("routing source differs from approved main")
    cards = json.loads((HERE / "projects.json").read_bytes())
    if set(cards) != {f"{prefix}{number}" for prefix in SKILLS for number in range(1, 7)}:
        raise RuntimeError("expected six cards for each capability")
    archive = subprocess.check_output(["git", "archive", "--format=zip", "HEAD"], cwd=ROOT)
    runs = []
    projects.mkdir()
    with TemporaryDirectory(dir=projects.parent, prefix="destack-projection-") as folder:
        source = Path(folder)
        with ZipFile(BytesIO(archive)) as bundle:
            bundle.extractall(source)
        for slug in SKILLS.values():
            relative = f"catalog/data-engineering/skills/{slug}/metadata.json"
            meta = json.loads((source / relative).read_bytes())
            if meta["status"] != "draft":
                raise RuntimeError(f"expected draft: {slug}")
            meta["status"] = "pilot"
            rf.write_json(source / relative, meta)
        for index, (case, card) in enumerate(cards.items(), 1):
            for repetition in (1, 2):
                order = (False, True) if (index + repetition) % 2 == 0 else (True, False)
                pair = []
                for on in order:
                    repo = projects / f"{len(runs) + 1:03d}" / card["name"]
                    trial = project(repo, source, case, card["name"], card, on)
                    trial.update(case=case, repetition=repetition, on=on, request=card["request"])
                    runs.append(trial)
                    pair.append(rf.snapshot(repo))
                excluded = {
                    "consumer.json", ".destack/lock.json",
                    f".destack/managed/data-engineering/skills/{SKILLS[case[0]]}/",
                }
                if any(
                    not any(path == prefix or prefix.endswith("/") and path.startswith(prefix)
                            for prefix in excluded)
                    for path in rf.changed(*pair)
                ):
                    raise RuntimeError(f"unintended pair difference: {case}")
    if len(runs) != 72:
        raise RuntimeError("expected 72 assignments")
    with record.open("x", encoding="utf-8") as stream:
        json.dump({"source": source_commit, "routing": ROUTING, "corpus": FROZEN,
                   "timeLimitSecondsPerSession": 300, "assignments": runs}, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", type=Path)
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    if args.record.resolve().is_relative_to(args.projects.resolve()):
        parser.error("the operator record must be outside the consumer projects")
    prepare(args.projects.resolve(), args.record.resolve())
