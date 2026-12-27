"""Check an approved DEStack change before editing, recording, and review."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", "--literal-pathspecs", *args])


def text(*args):
    return git(*args).decode("utf-8").rstrip("\n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Plan:
    branch: str
    base_ref: str
    base: str
    scope: frozenset[str]

    @classmethod
    def read(cls, raw):
        plan = json.loads(raw)
        require(isinstance(plan, dict) and set(plan) == {"branch", "base_ref", "base", "scope"},
                "expected branch, base_ref, base and scope in the plan")
        branch, base_ref, base, scope = (plan[key] for key in ("branch", "base_ref", "base", "scope"))
        for ref in (branch, base_ref):
            require(isinstance(ref, str) and bool(ref), "expected a named ref")
            git("check-ref-format", f"refs/heads/{ref}")
        require(branch.casefold() not in {"main", base_ref.casefold()}, "protected target branch")
        require(isinstance(base, str) and re.fullmatch(r"[0-9a-f]{40}", base), "pin a full base SHA")
        require(isinstance(scope, list) and bool(scope), "scope must list exact repo-relative paths")
        for path in scope:
            require(isinstance(path, str) and not any(char in path for char in "\\:\0\r\n"),
                    "invalid scope path")
            parsed = PurePosixPath(path)
            require(not parsed.is_absolute() and path == parsed.as_posix()
                    and path != "." and ".." not in parsed.parts, "invalid scope path")
        return cls(branch, base_ref, base, frozenset(scope))


def check_base(plan):
    require(text("remote", "get-url", "origin") in {
        "https://github.com/Iosanrriu/DEStack.git",
        "https://github.com/Iosanrriu/DEStack",
        "git@github.com:Iosanrriu/DEStack.git",
    }, "origin is not Iosanrriu/DEStack")
    require(text("rev-parse", "--verify", f"refs/remotes/origin/{plan.base_ref}^{{commit}}") == plan.base,
            "fetched base ref differs from the approved SHA")


def clean_head():
    require(not git("--no-optional-locks", "status", "--porcelain=v1", "--untracked-files=all"),
            "worktree has tracked or untracked changes")
    return text("rev-parse", "HEAD")


def linked_worktree(plan, head):
    root = Path(text("rev-parse", "--show-toplevel")).resolve()
    git_dir = Path(text("rev-parse", "--absolute-git-dir")).resolve()
    common = Path(text("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
    require(git_dir != common, "primary checkout cannot record a substantive change")
    branch = f"branch refs/heads/{plan.branch}"
    entries = text("worktree", "list", "--porcelain", "-z").split("\0\0")
    registered = any(
        Path(fields[0].removeprefix("worktree ")).resolve() == root
        and fields[1:3] == [f"HEAD {head}", branch] and "locked" not in fields
        and not any(field.startswith(("prunable", "locked ")) for field in fields[3:])
        for entry in entries if (fields := entry.split("\0"))[0].startswith("worktree ")
    )
    require(registered, "not the registered, unlocked linked worktree for the approved branch")
    return root, git_dir


def changed_paths(base, head):
    paths = text("diff", "--no-relative", "--no-renames", "--name-only", "-z", base, head)
    return set(filter(None, paths.split("\0")))


def require_parent(commit, parent):
    require(text("rev-list", "--parents", "-n", "1", commit).split() == [commit, parent],
            "expected a single source commit over base and an evidence-only child")


def json_bytes(data):
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8")


def source_evidence(plan, plan_path, raw, source):
    require_parent(source, plan.base)
    paths = changed_paths(plan.base, source)
    require(plan_path in paths, "approved plan must be included in the source commit")
    require(paths <= plan.scope, f"outside approved scope: {sorted(paths - plan.scope)}")
    artifacts = {}
    for entry in git("ls-tree", "--full-tree", "-z", source, "--", *sorted(paths)).split(b"\0"):
        if entry:
            info, path = entry.split(b"\t", 1)
            mode, kind, oid = info.split()
            require(kind == b"blob", "source evidence only supports file blobs")
            artifacts[path.decode("utf-8")] = {
                "mode": mode.decode("ascii"),
                "sha256": sha256(git("cat-file", "blob", oid.decode("ascii"))).hexdigest(),
            }
    return {
        "change": plan_path,
        "branch": plan.branch,
        "base_ref": plan.base_ref,
        "base": plan.base,
        "base_tree": text("rev-parse", f"{plan.base}^{{tree}}"),
        "source": source,
        "source_tree": text("rev-parse", f"{source}^{{tree}}"),
        "plan_sha256": sha256(raw).hexdigest(),
        "artifacts": artifacts,
        "deleted": sorted(paths - artifacts.keys()),
        "checks": {"git diff --check": 0},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    preflight = modes.add_parser("preflight", help="authorize a clean linked worktree at the pinned base")
    preflight.add_argument("plan", type=Path, help="approved plan file; may be outside the repo")
    record = modes.add_parser("record", help="check the source commit and write the evidence file")
    record.add_argument("plan", type=Path, help="committed plan path from the repo root")
    verify = modes.add_parser("verify", help="recheck an evidence commit from a checkout of its source parent")
    verify.add_argument("plan", type=Path, help="committed plan path from the repo root")
    verify.add_argument("--head", required=True, help="exact evidence commit published by the branch")
    verify.add_argument("--branch", required=True, help="branch advertised by the CI event")
    verify.add_argument("--base-ref", help="base branch advertised by a PR event")
    verify.add_argument("--base-sha", help="base commit advertised by a PR event")
    args = parser.parse_args()

    head = clean_head()
    if args.mode == "preflight":
        raw = args.plan.read_bytes()
        plan = Plan.read(raw)
        check_base(plan)
        require(head == plan.base, "preflight requires HEAD exactly at the pinned base")
        _, git_dir = linked_worktree(plan, head)
        receipt = git_dir / "destack-change.preflight"
        digest = sha256(raw).hexdigest().encode("ascii")
        try:
            with receipt.open("xb") as stream:
                stream.write(digest)
        except FileExistsError:
            require(receipt.read_bytes() == digest, "worktree has a receipt for a different plan")
        print(f"Authorized {plan.branch} at {head} ({text('rev-parse', 'HEAD^{tree}')})")
        return

    plan_path = args.plan.as_posix()
    raw = git("show", f"{head}:{plan_path}")
    plan = Plan.read(raw)
    check_base(plan)
    evidence_path = args.plan.with_suffix(".evidence.json")
    relative_evidence = evidence_path.as_posix()
    require(relative_evidence not in plan.scope, "evidence must be separate from the source scope")
    if args.mode == "record":
        root, git_dir = linked_worktree(plan, head)
        receipt = git_dir / "destack-change.preflight"
        require(receipt.is_file() and receipt.read_bytes() == sha256(raw).hexdigest().encode("ascii"),
                "missing matching local preflight receipt")
    else:
        require(args.branch == plan.branch, "CI branch differs from the approved branch")
        require((args.base_ref, args.base_sha) in {(None, None), (plan.base_ref, plan.base)},
                "PR base differs from the approved ref or SHA")
        require(re.fullmatch(r"[0-9a-f]{40}", args.head), "pin the exact evidence commit")
        require_parent(args.head, head)
        require(changed_paths(head, args.head) == {relative_evidence},
                "the final commit must contain only the evidence file")
        require(git("ls-tree", "--full-tree", args.head, "--", relative_evidence).startswith(b"100644 blob "),
                "evidence must be a regular data file")

    evidence = json_bytes(source_evidence(plan, plan_path, raw, head))
    if args.mode == "verify":
        require(git("show", f"{args.head}:{relative_evidence}") == evidence, "stale or invalid source evidence")
    git("diff", "--no-relative", "--check", plan.base, head)
    if args.mode == "record":
        target = root / evidence_path
        require(target.resolve().is_relative_to(root), "evidence path escapes the worktree")
        with target.open("xb") as stream:
            stream.write(evidence)
    print(f"{args.mode}: source {head} checked against {plan.base}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        detail = error.output.decode("utf-8", errors="replace").strip() if error.output else str(error)
        raise SystemExit(f"Change gate: {detail}") from error
    except (ValueError, OSError) as error:
        raise SystemExit(f"Change gate: {error}") from error
