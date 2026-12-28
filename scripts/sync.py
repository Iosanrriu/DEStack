"""Safely project selected catalogue nodes into a local consumer checkout."""
from __future__ import annotations
import argparse, json, shutil, stat, subprocess, sys
from pathlib import Path, PureWindowsPath

from projection import digest, inventory, linked, packaged_links

ROOT = Path(__file__).resolve().parents[1]

def inside(path: Path, root: Path) -> bool:
    try: path.resolve().relative_to(root.resolve()); return True
    except ValueError: return False


def selected_nodes(manifest, files):
    all_nodes = {}
    for relative in files:
        path = ROOT / "catalog" / relative
        if path.name == "metadata.json":
            all_nodes[json.loads(path.read_bytes())["id"]] = path
    wanted, todo = set(), list(manifest["selected_ids"])
    while todo:
        node = todo.pop()
        if node in wanted: continue
        if node not in all_nodes: raise ValueError(f"unknown selected id: {node}")
        meta = json.loads(all_nodes[node].read_text())
        if meta["status"] in ("draft", "deprecated"):
            raise ValueError(f"inactive node cannot be distributed: {node}")
        wanted.add(node); todo.extend(meta.get("depends_on", []))
    profile = manifest["profile"]
    if profile not in ("core", "core+data-engineering"): raise ValueError("unsupported profile")
    if profile == "core" and any('/data-engineering/' in all_nodes[node].as_posix() for node in wanted): raise ValueError("core profile cannot include data-engineering")
    return [all_nodes[node] for node in sorted(wanted)]


def repository_first_files():
    """Ship the pinned slice in the same relative layout as the routing guide."""
    lock = json.loads((ROOT / "references/pstack-files.json").read_text(encoding="utf-8"))
    yield "docs/routing-guide.md", ROOT / "docs/routing-guide.md"
    yield "references/design-decisions.md", ROOT / "references/design-decisions.md"
    yield "references/pstack-files.json", ROOT / "references/pstack-files.json"
    for name in ("scripts/discover_skills.py", "scripts/projection.py"):
        yield name, ROOT / name
    for name, expected in lock["files"].items():
        relative = Path("references/pstack") / name
        source = ROOT / relative
        if not inside(source, ROOT / "references/pstack") or digest(source) != expected:
            raise ValueError(f"Pstack source does not match its pin: {name}")
        yield relative.as_posix(), source


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("mode", choices=["check", "dry-run", "apply"]); parser.add_argument("--consumer", required=True); args = parser.parse_args()
    validation = subprocess.run([sys.executable, "-B", str(ROOT / "controls/validate_catalog.py")],
                                capture_output=True, encoding="utf-8")
    if validation.returncode:
        raise SystemExit(validation.stdout or validation.stderr)
    target = Path(args.consumer).resolve(); manifest = json.loads((target / "consumer.json").read_text(encoding="utf-8"))
    if manifest.get("version") != (ROOT / "VERSION").read_text().strip(): raise ValueError("consumer version does not match source")
    managed, lock_path = target / ".destack" / "managed", target / ".destack" / "lock.json"
    for path, kind in ((managed.parent, stat.S_ISDIR), (lock_path, stat.S_ISREG)):
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if linked(info) or not kind(info.st_mode):
            raise SystemExit(f"unsafe managed path: {path.relative_to(target)}")
    old = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {"files": {}}
    # v0.1 pre-release locks accidentally included the managed prefix; normalize
    # only the lock key, never a filesystem destination.
    old["files"] = {key.removeprefix('.destack/managed/').replace('\\', '/'): value for key, value in old.get("files", {}).items()}
    desired = {}
    catalogue = ROOT / "catalog"
    files, conflicts, _ = inventory(catalogue)
    if conflicts:
        raise SystemExit(f"unsafe catalogue inventory: {sorted(conflicts)}")
    selected = selected_nodes(manifest, files)

    def add(relative, source, source_hash=None):
        path = Path(relative)
        if path.is_absolute() or PureWindowsPath(relative).drive or ".." in path.parts or not path.parts:
            raise ValueError(f"unsafe destination: {relative}")
        if relative in desired:
            raise ValueError(f"duplicate destination: {relative}")
        desired[relative] = (source, managed / relative, source_hash or digest(source))

    for relative in ("docs/change-control.md", "controls/change_gate.py"):
        add(relative, ROOT / relative)

    documents = []
    for meta in selected:
        prefix = meta.parent.relative_to(catalogue).as_posix() + "/"
        for relative, source_hash in files.items():
            if relative.startswith(prefix):
                add(relative, catalogue / relative, source_hash)
                if relative.endswith(".md"):
                    documents.append(relative)
    if missing := list(packaged_links(catalogue, documents, desired)):
        raise SystemExit("\n".join(missing))
    if manifest.get("repository_first"):
        if "core.skill.destack-mode" not in manifest["selected_ids"]:
            raise ValueError("repository_first requires core.skill.destack-mode")
        for relative, source in repository_first_files():
            add(relative, source)
    if any(json.loads(meta.read_text())["id"] == "data-engineering.skill.data-replay-lab" for meta in selected):
        for source in (ROOT / "labs").glob("**/*"):
            relative_source = source.relative_to(ROOT / "labs")
            if source.is_file() and "consumer" not in relative_source.parts and "__pycache__" not in relative_source.parts and source.name != "routing-decisions.jsonl":
                relative = Path("labs") / source.relative_to(ROOT / "labs")
                add(relative.as_posix(), source)
    actual, problems, directories = inventory(managed)
    problems.extend(("additional", relative) for relative in actual.keys() - old["files"].keys() - desired.keys())
    problems.extend(("directory at file path", relative) for relative in directories & desired.keys())
    existing_names = {relative.casefold(): relative for relative in actual.keys() | directories}
    for relative in desired:
        for path in (Path(relative), *Path(relative).parents):
            name = path.as_posix()
            if existing_names.get(name.casefold(), name) != name:
                problems.append(("conflicting spelling", name))
    plan = [(f"conflict ({reason})", relative, None, None, None) for reason, relative in problems]
    for relative, (source, destination, source_hash) in desired.items():
        locked, found = old["files"].get(relative), actual.get(relative)
        if locked is None and found is None:
            state = "write"
        elif found is None:
            state = "conflict (missing)"
        elif locked is None or found != locked:
            state = "conflict (unowned or modified)"
        else:
            state = "same" if source_hash == locked else "write"
        plan.append((state, relative, source, destination, source_hash))
    for relative, locked in old["files"].items():
        if relative not in desired:
            state = "delete" if actual.get(relative) == locked and relative in actual else "conflict (missing or modified)"
            plan.append((state, relative, None, managed / relative, None))
    plan.sort(key=lambda item: item[1]); print("\n".join(f"{state}: {relative}" for state, relative, *_ in plan) or "no selected files")
    version = manifest["version"]
    if args.mode == "check":
        raise SystemExit(int(old.get("version") != version or any(state != "same" for state, *_ in plan)))
    if args.mode == "apply":
        if any(state.startswith("conflict") for state, *_ in plan):
            raise SystemExit("refusing changes to a divergent managed projection")
        for state, _, source, destination, _ in plan:
            if state == "write": destination.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(source, destination)
            elif state == "delete":
                destination.unlink()
                for parent in destination.parents:
                    if parent == managed or any(parent.iterdir()):
                        break
                    parent.rmdir()
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock = {"version": version, "files": {key: value[2] for key, value in desired.items()}}
        lock_path.write_bytes((json.dumps(lock, sort_keys=True, indent=2) + "\n").encode("utf-8"))
if __name__ == "__main__": main()
