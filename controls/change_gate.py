"""Authorize a local Git change and, optionally, record a check against HEAD."""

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "check"))
    parser.add_argument("--branch", required=True, help="operator-authorized branch")
    parser.add_argument("--base", required=True, help="full SHA of the authorized base commit")
    parser.add_argument("--scope", action="append", required=True, metavar="PATH",
                        help="allowed repository path or directory; repeat as needed")
    options, extra = parser.parse_known_args()
    command = extra[1:] if extra[:1] == ["--"] else []
    require((options.mode == "preflight" and not extra) or (options.mode == "check" and command),
            "pass -- COMMAND after the check options only")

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
    if command:
        process = subprocess.run(command, cwd=root, stdout=sys.stderr)
        report.update(command=command, exit=process.returncode)
        try:
            unchanged = checkout(options.branch)[1] == head
        except ValueError:
            unchanged = False
        report["checkoutUnchanged"] = unchanged
        print(json.dumps(report, indent=2))
        return process.returncode if unchanged else 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Change gate: {error}") from error
