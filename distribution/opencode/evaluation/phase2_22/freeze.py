"""Validate the input lock and emit path-free controller provenance."""

import argparse
import hashlib
import json
from pathlib import Path
import random
import sqlite3
import subprocess
import sys


AUDITED = "241e3242b23df2648cb7864ed178dc629c96a85c"
ARCHIVE = "9d93b6621143594940434fa94031d31bb7f79f55033d261172c88dce6593355d"
MANDATE = "753de84037e17b0df710a0c5ae31091e30827083dfaDE76ad6c81d10eb9b1f76".lower()
ORDER_SEED = 220241
SKILL = "catalog/data-engineering/skills/sql-business-grain-reconciliation"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def collect(args):
    if sha(args.zip.read_bytes()) != ARCHIVE or sha(args.mandate.read_bytes()) != MANDATE:
        raise ValueError("the supplied archive or mandate differs from the attachment lock")
    sys.path.insert(0, str(args.package.resolve()))
    from bench import path_hashes, snapshot

    def git(*parts):
        return subprocess.check_output(("git", *parts), cwd=args.repo)

    if git("rev-parse", "HEAD").decode().strip() != AUDITED:
        raise ValueError("the source checkout is not the audited revision")
    tracked = git("status", "--porcelain=v1", "--untracked-files=no")
    if tracked:
        raise ValueError("the audited checkout has tracked changes")
    package = path_hashes()
    frozen = {
        "distribution/opencode/evaluation/reconciliation/" + name: "frozen/" + name
        for name in ("CONTRACT.md", "schema.sql", "verify.py", "oracle.py", "fixtures.py")
    }
    frozen[SKILL + "/reference.sql"] = "frozen/reference.sql"
    audited_hashes = {}
    for source, packaged in frozen.items():
        audited_hashes[source] = sha(git("show", f"HEAD:{source}"))
        if audited_hashes[source] != package[packaged]:
            raise ValueError("package bytes differ from the audited file: " + source)
    for path in ("SKILL.md", "metadata.json", "googlesql.md", "provenance.md"):
        source = SKILL + "/" + path
        audited_hashes[source] = sha(git("show", f"HEAD:{source}"))
    for source in (
        "distribution/opencode/evaluation/reconciliation/run.py",
        "distribution/opencode/evaluation/reconciliation/acceptance.json",
        "distribution/opencode/evaluation/evidence.py",
        "docs/routing-guide.md",
        "scripts/sync.py",
    ):
        audited_hashes[source] = sha(git("show", f"HEAD:{source}"))

    assignments = {}
    for state_path, arm, count in ((args.enabled, "enabled", 24), (args.core, "core", 12)):
        state = json.loads(state_path.read_bytes())
        if state["commit"] != AUDITED or state["controller"] != package or len(state["runs"]) != count:
            raise ValueError("unfrozen or incomplete arm: " + arm)
        for row in state["runs"]:
            label = f"{row['arm']}/{row['rep']}/{row['case']}"
            if row["arm"] != arm or label in assignments:
                raise ValueError("duplicate or misplaced assignment: " + label)
            project = Path(row["path"])
            hashes = snapshot(project)
            if hashes != row["initial"]:
                raise ValueError("prepared project has changed: " + label)
            assignments[label] = {
                "treeSha256": sha(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()),
                "sqlSha256": hashes["reconcile.sql"],
                "projectionSha256": hashes[".destack/lock.json"],
                "configSha256": hashes["opencode.json"],
            }
    order = sorted(assignments)
    random.Random(ORDER_SEED).shuffle(order)
    return {
        "auditedCommit": AUDITED,
        "auditedTree": git("rev-parse", "HEAD^{tree}").decode().strip(),
        "archiveSha256": ARCHIVE,
        "mandateSha256": MANDATE,
        "controllerFiles": package,
        "auditedFiles": audited_hashes,
        "assignments": assignments,
        "blindOrderSeed": ORDER_SEED,
        "blindOrder": order,
        "python": sys.version.split()[0],
        "sqlite": sqlite3.sqlite_version,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("zip", "mandate", "package", "repo", "enabled", "core", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    result = collect(args)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    main()
