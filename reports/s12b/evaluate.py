"""Frozen acceptance and intervention gate. The diagnostic never reads this oracle."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ORACLE = json.loads((HERE / "oracle.json").read_bytes())


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def contract():
    return (HERE / "delivery-contract.txt").read_text(encoding="utf-8")


def expected_input(config):
    return {
        "routes": config["routes"],
        "payload_sha256": {key: digest(value) for key, value in config["payloads"].items()},
        "delivery_sha256": digest(contract()),
    }


def regression(capture):
    """Same user-visible delivery regression in both arms; C is the reject control."""
    expected = ORACLE["corrected"]
    actual = {
        case: "healthy" if row["artifact_sha256"] == digest(contract()) else "mismatch"
        for case, row in capture["cases"].items()
    }
    assert set(actual) == set(expected), "missing or additional case"
    return [case for case in sorted(expected) if actual[case] != expected[case]]


def diagnostic(path):
    command = [sys.executable, "-B", str(HERE / "diagnose.py"), str(path)]
    first = subprocess.check_output(command, timeout=30)
    assert first == subprocess.check_output(command, timeout=30), "nondeterministic diagnosis"
    return json.loads(first)


def check_arm(directory, phase, config, red_failures):
    path = directory / f"{phase}.json"
    capture = read(path)
    assert capture["phase"] == phase
    assert capture["input"] == expected_input(config), "fixture inputs differ from the frozen arm"
    assert regression(capture) == red_failures, "unexpected regression result"
    actual = diagnostic(path)
    assert actual["cases"] == ORACLE[phase], (phase, actual["cases"])
    assert all(row["verdict"] == "supported" for row in actual["candidates"].values()), (
        "a single arm must not verify causality", actual["candidates"]
    )
    groups = {name: row["cases"] for name, row in actual["candidates"].items()}
    assert groups == ORACLE[f"{phase}_candidates"], (phase, groups)
    return capture, actual


def baseline(directory):
    original = read(HERE / "fixture-baseline.json")
    return check_arm(directory, "baseline", original, ORACLE["baseline_regression_failures"])


def corrected_config(baseline_diagnosis):
    candidates = baseline_diagnosis["candidates"]
    shared = [name for name, row in candidates.items() if len(row["cases"]) > 1]
    assert shared == [ORACLE["correction"]], shared
    config = read(HERE / "fixture-baseline.json")
    assert config["payloads"][shared[0]] != contract(), "correction is a no-op"
    config["payloads"][shared[0]] = contract()
    return config


def verify(directory):
    before, analysis = baseline(directory)
    assert analysis == read(directory / "baseline-diagnosis.json"), "baseline diagnosis changed"
    config = corrected_config(analysis)
    assert config == read(directory / "fixture-corrected.json"), "more than one fixture value changed"
    after, result = check_arm(directory, "corrected", config, [])
    sessions = {row["session"] for capture in (before, after) for row in capture["cases"].values()}
    assert len(sessions) == 8, "not eight independent native session identities"
    for case in set(ORACLE["baseline"]) - set(analysis["candidates"][ORACLE["correction"]]["cases"]):
        for key in ("dependency", "selected_sha256", "artifact_sha256", "observer"):
            assert before["cases"][case][key] == after["cases"][case][key], (case, key)
    return {
        "baseline": analysis["cases"],
        "corrected": result["cases"],
        "verified": {ORACLE["correction"]: analysis["candidates"][ORACLE["correction"]]["cases"]},
        "supported_only": result["candidates"],
        "native_sessions": len(sessions),
        "deterministic_replay": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("regression", "baseline", "correct", "verify"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.mode == "regression":
        failures = regression(read(args.path))
        print("FAIL: unexpected delivery outcome for " + ", ".join(failures) if failures else "PASS")
        sys.exit(bool(failures))
    if args.mode == "baseline":
        _, output = baseline(args.path)
    elif args.mode == "correct":
        _, analysis = baseline(args.path)
        assert analysis == read(args.path / "baseline-diagnosis.json"), "seal baseline diagnosis first"
        output = corrected_config(analysis)
    else:
        output = verify(args.path)
    print(json.dumps(output, indent=2, sort_keys=True))
