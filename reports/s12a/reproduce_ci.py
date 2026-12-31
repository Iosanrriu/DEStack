"""Run inside the pinned Linux image, against fresh clones of the RED bundle."""

import importlib._bootstrap_external as bootstrap
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory


SOURCE = "98971b53e10f0ca83bdee437b98956d1f2b00192"
SKILL = Path("catalog/core/skills/execution-observability")
CACHE = SKILL / "__pycache__"


def run(argv, cwd, env, required=True):
    result = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=60)
    if required and result.returncode:
        raise RuntimeError((result.stdout + result.stderr)[-2000:])
    return result


def traced_unittest():
    original = bootstrap._write_atomic

    def write(path, *args):
        result = original(path, *args)
        if Path(path).resolve().is_relative_to(CACHE.resolve()):
            print(f"BYTECODE {Path(path).name}", flush=True)
        return result

    bootstrap._write_atomic = write
    # Match `python -m unittest`: import the checkout, not this script's directory.
    sys.path[0] = str(Path.cwd())
    sys.argv = ["unittest", "discover", "-s", "tests", "-v"]
    runpy.run_module("unittest", run_name="__main__", alter_sys=True)


def probe(root, env):
    before = ["python", "controls/validate_catalog.py"]
    assert not (root / CACHE).exists()
    run(before, root, env)
    run(["python", "controls/validate_pstack.py"], root, env)
    run(["python", "scripts/build_map.py"], root, env)
    run(["git", "diff", "--exit-code", "--", "docs/map.json", "docs/index.html"], root, env)
    result = run(["python", str(Path(__file__).resolve()), "--trace"], root, env, required=False)
    after = run(before, root, env, required=False)
    failures = re.findall(r"(?m)^FAIL: (test_\w+)", result.stderr)
    if result.returncode and not failures:
        raise RuntimeError(result.stderr[-2000:])
    assert not re.search(r"(?m)^ERROR:", result.stderr), result.stderr[-2000:]
    writes = re.findall(r"(?m)^BYTECODE (.+)$", result.stdout)
    return {
        "first_write": writes[0] if writes else None,
        "cache_exists": (root / CACHE).exists(),
        "suite_exit": result.returncode,
        "failures": failures,
        "expected_guard_passed": bool(re.search(
            r"(?m)^test_catalogue_rejects_linked_resource_directory .* \.\.\. ok$", result.stderr
        )),
        "validator_exit_after": after.returncode,
        "validator_rejected_cache_path": "execution-observability/__pycache__: non-portable path"
        in after.stdout + after.stderr,
        "suite_summary": re.search(r"(?m)^Ran \d+ tests?", result.stderr)[0],
    }


def reproduce(bundle):
    assert sys.version_info[:3] == (3, 11, 18)
    env = os.environ.copy()
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    with TemporaryDirectory(prefix="s12a-") as tmp:
        results = {}
        for name in ("red", "green"):
            root = Path(tmp) / name
            run(["git", "clone", "--quiet", "--branch", "governance/observability-checkpoint",
                 bundle, str(root)], tmp, env)
            assert run(["git", "rev-parse", "HEAD"], root, env).stdout.strip() == SOURCE
            if name == "green":
                # The upstream CI correction, isolated from the dependency-install change.
                env["PYTHONDONTWRITEBYTECODE"] = "1"
            results[name] = probe(root, env)
        # Suppression must not make forbidden catalogue paths acceptable.
        (root / CACHE).mkdir()
        (root / CACHE / "unrelated.pyc").write_bytes(b"negative-control")
        negative = run(["python", "controls/validate_catalog.py"], root, env, required=False)
        assert negative.returncode == 1
        assert "execution-observability/__pycache__: non-portable path" in negative.stdout + negative.stderr
    results["negative_cache_rejected"] = True
    return {"commit": SOURCE, **results}


if __name__ == "__main__":
    if sys.argv[1] == "--trace":
        traced_unittest()
    else:
        print(json.dumps(reproduce(sys.argv[1]), indent=2, sort_keys=True))
