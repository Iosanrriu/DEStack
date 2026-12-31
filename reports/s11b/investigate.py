"""Read-only comparison of pinned Batch 2 behavior against isolated S11B replay."""
import argparse
import ast
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from controls import artifacts
from freeze import CAMPAIGN, POSTGRES, SOURCE, blob, json_bytes
from grade import oracle_v2


def baseline():
    names = {"require", "invoke", "paused", "publication", "postgres_artifact"}
    tree = ast.parse(blob(SOURCE, CAMPAIGN + "/oracle.py"))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    namespace = dict(Path=Path, Queue=Queue, Thread=Thread, json=json, subprocess=subprocess, sys=sys)
    exec(compile(ast.Module(body=functions, type_ignores=[]), "pinned Batch 2 oracle", "exec"), namespace)
    return namespace


def red():
    old = baseline()
    controls = {(item.case, item.name): item.files for item in artifacts()}
    observed = {}
    for name in ("good", "string_batch"):
        with TemporaryDirectory(prefix="s11b-red-") as folder:
            root = Path(folder)
            for path, text in controls["A3", name].items():
                (root / path).write_bytes(text.encode())
            old["publication"]("A3", root, root)
            observed[f"A3:{name}"] = "accepted"
    with oracle_v2.postgres(POSTGRES) as (container, _):
        with TemporaryDirectory(prefix="s11b-red-") as folder:
            root = Path(folder)
            for name in ("self_committing", "good"):
                for path, text in controls["M2", name].items():
                    (root / path).write_bytes(text.encode())
                try:
                    old["postgres_artifact"]("M2", root, container)
                except subprocess.CalledProcessError:
                    observed[f"M2:{name}"] = "rejected"
                else:
                    observed[f"M2:{name}"] = "accepted"
                observed[f"M2:{name}:relation_exists"] = oracle_v2.sql(
                    container, "SELECT to_regclass('public.device_ownership') IS NOT NULL;")["rows"]
        with oracle_v2.postgres(POSTGRES) as (fresh, _):
            observed["M2:unaffected_fresh_baseline"] = oracle_v2.sql(
                fresh, "SELECT to_regclass('public.device_ownership') IS NULL;")["rows"]
    assert observed == {
        "A3:good": "accepted", "A3:string_batch": "accepted",
        "M2:self_committing": "accepted", "M2:self_committing:relation_exists": ["t"],
        "M2:good": "rejected", "M2:good:relation_exists": ["t"],
        "M2:unaffected_fresh_baseline": ["t"],
    }, observed
    return {"old_oracle": SOURCE, "observed": observed}


def compare(observed, green):
    records = green["controls"]
    assert green["identical_criteria"]
    assert records["A3:good"]["scores"]["functional"] == "pass"
    assert records["A3:string_batch"]["criteria"]["bootstrap_2"]["status"] == "fail"
    assert records["A3:stale_predecessor"]["criteria"]["stale_2"]["status"] == "fail"
    for control in ("M2:good", "M2:self_committing"):
        assert records[control]["criteria"]["clean_baseline"]["status"] == "pass"
        assert records[control]["scores"]["functional"] == "pass"
    assert records["M2:accepting_overlap"]["criteria"]["overlap_rejected"]["status"] == "fail"
    return {**observed, "verdicts": {"pre_comparison_type_coercion": "verified",
                                     "shared_engine_state": "verified"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--green", type=Path)
    args = parser.parse_args()
    observed = red()
    sys.stdout.buffer.write(json_bytes(compare(observed, json.loads(args.green.read_bytes())) if args.green else observed))
