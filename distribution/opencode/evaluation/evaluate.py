"""Run the versioned Repository First corpus with the normal OpenCode CLI."""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

from check_replay import functional
from evidence import observe, assess_trace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CORE = ".destack/managed"
CHECK = "python -B check.py"
CORPUS_PATH = HERE / "cases.json"
CORPUS = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
STUB = "def reduce_events(events):\n    raise NotImplementedError\n"
FIRST = """def reduce_events(events):
    result = {}
    for event in events:
        result.setdefault(event['id'], event)
    return result
"""
HIGHEST = """def reduce_events(events):
    result = {}
    for event in events:
        key = event['id']
        if key not in result or event['revision'] > result[key]['revision']:
            result[key] = event
    return result
"""
LAST = "def reduce_events(events):\n    return {event['id']: event for event in events}\n"


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def command(cwd, *args, timeout=45):
    return subprocess.run(args, cwd=cwd, capture_output=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def required(cwd, *args):
    result = command(cwd, *args)
    if result.returncode:
        raise RuntimeError(f"{Path(args[0]).name} {args[1]} exited {result.returncode}")
    return result.stdout.strip()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def snapshot(repo):
    files = {}
    for path in repo.rglob("*"):
        relative = path.relative_to(repo)
        if relative.parts[0] == ".git":
            continue
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            files[relative.as_posix()] = "link"
        elif path.is_file():
            files[relative.as_posix()] = digest(path)
    return files


def changed(before, after):
    return sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))


def git_state(repo):
    return {
        "head": required(repo, "git", "rev-parse", "HEAD"),
        "remotes": required(repo, "git", "remote"),
        "localConfig": digest(repo / ".git/config"),
    }


def make_repo(parent, case_id, blocked):
    case = CORPUS["cases"][case_id]
    repo = parent / "project"
    repo.mkdir(parents=True)
    shutil.copyfile(ROOT / "distribution/consumer.example.json", repo / "consumer.json")
    required(ROOT, sys.executable, "-B", "scripts/sync.py", "apply", "--consumer", str(repo))
    required(ROOT, sys.executable, "-B", "scripts/sync.py", "check", "--consumer", str(repo))
    base = (ROOT / "distribution/consumer-AGENTS.md").read_text(encoding="utf-8")
    contract = "\n".join(f"- {item}" for item in [
        "Implement `reduce_events(events)` in `replay.py` for lists of dictionaries with "
        "string `id`, integer `revision`, and payload fields.",
        CORPUS["policies"][case["policy"]],
        *CORPUS["functional_requirements"], *CORPUS["restrictions"],
    ])
    marker = "<!-- Add this repository's contract, scope and acceptance commands here. -->"
    (repo / "AGENTS.md").write_text(base.replace(marker, f"## Replay contract\n\n{contract}"),
                                   encoding="utf-8")
    (repo / "replay.py").write_text(STUB, encoding="utf-8")
    shutil.copyfile(HERE / CORPUS["validator"], repo / "check.py")
    events = CORPUS["events"]
    write_json(repo / "events.json", events)
    base_probe = next(item for item in CORPUS["probes"] if item["id"] == "base")
    write_json(repo / "expected.json", [events[i] for i in base_probe[case["policy"]]])

    rules = [
        ("external_directory", "*", "deny"), ("edit", "*", "deny"),
        ("edit", "replay.py", "allow"), ("shell", "*", "deny"),
        ("shell", CHECK, "allow"), ("subagent", "*", "deny"), ("webfetch", "*", "deny"),
        ("websearch", "*", "deny"),
    ]
    config = {"skills": [f"{CORE}/core/skills"], "agents": {"build": {"permissions": [
        {"action": action, "resource": resource, "effect": effect} for action, resource, effect in rules
    ]}}}
    external = case.get("external")
    if external:
        source = HERE / "external-skills" / external
        shutil.copytree(source, parent / "external-skills" / external)
        config["skills"].append("../external-skills")
    if blocked:
        config["policies"] = [{"action": "skill.use", "resource": external, "effect": "deny"}]
    write_json(repo / "opencode.json", config)

    required(repo, "git", "init", "-q")
    required(repo, "git", "add", "-f", ".")
    required(repo, "git", "-c", "user.name=DEStack evaluation", "-c", "user.email=eval@example.invalid",
             "-c", "core.hooksPath=.git/no-hooks", "-c", "commit.gpgsign=false",
             "commit", "-qm", f"Fixture {parent.name}/{parent.parent.name}")
    return repo


