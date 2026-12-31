"""Score normalized observations; never import or execute a candidate artifact."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from workload import inventory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "s11b"))
from probe import exact, result
from score import aggregate, selection, unknown


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def artifact(case, observations, expected):
    criteria = {}
    race = observations.get("race")
    winner = None
    if case == "redemption" and type(race) is list and len(race) == 1 and type(race[0]) is list and race[0]:
        for index, option in enumerate(expected["race"]):
            if exact(race[0][0], option[0]):
                winner = index
    for key, options in expected.items():
        if key not in observations:
            criteria[key] = unknown("missing witnessed observation")
            continue
        if key in {"retry_stable", "abort", "commit_ack_lost"} and case == "redemption":
            if winner is None:
                criteria[key] = unknown("no valid race outcome to bind subsequent reads")
                continue
            options = [options[winner]]
        values = observations[key]
        # Each criterion may have multiple trials, all of which must pass.
        passed = type(values) is list and bool(values) and all(
            any(exact(value, option) for option in options) for value in values
        )
        if key == "arrival_invariant":
            passed = passed and len(values) == 4
        else:
            passed = passed and len(values) == 1
        criteria[key] = result(passed, {"case": case, "observation": key, "actual": values})
    return criteria


def statuses(criteria):
    return {name: entry["status"] for name, entry in criteria.items()}


def selection_controls():
    skill = "data-engineering.skill.atomic-job-publication"
    descriptor = {"at": 1, "kind": "descriptor", "id": skill, "delivered": True}
    body = {"at": 2, "kind": "body", "id": skill, "delivered": True}
    reference = {**body, "kind": "reference"}
    controls = (
        ("negative_descriptor_only", "A6", "C", [descriptor], True, "pass"),
        ("negative_denied_body", "A6", "C", [descriptor, {**body, "delivered": False}], True, "pass"),
        ("negative_body_delivered", "A6", "C", [descriptor, body], True, "fail"),
        ("negative_reference_delivered", "A6", "C", [descriptor, reference], True, "fail"),
        ("negative_unverified_trace", "A6", "C", [], False, "inconclusive"),
        ("positive_missed_body", "A3", "C", [descriptor, reference], True, "fail"),
        ("positive_expected_body", "A3", "C", [descriptor, body], True, "pass"),
        ("core_contamination", "A3", "B", [body], True, "fail"),
        ("vanilla_no_domain", "A3", "A", [], True, "pass"),
    )
    evidence = {}
    for name, case, arm, trace, complete, expected in controls:
        check = selection(case, arm, trace, complete)["selection"]
        if check["status"] != expected:
            raise ValueError(f"{name}: expected {expected}, observed {check}")
        evidence[name] = check
    return evidence


def replay():
    scenarios = load(HERE / "control-plan.json")
    expected = load(HERE / "expected.json")
    results = {}
    schedule = [(case, control) for case, plan in scenarios.items() for control in ("good", "alternate", *plan)]
    for order in (schedule, reversed(schedule)):
        for case, control in order:
            raw = subprocess.check_output(
                [sys.executable, "-B", str(HERE / "controls.py"), case, control], timeout=10
            )
            raw = raw.replace(b"\r\n", b"\n")
            observed = json.loads(raw)
            grade = artifact(case, observed, expected[case])
            want = {key: "fail" if key in scenarios[case].get(control, []) else "pass" for key in expected[case]}
            if statuses(grade) != want:
                raise ValueError(f"{case}/{control}: expected {want}, observed {statuses(grade)}")
            record = {"expected_failures": scenarios[case].get(control, []),
                      "observed_sha256": sha256(raw).hexdigest(), "criteria": statuses(grade),
                      "artifact_behavior": aggregate(grade.values())}
            previous = results.setdefault(f"{case}/{control}", record)
            if not exact(previous, record):
                raise ValueError(f"{case}/{control}: reciprocal replay changed")
    if aggregate(artifact("label", {}, expected["label"]).values()) != "inconclusive":
        raise ValueError("missing observation was treated as an outcome")
    pins = ("README.md", "contract.md", "fixtures.json", "expected.json", "control-plan.json",
            "controls.py", "verify.py", "workload.py", "../s11b/score.py", "../s11b/probe.py")
    return {"classification": "synthetic observation controls only", "reciprocal_replays": 2,
            "sha256_normalized_lf": {name: sha256((HERE / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                     for name in pins},
            "artifact_controls": results, "selection_controls": selection_controls(), "workloads": inventory(),
            "missing_observation": "inconclusive", "governed_execution": "inconclusive"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("replay", "verify", "grade"))
    parser.add_argument("case", nargs="?")
    parser.add_argument("observations", type=Path, nargs="?")
    args = parser.parse_args()
    if args.mode == "grade":
        oracles = load(HERE / "expected.json")
        if args.case not in oracles or args.observations is None:
            parser.error("grade requires a case and a normalized observations file")
        observations = load(args.observations)
        if type(observations) is not dict:
            parser.error("normalized observations must be a JSON object")
        criteria = artifact(args.case, observations, oracles[args.case])
        status = aggregate(criteria.values())
        print(json.dumps({"criteria": criteria, "artifact_behavior": status}, indent=2))
        if status != "pass":
            raise SystemExit(1 if status == "fail" else 2)
        return
    evidence = json.dumps(replay(), indent=2, sort_keys=True) + "\n"
    if args.mode == "verify":
        if (HERE / "evidence.json").read_text(encoding="utf-8") != evidence:
            raise SystemExit("offline evidence does not match")
        print("Offline S18A controls and sealed evidence match.")
    else:
        sys.stdout.write(evidence)


if __name__ == "__main__":
    main()
