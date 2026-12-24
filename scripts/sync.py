"""Safely project selected catalogue nodes into a local consumer checkout."""
from __future__ import annotations
import argparse, hashlib, json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def digest(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def inside(path: Path, root: Path) -> bool:
    try: path.resolve().relative_to(root.resolve()); return True
    except ValueError: return False

def selected_nodes(manifest):
    all_nodes = {json.loads(p.read_text())["id"]: p for p in ROOT.glob("catalog/**/metadata.json")}
    wanted, todo = set(), list(manifest["selected_ids"])
    while todo:
        node = todo.pop()
        if node in wanted: continue
        if node not in all_nodes: raise ValueError(f"unknown selected id: {node}")
        meta = json.loads(all_nodes[node].read_text())
        if meta["status"] == "draft": raise ValueError(f"draft node cannot be distributed: {node}")
        wanted.add(node); todo.extend(meta.get("depends_on", []))
    profile = manifest["profile"]
    if profile not in ("core", "core+data-engineering"): raise ValueError("unsupported profile")
    if profile == "core" and any('/data-engineering/' in all_nodes[node].as_posix() for node in wanted): raise ValueError("core profile cannot include data-engineering")
    return [all_nodes[node] for node in sorted(wanted)]

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("mode", choices=["check", "dry-run", "apply"]); parser.add_argument("--consumer", required=True); args = parser.parse_args()
    target = Path(args.consumer).resolve(); manifest = json.loads((target / "consumer.json").read_text(encoding="utf-8"))
    if manifest.get("version") != (ROOT / "VERSION").read_text().strip(): raise ValueError("consumer version does not match source")
    managed, lock_path = target / ".destack" / "managed", target / ".destack" / "lock.json"
    old = json.loads(lock_path.read_text()) if lock_path.exists() else {"files": {}}
    # v0.1 pre-release locks accidentally included the managed prefix; normalize
    # only the lock key, never a filesystem destination.
    old["files"] = {key.removeprefix('.destack/managed/').replace('\\', '/'): value for key, value in old.get("files", {}).items()}
    desired = {}
    selected = selected_nodes(manifest)
    for meta in selected:
        for source in meta.parent.iterdir():
            if source.is_file():
                relative = meta.parent.relative_to(ROOT / "catalog") / source.name; destination = managed / relative
                if not inside(destination, managed) or not inside(destination, target): raise ValueError(f"unsafe destination: {relative}")
                desired[relative.as_posix()] = (source, destination, digest(source))
    if any(json.loads(meta.read_text())["id"] == "data-engineering.skill.data-replay-lab" for meta in selected):
        for source in (ROOT / "labs").glob("**/*"):
            relative_source = source.relative_to(ROOT / "labs")
            if source.is_file() and "consumer" not in relative_source.parts and "__pycache__" not in relative_source.parts and source.name != "routing-decisions.jsonl":
                relative = Path("labs") / source.relative_to(ROOT / "labs")
                destination = managed / relative
                if not inside(destination, managed) or not inside(destination, target): raise ValueError(f"unsafe resource destination: {relative}")
                desired[relative.as_posix()] = (source, destination, digest(source))
    plan = []
    for relative, (source, destination, source_hash) in desired.items():
        locked, actual = old["files"].get(relative), digest(destination) if destination.exists() else None
        state = "write" if locked is None and actual is None else "conflict" if locked is None or actual != locked else "same" if source_hash == locked else "write"
        plan.append((state, relative, source, destination, source_hash))
    for relative, locked in old["files"].items():
        if relative not in desired:
            destination = managed / relative
            if not inside(destination, managed) or not inside(destination, target): raise ValueError(f"unsafe locked destination: {relative}")
            actual = digest(destination) if destination.exists() else None
            plan.append(("delete" if actual == locked else "conflict", relative, None, destination, None))
    plan.sort(key=lambda item: item[1]); print("\n".join(f"{state}: {relative}" for state, relative, *_ in plan) or "no selected files")
    if args.mode == "check": raise SystemExit(1 if any(state != "same" for state, *_ in plan) else 0)
    if args.mode == "apply":
        if any(state == "conflict" for state, *_ in plan): raise SystemExit("refusing collision or changed managed file")
        for state, _, source, destination, _ in plan:
            if state == "write": destination.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(source, destination)
            elif state == "delete": destination.unlink()
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text(json.dumps({"version": (ROOT / "VERSION").read_text().strip(), "files": {key: value[2] for key, value in desired.items()}}, indent=2) + "\n")
if __name__ == "__main__": main()
