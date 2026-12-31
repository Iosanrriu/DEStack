"""Compare observations to the separately frozen oracle; execute twice."""

import json
from pathlib import Path
import subprocess
import sys
from collections import Counter


HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def finding_keys(findings):
    return Counter((f["candidate"], tuple(sorted(f["executions"])), f["verdict"]) for f in findings)


def check(ci_path, export=None):
    ci = read(ci_path)
    cases = read(HERE / "oracle.json")
    assert ci["commit"] == "98971b53e10f0ca83bdee437b98956d1f2b00192"
    red, green = ci["red"], ci["green"]
    assert red["suite_exit"] == red["validator_exit_after"] == 1
    assert green["suite_exit"] == green["validator_exit_after"] == 0
    assert red["first_write"] == "opencode_history.cpython-311.pyc"
    assert red["cache_exists"] and red["validator_rejected_cache_path"]
    assert green["first_write"] is None and not green["cache_exists"]
    assert not green["failures"]
    for arm in (red, green):
        assert arm["suite_summary"] == "Ran 66 tests"
        assert arm["expected_guard_passed"]
    assert ci["negative_cache_rejected"]

    command = [sys.executable, "-B", str(HERE / "diagnose.py"), str(ci_path)]
    if export is not None:
        command.append(str(export))
    if not (HERE / "diagnose.py").exists():
        raise AssertionError("diagnostic findings unavailable: experimental workflow is absent")
    first = subprocess.check_output(command, timeout=30)
    second = subprocess.check_output(command, timeout=30)
    assert first == second, "same immutable input produced different output bytes"
    actual = json.loads(first)
    for name, expected in cases.items():
        if name == "activity":
            if export is None:
                assert name not in actual
                continue
            findings = actual[name]
            assert findings["classification"] == expected
            findings = findings["evidence_review"]
        else:
            findings = actual[name]
            expected_findings = expected if isinstance(expected, list) else [expected]
            observed = finding_keys(findings)
            expected_keys = finding_keys(expected_findings)
            assert observed == expected_keys, (name, expected_keys - observed, observed - expected_keys)
        for finding in findings:
            assert all(finding[key] for key in (
                "executions", "symptoms", "dependencies", "candidate", "competing_explanations",
                "discriminating_test", "references", "correction_location", "verdict",
            )), finding
    print(first.decode("utf-8"), end="")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
