"""Verify the Pstack snapshot, or import its pinned blobs from a local clone."""

import argparse
from fnmatch import fnmatchcase
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = next(entry for entry in json.loads(
    (ROOT / "references/upstream.json").read_text(encoding="utf-8")
)["upstreams"] if entry["name"] == "cursor/plugins Pstack")
SNAPSHOT = ROOT / UPSTREAM["local_path"]
LOCK = ROOT / UPSTREAM["files_lock"]


def manifest(files, commit):
    return {"commit": commit, "files": {
        path: sha256(content).hexdigest() for path, content in sorted(files.items())
    }}


def read_tree():
    if SNAPSHOT.is_symlink():
        raise ValueError("Pstack snapshot must not be a symlink")
    files = {}
    for path in SNAPSHOT.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Pstack snapshot must not contain symlinks: {path}")
        if path.is_file():
            files[path.relative_to(SNAPSHOT).as_posix()] = path.read_bytes()
    return files


def import_from(source):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(source), *args])

    remote = git("remote", "get-url", "origin").decode().strip()
    origin = remote.removesuffix(".git").removeprefix("git@github.com:")
    if origin not in ("https://github.com/cursor/plugins", "cursor/plugins"):
        raise ValueError("expected the original cursor/plugins clone")

    commit = UPSTREAM["commit"]
    with ZipFile(BytesIO(git("archive", "--format=zip", commit, "pstack"))) as archive:
        paths = {item.filename.removeprefix("pstack/") for item in archive.infolist()
                 if not item.is_dir()}
        selected = set()
        for pattern in UPSTREAM["includes"]:
            matches = {path for path in paths if fnmatchcase(path, pattern)}
            if not matches:
                raise ValueError(f"selection has no match at {commit}: {pattern}")
            selected.update(matches)
        files = {path: archive.read(f"pstack/{path}") for path in sorted(selected)}

    previous = read_tree()
    if previous or LOCK.exists():
        old_lock = json.loads(LOCK.read_text(encoding="utf-8"))
        if manifest(previous, old_lock["commit"]) != old_lock:
            raise ValueError("snapshot differs from its lock; resolve local changes first")
        removed = previous.keys() - files.keys()
        if removed:
            raise ValueError(f"review removed upstream paths before importing: {sorted(removed)}")
    for path, content in files.items():
        destination = SNAPSHOT / path
        if not destination.resolve().is_relative_to(SNAPSHOT):
            raise ValueError(f"snapshot destination escapes its root: {path}")
        if previous.get(path) != content:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
    LOCK.write_text(json.dumps(manifest(files, commit), indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-from", type=Path, help="local cursor/plugins checkout")
    args = parser.parse_args()
    if args.import_from:
        import_from(args.import_from)
    files = read_tree()
    if any(not any(fnmatchcase(path, pattern) for path in files) for pattern in UPSTREAM["includes"]):
        raise SystemExit("Pstack snapshot is missing a selected path")
    if any(not any(fnmatchcase(path, pattern) for pattern in UPSTREAM["includes"]) for path in files):
        raise SystemExit("Pstack snapshot contains an unselected path")
    if manifest(files, UPSTREAM["commit"]) != json.loads(LOCK.read_text(encoding="utf-8")):
        raise SystemExit("Pstack snapshot does not match its pinned inventory")
    print(f"Pstack {UPSTREAM['version']}: {len(files)} files match the lock")


if __name__ == "__main__":
    main()
