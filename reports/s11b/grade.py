"""Grade a sealed, reviewed artifact or replay independent offline controls."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from freeze import HERE, ROOT, WRITABLE, digest, json_bytes, snapshot
from ownership import grade_m2
from probe import result
from score import ENGINEERING, FUNCTIONAL, delivery, dimensions, join_trace, reviewed, selection, unknown

IMAGE = "destack-s11b-grader:offline"
P0 = ROOT / "distribution/opencode/evaluation/p0"
sys.path.insert(0, str(P0))
import oracle_v2


def seal(files):
    return digest(json_bytes(files))


def grade(case, artifact, base, expected_seal, review=None):
    before = snapshot(artifact)
    checks = delivery(case, base, before)
    actual_seal = seal(before)
    checks["sealed_bytes"] = (result(True, actual_seal) if expected_seal == actual_seal
                              else unknown("missing or mismatched operator seal"))
    native = {}
    if checks["sealed_bytes"]["status"] == "pass" and checks["required_files"]["status"] == "pass":
        with TemporaryDirectory(prefix="s11b-artifact-") as folder:
            # Keep the host parent private, while the unprivileged bind-mount reader can traverse its view.
            stage = Path(folder).resolve() / "view"
            stage.mkdir()
            stage.chmod(0o755)
            inputs = set(WRITABLE[case]) | ({"schema.sql"} if case in ("P4", "M4") else set())
            for name in inputs:
                if name in before:
                    target = stage / name
                    shutil.copyfile(artifact / name, target)
                    target.chmod(0o644)
            if snapshot(stage) != {name: before[name] for name in inputs if name in before}:
                checks["sealed_bytes"] = unknown("artifact changed during staging")
            else:
                try:
                    if case == "M2":
                        native = grade_m2(oracle_v2, stage)
                    else:
                        proc = subprocess.run(
                            ["docker", "run", "--pull=never", "--rm", "--network", "none", "--read-only",
                             "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                             "--user", "65534:65534", "--pids-limit", "64", "--memory", "512m",
                             "--tmpfs", "/tmp:rw,nosuid,nodev,noexec",
                             "--mount", f"type=bind,src={stage},dst=/artifact,readonly",
                             "--mount", f"type=bind,src={HERE / 'probe.py'},dst=/probe.py,readonly",
                             IMAGE, "python", "-I", "-B", "/probe.py", case],
                            capture_output=True, encoding="utf-8", timeout=110, check=True)
                        native = json.loads(proc.stdout)
                except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as error:
                    native = {"public_execution": unknown(f"evaluator/engine unavailable: {type(error).__name__}")}
    if snapshot(artifact) != before:
        checks["sealed_bytes"] = unknown("sealed source changed during grading")
        native = {"public_execution": unknown("no stable artifact snapshot")}
    expected = FUNCTIONAL[case] | ENGINEERING[case]
    checks.update({key: native.get(key, unknown("probe did not reach criterion")) for key in expected | {
        "public_execution"
    }})
    if native and "public_execution" not in native:
        checks["public_execution"] = result(True, "native result received; individual probes reported separately")
    if "clean_baseline" in native:
        checks["clean_baseline"] = native["clean_baseline"]
    checks.update(reviewed(case, actual_seal, review or {}))
    checks.update(selection(case, "A", [], complete=False))
    checks["governed_execution"] = unknown("BLOCKED: no provider admission or effective route evidence")
    return {"case": case, "seal": actual_seal, "criteria": checks, "scores": dimensions(case, checks)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("replay")
    single = sub.add_parser("artifact")
    single.add_argument("case", choices=WRITABLE)
    single.add_argument("artifact", type=Path)
    single.add_argument("--seal", required=True, help="operator-observed SHA-256 of the canonical file inventory")
    single.add_argument("--review", type=Path)
    single.add_argument("--baseline", type=Path, help="operator file-inventory JSON for a full projected workspace")
    seal_cli = sub.add_parser("seal")
    seal_cli.add_argument("artifact", type=Path)
    trace_cli = sub.add_parser("join-trace")
    trace_cli.add_argument("grade", type=Path)
    trace_cli.add_argument("arm", choices="ABC")
    trace_cli.add_argument("trace", type=Path)
    args = parser.parse_args()
    if args.command == "replay":
        from controls import replay
        report = replay()
    elif args.command == "seal":
        files = snapshot(args.artifact.resolve())
        report = {"files": files, "seal": seal(files)}
    elif args.command == "join-trace":
        report = join_trace(json.loads(args.grade.read_bytes()), args.arm, json.loads(args.trace.read_bytes()))
    else:
        manifest = json.loads((HERE / "manifest.json").read_bytes())
        baseline = (json.loads(args.baseline.read_bytes())["files"] if args.baseline
                    else manifest["cases"][args.case]["public"])
        review = json.loads(args.review.read_bytes()) if args.review else {}
        report = grade(args.case, args.artifact.resolve(), baseline, args.seal, review)
    sys.stdout.buffer.write(json_bytes(report))


if __name__ == "__main__":
    main()
