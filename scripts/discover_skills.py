"""List authorized domain skill descriptors without reading skill body text."""

import argparse
import json
from pathlib import Path

from projection import inventory, linked


def discover(repo, profile="core", allow=()):
    projection = repo / ".destack"
    manifest = repo / "consumer.json"
    if projection.exists() or projection.is_symlink() or manifest.exists():
        lock = projection / "lock.json"
        if linked(projection.lstat()) or linked(lock.lstat()):
            raise ValueError("linked projection or lock")
        base = projection / "managed"
        consumer = json.loads(manifest.read_text(encoding="utf-8"))
        authorized = json.loads(lock.read_text(encoding="utf-8"))
        actual, problems, _ = inventory(base)
        if problems or actual != authorized["files"] or authorized["version"] != consumer["version"]:
            raise ValueError("managed projection differs from its local lock")
        profile, allow = consumer["profile"], consumer["selected_ids"]
    else:
        base = repo / "catalog"
        actual = None
    if profile not in ("core", "core+data-engineering"):
        raise ValueError("unknown profile")
    if profile == "core":
        return []
    selected = []
    for path in sorted(base.glob("data-engineering/skills/*/metadata.json")):
        node = json.loads(path.read_text(encoding="utf-8"))
        if node["scope"] != "data-engineering" or node["type"] != "skill":
            continue
        if node["status"] != "approved" and not (node["status"] == "pilot" and node["id"] in allow):
            continue
        body = path.with_name("SKILL.md")
        if not body.is_file() or (actual is not None and body.relative_to(base).as_posix() not in actual):
            raise ValueError("missing locked skill body")
        selected.append({"id": node["id"], "path": body.relative_to(repo).as_posix(),
                         "status": node["status"], "triggers": node.get("triggers", []),
                         "exclusions": node.get("exclusions", [])})
    return selected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="core")
    parser.add_argument("--allow", action="append", default=[])
    args = parser.parse_args()
    try:
        print(json.dumps(discover(Path.cwd(), args.profile, args.allow), ensure_ascii=True, indent=2))
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"discovery refused: {error}") from None
