"""Validate an approved Git change and report checks or remote publication."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "--no-replace-objects", *args]
    ).decode("utf-8").rstrip("\n")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checkout(branch):
    root, current, common = git(
        "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir", "--git-common-dir"
    ).splitlines()
    root = Path(root).resolve()
    require(Path(current).resolve() != Path(common).resolve(), "use a linked worktree")
    require(not git("status", "--porcelain=v1", "--untracked-files=all"),
            "worktree must be clean, including untracked files")
    head = git("rev-parse", "HEAD")
    records = git("worktree", "list", "--porcelain", "-z").split("\0\0")
    expected = [f"HEAD {head}", f"branch refs/heads/{branch}"]
    require(any(
        entry[1:3] == expected and Path(entry[0].removeprefix("worktree ")).resolve() == root
        for record in records if (entry := record.split("\0"))[0].startswith("worktree ")
    ), "worktree is not registered on the authorized branch")
    return root, head


def verify_remote(root, remote, branch, head):
    require(remote in git("remote").splitlines(), "use a configured remote name")
    destinations = git("remote", "get-url", "--push", "--all", "--", remote).splitlines()
    require(len(destinations) == 1, "the approved remote must have one push destination")
    ref = f"refs/heads/{branch}"
    process = subprocess.run(
        ["git", "ls-remote", "--refs", "--exit-code", "--", destinations[0], ref],
        cwd=root, capture_output=True, encoding="utf-8", errors="replace",
    )
    # Git's ref patterns can match suffixes; accept only the exact ref.
    matches = re.findall(r"^([0-9a-f]{40})\t" + re.escape(ref) + r"$", process.stdout, re.MULTILINE)
    observed = matches[0] if process.returncode == 0 and len(matches) == 1 else None
    return {"remote": remote, "remoteRef": ref, "remoteCommit": observed,
            "remoteQueryExit": process.returncode, "remoteVerified": observed == head}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "check", "verify-push"))
    parser.add_argument("--branch", required=True, help="operator-authorized branch")
    parser.add_argument("--base", required=True, help="full SHA of the authorized base commit")
    parser.add_argument("--scope", action="append", required=True, metavar="PATH",
                        help="allowed repository path or directory; repeat as needed")
    parser.add_argument("--remote", help="operator-authorized remote name for verify-push")
    options, extra = parser.parse_known_args()
    command = extra[1:] if extra[:1] == ["--"] else []
    require(bool(command) if options.mode == "check" else not extra,
            "pass -- COMMAND after the check options only")
    require(bool(options.remote) == (options.mode == "verify-push"),
            "pass --remote NAME for verify-push only")

    require(options.branch.casefold() != "main", "main is protected by project policy")
    require(re.fullmatch(r"[0-9a-f]{40}", options.base), "pin the full base commit SHA")
    scope = sorted(set(options.scope))
    for path in scope:
        parsed = PurePosixPath(path)
        require(path == parsed.as_posix() and path != "." and not parsed.is_absolute()
                and ".." not in parsed.parts and not any(c in path for c in "\\:\n\r"),
                "scope paths must be canonical and relative to the repository")

    root, head = checkout(options.branch)
    require(git("rev-parse", f"{options.base}^{{commit}}") == options.base,
            "base must name the commit itself")
    require(git("merge-base", options.base, head) == options.base, "base is not an ancestor of HEAD")
    paths = git("diff", "--no-relative", "--no-renames", "--name-only", "-z", options.base, head)
    outside = [path for path in filter(None, paths.split("\0"))
               if not any(path == allowed or path.startswith(allowed + "/") for allowed in scope)]
    require(not outside, f"outside approved scope: {outside}")

    report = {"base": options.base, "branch": options.branch, "scope": scope,
              "commit": head, "tree": git("rev-parse", f"{head}^{{tree}}")}
    if options.mode == "preflight":
        print(json.dumps(report, indent=2))
        return 0
    if options.mode == "check":
        process = subprocess.run(command, cwd=root, stdout=sys.stderr)
        report.update(command=command, exit=process.returncode)
        exit_code = process.returncode
    else:
        report.update(verify_remote(root, options.remote, options.branch, head))
        exit_code = int(not report["remoteVerified"])
    try:
        unchanged = checkout(options.branch)[1] == head
    except ValueError:
        unchanged = False
    report["checkoutUnchanged"] = unchanged
    print(json.dumps(report, indent=2))
    return exit_code if unchanged else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Change gate: {error}") from error
