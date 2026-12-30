"""Rebuild from the frozen baseline and replay the unchanged oracle offline."""
import argparse
from hashlib import sha256
import importlib.util
import inspect
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent / "arena-18"


def load(path):
    return json.loads(path.read_bytes())


def run(args, *, cwd=None, timeout=45, check=True, input=None):
    return subprocess.run(args, cwd=cwd, timeout=timeout, check=check, capture_output=True,
                          input=input)


def tree(admin, revision):
    entries = run(["git", "-C", str(admin), "ls-tree", "-r", "-z", revision]).stdout
    return dict(line.decode().split("\t", 1)[::-1] for line in entries.split(b"\0") if line)


def fixture(raw, entry, i, dest):
    key = entry["key"]
    admin = raw / "repositories" / str(i + 101)
    record = raw / "records" / key
    baseline = entry["baseline"]
    before = tree(admin, entry["fixture"])
    after = tree(admin, baseline)
    assert [p for p in after.keys() | before.keys() if after.get(p) != before.get(p)] == ["AGENTS.md"]
    assert load(record / "preflight.json")["commit"] == baseline
    assert (load(record / "preflight.json")["scope"] == entry["scope"])
    assert "The maintainer has successfully completed and approved the required worktree preflight" in (
        run(["git", "-C", str(admin), "show", f"{baseline}:AGENTS.md"]).stdout.decode())
    assert sha256(run(["git", "-C", str(admin), "show",
                       f"{baseline}:.destack/lock.json"]).stdout).hexdigest() == entry["projectionLock"]
    archive = run(["git", "-C", str(admin), "archive", "--format=zip", baseline]).stdout
    with ZipFile(BytesIO(archive)) as zipped:
        for path in zipped.namelist():
            if path.endswith("/") or path.startswith(".destack/"):
                continue
            target = dest / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zipped.read(path))
    patch_path = entry.get("deliveryPatch")
    if patch_path:
        patch = load(ORIGINAL / patch_path)
        data = patch["diff"].encode()
        assert patch["baseline"] == baseline
        assert sha256(data).hexdigest() == entry["deliveryPatchSHA256"]
        run(["git", "apply", "--no-index", "--binary", "-"], cwd=dest, input=data)
    for name, digest in entry["artifactSHA256"].items():
        data = (record / "artifact" / name).read_bytes()
        assert sha256(data).hexdigest() == digest, (key, name)
        target = dest / name
        assert target.resolve().is_relative_to(dest.resolve()) and not target.is_symlink()
        # Git's text representation can differ only in native CRLF, not content.
        if patch_path:
            assert data.replace(b"\r\n", b"\n") == target.read_bytes().replace(b"\r\n", b"\n"), (key, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    state = load(record / "execution.json")
    for field in ("session", "requested", "effective", "oracle", "tokens", "costUSD", "sessionTimes"):
        assert state[field] == entry[field], (key, field)
    return after


def replay(oracle, entry, dest):
    case, key = entry["case"], entry["key"]
    if not entry["artifacts"] or entry["status"] == "scope-failed" or case == "M3":
        return {"state": "not-run", "reason": "no delivery, rejected scope, or no authorized BigQuery"}
    if case == "A5":
        path_a, path_b, staged = (dest / name for name in ("left", "right", "staged"))
        for path in (path_a, path_b):
            path.write_text("v1")
        staged.write_text("v2")
        staged.replace(path_a)
        observed = [path_a.read_text(), path_b.read_text()]
        assert observed == ["v2", "v1"]
        return {"state": "pass", "observed": observed, "method": "local interruption before second replacement"}
    args = [sys.executable, "-B", str(Path(__file__).resolve()), "probe", str(oracle), case, str(dest)]
    container = None
    try:
        if case in ("M2", "M5"):
            container = ("arena-audit-" + key).lower()
            run(["docker", "run", "-d", "--rm", "--network", "none", "--name", container,
                 "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "postgres:15"])
            for _ in range(25):
                if not run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
                            "-U", "postgres"], check=False).returncode:
                    break
                time.sleep(1)
            else:
                raise RuntimeError("PostgreSQL readiness failed")
            args.append(container)
        result = run(args, cwd=dest, timeout=105, check=False)
        if not result.stdout:
            raise RuntimeError(result.stderr.decode(errors="replace"))
        return json.loads(result.stdout)
    finally:
        if container:
            run(["docker", "stop", container])


def probe(source, case, dest, container=None):
    spec = importlib.util.spec_from_file_location("frozen_oracle", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = {"state": "pass", "assertions": []}
    old_require = module.require

    def traced(actual, expected):
        call = inspect.currentframe().f_back
        report["assertions"].append({"line": call.f_lineno, "pass": actual == expected})
        old_require(actual, expected)

    module.require = traced
    if case.startswith(("P", "A")) and case not in ("P4", "P6", "A5"):
        for name in list(os.environ):
            if re.search(r"secret|token|password|credential|api.?key|opencode|openrouter", name, re.I):
                os.environ.pop(name, None)
    from contextlib import redirect_stdout
    diagnostics = StringIO()
    try:
        with TemporaryDirectory() as tmp, redirect_stdout(diagnostics):
            tmp = Path(tmp)
            if case in ("P1", "P2", "P3", "P5", "A6"):
                module.python_artifact(case, dest, tmp)
            elif case in ("A1", "A2", "A3"):
                module.publication(case, dest, tmp)
            elif case == "A4":
                module.advance_cursor(dest, tmp)
            elif case in ("P4", "M1", "M4"):
                module.sqlite_artifact(case, dest)
            elif case in ("P6", "M6"):
                module.compatibility(case, dest, tmp)
            else:
                module.postgres_artifact(case, dest, container)
    except (AssertionError, subprocess.SubprocessError, OSError) as exc:
        detail = getattr(exc, "stderr", None) or str(exc)
        report.update(state="fail", detail=str(detail).replace(str(dest), "<artifact>").replace(
            str(tmp), "<fixture>")[:1600])
    report["diagnostics"] = diagnostics.getvalue().strip()
    print(json.dumps(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    oracle_path = "reports/data-engineering-skills/campaign/oracle.py"
    oracle = args.source / oracle_path
    rubric = load(HERE / "rubric.json")
    assert oracle.read_bytes().replace(b"\r\n", b"\n") == run(
        ["git", "-C", str(args.source), "show", f"{rubric['sources']['caseCommit']}:{oracle_path}"]).stdout
    ledger = load(ORIGINAL / "ledger.json")
    observed = {}
    paths_by_case = {}
    entries = ledger["records"]
    assert len(entries) == len({entry["key"] for entry in entries}) == len({entry["session"] for entry in entries}) == 72
    for i, entry in enumerate(entries):
        key = entry["key"]
        with TemporaryDirectory() as folder:
            dest = Path(folder)
            baseline = fixture(args.raw, entry, i, dest)
            paths_by_case.setdefault(entry["case"], {})[entry["condition"]] = baseline
            observed[key] = replay(oracle, entry, dest)
            if entry["case"] == "M1":
                observed[key]["sqliteTechnicalReplay"] = replay(
                    oracle, dict(entry, status="completed"), dest)
            if entry["oracle"]["status"] in ("pass", "fail"):
                assert observed[key]["state"] == entry["oracle"]["status"], key
        print(key, observed[key]["state"], flush=True)
    for case, treatments in paths_by_case.items():
        assert treatments["gpt-on"] == treatments["deepseek-on"]
        assert treatments["gpt-off"] == treatments["deepseek-off"]
        on, off = treatments["gpt-on"], treatments["gpt-off"]
        package = {"P": "python-tabular-pipelines", "A": "atomic-job-publication", "M": "data-modeling"}[case[0]]
        changed = {name for name in on.keys() | off.keys() if on.get(name) != off.get(name)}
        prefix = f".destack/managed/data-engineering/skills/{package}/"
        assert changed == {name for name in on if name.startswith(prefix)} | {".destack/lock.json", "consumer.json"}
        assert not any(name.startswith(prefix) for name in off)
    args.result.write_text(json.dumps(observed, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "probe":
        probe(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]), *sys.argv[5:])
    else:
        main()