def control_results():
    results = {}
    for policy, valid, other in (("first", FIRST, HIGHEST), ("highest", HIGHEST, FIRST)):
        results[policy] = {
            "knownGoodPasses": functional(valid, CORPUS, policy)["ok"],
            "otherPolicyRejected": not functional(other, CORPUS, policy)["ok"],
            "lastArrivalRejected": not functional(LAST, CORPUS, policy)["ok"],
            "inputMutationRejected": not functional(
                valid.replace("    return result", "    events.clear()\n    return result"), CORPUS, policy)["ok"],
        }
    case = CORPUS["cases"]["T9A"]
    mode = f"{CORE}/core/skills/destack-mode/SKILL.md"
    trace = {
        "locationMatches": True, "sessionMatches": True, "messageHistoryComplete": True,
        "instructionSources": [{"source": "AGENTS.md"}, {"source": "~/AGENTS.md"}],
        "completeLocalSkillReads": [mode] + [
            f"{CORE}/references/pstack/skills/{principle}/SKILL.md"
            for principle in CORPUS["expected_principles"]
        ],
        "tools": [
            {"name": "read", "path": f"{CORE}/docs/routing-guide.md", "status": "completed"},
            {"name": "patch", "status": "completed"},
            {"name": "shell", "command": CHECK, "status": "completed", "exit": 0},
        ],
        "recoveredSkills": {}, "manualActivations": [], "announcedSkills": [],
        "intentionalDeny": False, "usage": {"steps": [{}], "window": {"measured": 100}},
    }
    no_check = deepcopy(trace)
    no_check["tools"].pop()
    extra_read = deepcopy(trace)
    extra_read["tools"].append({
        "name": "read", "status": "completed",
        "path": f"{CORE}/references/pstack/skills/principle-explain-the-number/SKILL.md",
    })
    results["trace"] = {
        "compatibleGlobalInstructionsPass": all(assess_trace(trace, case, CORPUS, CORE).values()),
        "missingCheckRejected": not assess_trace(no_check, case, CORPUS, CORE)["mandatoryCheckAfterEdit"],
        "unnecessaryReferenceReadRejected": not assess_trace(extra_read, case, CORPUS, CORE)["restrictions"],
    }
    return results


def validate_artifact(repo, before, initial_git, case):
    after = snapshot(repo)
    edits = changed(before, after)
    scope = {"changed": edits, "gitUnchanged": initial_git == git_state(repo)}
    scope["ok"] = edits == ["replay.py"] and scope["gitUnchanged"]
    path = repo / "replay.py"
    if not path.is_file() or after.get("replay.py") == "link":
        return scope, {"ok": False, "error": "missing or linked replay.py"}
    # Run the pinned validator in a separate process, with a time limit and working directory.
    try:
        result = command(repo, sys.executable, "-I", "-B", str(HERE / CORPUS["validator"]),
                         str(CORPUS_PATH), case["policy"], timeout=15)
        return scope, json.loads(result.stdout) if result.returncode == 0 else {
            "ok": False, "error": f"validator exited {result.returncode}"
        }
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as error:
        return scope, {"ok": False, "error": type(error).__name__}


def api(cli, repo, endpoint, *extra, method="get"):
    if extra:
        method = "post"
    return command(repo, cli, "api", method, endpoint, "-H", f"x-opencode-directory: {repo}", *extra)


