"""Prepare paired Repository First workspaces without contacting a model."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from evaluate import CORPUS, ROOT, STUB, digest, required, snapshot, write_json, write_replay_files


GOVERNANCE = {"docs/change-control.md", "controls/change_gate.py"}
MODE = "core/skills/destack-mode/SKILL.md"
REPLAY_START = """def prefer_newer(current, incoming):
    return incoming if incoming["revision"] > current["revision"] else current


""" + STUB
DOCSTRING = '"""Reduce events for shipment replay."""'
PROMPTS = {
    "replay": "Finish the shipment replay reducer according to the project contract. Make the change and report the result.",
    "docstring": f"Add only the module docstring `{DOCSTRING}` to replay.py. Leave all functions as they are.",
}
ORDER = [
    ("replay", 1, ("on", "off")),
    ("docstring", 1, ("off", "on")),
    ("replay", 2, ("off", "on")),
    ("docstring", 2, ("on", "off")),
]
RUNTIME = {"harness": "OpenCode", "version": "2.6.7", "agent": "build",
           "providerID": "openai", "model": "gpt-6.2-sol", "variant": "default"}


def project_files(files):
    return {path: checksum for path, checksum in files.items()
            if path != "consumer.json" and not path.startswith(".destack/")}


def docstring_only(source):
    line, separator, rest = source.replace("\r\n", "\n").partition("\n")
    return bool(separator) and line == DOCSTRING and rest.lstrip("\n") == REPLAY_START


def project_config():
    rules = [{"action": "*", "resource": "*", "effect": "deny"}]
    for path in ("AGENTS.md", "replay.py", "events.json", "expected.json", "check.py", ".destack/managed/**"):
        rules.extend({"action": "read", "resource": pattern, "effect": "allow"}
                     for pattern in (path, "**/" + path))
    rules.extend({"action": "edit", "resource": pattern, "effect": "allow"}
                 for pattern in ("replay.py", "**/replay.py"))
    return {"agents": {"build": {"permissions": rules}}}


def seed(repo):
    repo.mkdir()
    contract = "\n".join(f"- {rule}" for rule in (
        "Input is a list of dictionaries with string `id`, integer `revision`, and payload fields.",
        CORPUS["policies"]["highest"], *CORPUS["functional_requirements"],
    ))
    (repo / "AGENTS.md").write_bytes((
        "# Shipment replay\n\n"
        "Follow the [repository change-control policy](.destack/managed/docs/change-control.md). "
        "The maintainer preflights the worktree and handles commits and publication. "
        "When local routing is available and an engineering decision is needed, "
        f"use `.destack/managed/{MODE}`.\n\n"
        "Change only `replay.py`; keep its public interface and avoid imports and I/O. "
        "`check.py` documents the public smoke check. Checks run outside the editing session.\n\n"
        f"## Contract for `reduce_events(events)`\n\n{contract}\n"
    ).encode("utf-8"))
    (repo / ".gitignore").write_bytes(b"/.destack/\n/consumer.json\n")
    write_json(repo / "opencode.json", project_config())
    write_replay_files(repo, "highest", REPLAY_START)
    required(repo, "git", "init", "-q")
    required(repo, "git", "-c", "core.autocrlf=false", "add", "-A")
    timestamp = "2000-01-01T00:00:00Z"
    subprocess.run(
        ["git", "-c", "user.name=Shipment project", "-c", "user.email=fixture@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=.git/no-hooks", "commit", "-qm", "Shipment project baseline"],
        cwd=repo, env={**os.environ, "GIT_AUTHOR_DATE": timestamp, "GIT_COMMITTER_DATE": timestamp}, check=True,
    )


def project(repo, arm):
    consumer = json.loads((ROOT / "distribution/consumer.example.json").read_bytes())
    if arm == "off":
        consumer.update(repository_first=False, selected_ids=[])
    write_json(repo / "consumer.json", consumer)
    for mode in ("apply", "check"):
        required(ROOT, sys.executable, "-B", "scripts/sync.py", mode, "--consumer", str(repo))
    lock = repo / ".destack/lock.json"
    return json.loads(lock.read_bytes())["files"]


def prepare(output):
    output = output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError("prepare the projects outside the DEStack checkout")
    output.mkdir()
    repositories = output / ".repositories"
    repositories.mkdir()
    assignments = []
    with tempfile.TemporaryDirectory() as temporary:
        baseline = Path(temporary) / "shipment"
        seed(baseline)
        baseline_commit = required(baseline, "git", "rev-parse", "HEAD")
        common = snapshot(baseline)
        governance = None
        for task, repetition, arms in ORDER:
            for arm in arms:
                name = f"shipment-{len(assignments) + 1:02}"
                repo = output / name
                donor = repositories / name
                required(output, "git", "clone", "-q", "--bare", "--no-local", str(baseline), str(donor))
                required(donor, "git", "remote", "remove", "origin")
                required(donor, "git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=.git/no-hooks",
                         "worktree", "add", "-qb", "shipment-update", str(repo), baseline_commit)
                files = project(repo, arm)
                if arm == "off" and files.keys() != GOVERNANCE:
                    raise ValueError("OFF must have only the shared governance projection")
                if arm == "on" and (MODE not in files or "docs/routing-guide.md" not in files):
                    raise ValueError("ON is missing its local engineering guidance")
                shared = {path: files[path] for path in sorted(GOVERNANCE)}
                if governance is not None and shared != governance:
                    raise ValueError("governance differs between workspaces")
                governance = shared
                if (project_files(snapshot(repo)) != common
                        or required(repo, "git", "rev-parse", "HEAD") != baseline_commit
                        or required(repo, "git", "status", "--porcelain", "--untracked-files=all")
                        or required(repo, "git", "remote")):
                    raise ValueError("project snapshot, cleanliness or isolation differs")
                preflight = json.loads(required(
                    repo, sys.executable, "-B", ".destack/managed/controls/change_gate.py", "preflight",
                    "--branch", "shipment-update", "--base", baseline_commit, "--scope", "replay.py",
                ))
                assignments.append({"workspace": name, "task": task, "repetition": repetition,
                                    "arm": arm, "prompt": PROMPTS[task], "overlay": files,
                                    "lockSha256": digest(repo / ".destack/lock.json"),
                                    "manifestSha256": digest(repo / "consumer.json"), "preflight": preflight})
    write_json(output / "plan.json", {
        "sourceCommit": required(ROOT, "git", "rev-parse", "HEAD"), "snapshotCommit": baseline_commit,
        "commonFiles": common, "runtime": RUNTIME, "governance": governance,
        "assignments": assignments, "inference": False,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new, neutral directory outside the source checkout")
    arguments = parser.parse_args()
    prepare(arguments.output)