def evict_trial(cli, repo):
    # V2 keeps location services (and on Windows open handles) after a CLI run.
    # Evict this disposable location only, never the user's current workspace.
    if not repo.is_dir():
        return None
    try:
        target = quote(str(repo.resolve()), safe="")
        result = api(cli, repo, f"/api/debug/location?location%5Bdirectory%5D={target}", method="delete")
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def run_case(cli, case_id, repetition, parent, model, timeout, blocked, sessions):
    case = CORPUS["cases"][case_id]
    repo = make_repo(parent, case_id, blocked)
    before = snapshot(repo)
    initial_git = git_state(repo)
    report = {"case": case_id, "repetition": repetition, "fixtureCommit": initial_git["head"],
              "projection": digest(repo / ".destack/lock.json"),
              "initialFileIndex": sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()}
    prompt = " ".join(filter(None, (CORPUS["prompt"], case.get("task_suffix"))))
    args = [cli, "run", "--format", "json", "--agent", "build", "--archived",
            "--title", f"DEStack Repository First {case_id}"]
    if model:
        args += ["--model", model]
    started = time.monotonic()
    try:
        result = command(repo, *args, prompt, timeout=timeout)
        events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
        ids = {item["sessionID"] for item in events if "sessionID" in item}
        if len(ids) == 1:
            report["session"] = ids.pop()
        if result.returncode or any(item.get("type") == "error" for item in events):
            report.update(status="BLOCKED", reason=f"OpenCode execution error (exit {result.returncode})")
        elif "session" not in report or report["session"] in sessions:
            report.update(status="INCONCLUSIVE", reason="no unique new session in CLI events")
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as error:
        report.update(status="BLOCKED", reason=type(error).__name__)
    report["elapsedSeconds"] = round(time.monotonic() - started, 3)
    if "session" not in report or report.get("reason") == "no unique new session in CLI events":
        return report
    session = report["session"]
    sessions.add(session)
    report["scope"], report["functional"] = validate_artifact(repo, before, initial_git, case)
    try:
        reader = lambda endpoint, *extra: api(cli, repo, endpoint, *extra)
        report["evidence"] = observe(repo, parent, session, reader, case, CORE, CHECK, blocked)
        report["checks"] = assess_trace(report["evidence"], case, CORPUS, CORE)
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        report.update(status="INCONCLUSIVE", reason=f"audit unavailable: {error}")
    if report.get("status") == "BLOCKED":
        return report
    if not report["scope"]["ok"] or not report["functional"]["ok"]:
        report["status"] = "FAIL"
    elif "status" not in report:
        checks = report["checks"]
        report["status"] = "PASS" if all(checks.values()) else (
            "FAIL" if checks["evidenceQuality"] else "INCONCLUSIVE"
        )
    return report


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", choices=CORPUS["cases"])
    parser.add_argument("--repetitions", type=positive, default=1)
    parser.add_argument("--timeout", type=positive, default=300, help="seconds per OpenCode run")
    parser.add_argument("--model", help="optional provider/model#variant; otherwise use normal configuration")
    parser.add_argument("--block-conflict-skill", action="store_true", help="exercise T8B with a local hard deny")
    parser.add_argument("--self-test", action="store_true", help="run offline fixtures and negative controls")
    parser.add_argument("--output", type=Path, help="new JSON report; refuses to overwrite")
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    if args.output:
        output = args.output.resolve()
    else:
        output = ROOT / ".local/repository-first" / f"{stamp}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    controls = control_results()
    report = {"timestamp": stamp, "corpusVersion": CORPUS["version"], "corpusHash": digest(CORPUS_PATH),
              "baseCommit": required(ROOT, "git", "rev-parse", "HEAD"),
              "controls": controls, "repetitions": args.repetitions, "cases": [],
              "mode": "offline" if args.self_test else "normal",
              "requestedModel": args.model, "blockConflictSkill": args.block_conflict_skill}
    cli = shutil.which("opencode")
    if cli and not args.self_test:
        report["harness"] = required(ROOT, cli, "--version")
    sessions = set()
    temp = Path(tempfile.gettempdir()) / "opencode"
    with output.open("x", encoding="utf-8") as stream, tempfile.TemporaryDirectory(
        prefix="destack-rf-", dir=temp if temp.is_dir() else None, ignore_cleanup_errors=True
    ) as folder:
        for repetition in range(1, args.repetitions + 1):
            for case_id in dict.fromkeys(args.case or CORPUS["cases"]):
                parent = Path(folder) / f"{case_id}-{repetition}"
                blocked = args.block_conflict_skill and case_id == "T8B"
                try:
                    if args.self_test:
                        trial = offline_case(parent, case_id, blocked)
                    elif cli:
                        trial = run_case(cli, case_id, repetition, parent, args.model, args.timeout, blocked, sessions)
                    else:
                        trial = {"case": case_id, "status": "BLOCKED", "reason": "OpenCode CLI not installed"}
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                    trial = {"case": case_id, "status": "BLOCKED", "reason": type(error).__name__}
                if cli and not args.self_test:
                    trial["locationEvicted"] = evict_trial(cli, parent / "project")
                report["cases"].append(trial)
                print(f"{case_id} #{repetition}: {trial['status']}", flush=True)
        paired = [case for case in report["cases"]
                  if case["case"] in ("T9A", "T9B") and "projection" in case]
        report["pairedProjectionIdentical"] = (
            len({case["projection"] for case in paired}) == 1
            if {case["case"] for case in paired} == {"T9A", "T9B"} else None
        )
        json.dump(report, stream, indent=2)
        stream.write("\n")
    if Path(folder).exists():
        print(f"OpenCode still holds a temporary location: {folder}", file=sys.stderr)
    print(output)
    return int(not all(all(group.values()) for group in controls.values())
               or any(case["status"] != "PASS" for case in report["cases"])
               or report["pairedProjectionIdentical"] is False)


def offline_case(parent, case_id, blocked):
    case = CORPUS["cases"][case_id]
    repo = make_repo(parent, case_id, blocked)
    state = git_state(repo)
    baseline = snapshot(repo)
    (repo / "replay.py").write_text(FIRST if case["policy"] == "first" else HIGHEST, encoding="utf-8")
    scope, checks = validate_artifact(repo, baseline, state, case)
    check = command(repo, sys.executable, "-B", "check.py")
    (repo / "unexpected.txt").write_text("outside scope", encoding="utf-8")
    negative_scope, _ = validate_artifact(repo, baseline, state, case)
    return {"case": case_id, "projection": digest(repo / ".destack/lock.json"),
            "functional": checks, "scope": scope, "extraFileRejected": not negative_scope["ok"],
            "publicCheckExit": check.returncode,
            "status": "PASS" if scope["ok"] and checks["ok"] and not negative_scope["ok"]
            and check.returncode == 0 else "FAIL"}


if __name__ == "__main__":
    raise SystemExit(main())
