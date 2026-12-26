"""Validate the small, JSON-backed DEStack catalogue without third-party packages."""
from __future__ import annotations

import json
import re
import sys
from urllib.parse import urlparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "catalog/schema.json").read_text(encoding="utf-8"))
ID = re.compile(r"^[a-z][a-z0-9-]*(\.[a-z][a-z0-9-]*){2,}$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
DOCUMENT = {"principle": "PRINCIPLE.md", "practice": "PRACTICE.md", "playbook": "PLAYBOOK.md", "skill": "SKILL.md"}
SOURCE_KINDS = {"inspired-by", "adapted-from", "verbatim", "own-proposal", "local-existing"}


def nodes():
    for path in sorted((ROOT / "catalog").glob("**/metadata.json")):
        yield path, json.loads(path.read_text(encoding="utf-8"))


def frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not match:
        return {}
    return dict(re.findall(r"^(name|description):\s*(.+)$", match.group(1), re.M))


def main() -> int:
    errors, seen, all_nodes = [], {}, list(nodes())
    for skill in sorted((ROOT / "catalog").rglob("SKILL.md")):
        if not skill.with_name("metadata.json").is_file():
            errors.append(f"{skill.relative_to(ROOT)}: missing metadata.json")
    ids = {data.get("id") for _, data in all_nodes}
    for path, data in all_nodes:
        label = path.relative_to(ROOT).as_posix()
        for key in SCHEMA["required"]:
            if not data.get(key): errors.append(f"{label}: missing {key}")
        for key, allowed in (("type", SCHEMA["types"]), ("scope", SCHEMA["scopes"]), ("status", SCHEMA["statuses"]), ("stage", SCHEMA["stages"])):
            if data.get(key) not in allowed: errors.append(f"{label}: invalid {key}")
        node_id = data.get("id")
        if not isinstance(node_id, str) or not ID.fullmatch(node_id): errors.append(f"{label}: invalid stable id")
        if not isinstance(data.get("version"), str) or not SEMVER.fullmatch(data["version"]): errors.append(f"{label}: invalid semantic version")
        if node_id in seen: errors.append(f"duplicate id: {node_id}")
        seen[node_id] = path
        for relation in ("depends_on", "related", "principles", "implements"):
            for target in data.get(relation, []):
                if target not in ids: errors.append(f"{label}: {relation} references missing {target}")
        if not isinstance(data.get("sources"), list) or not data["sources"]:
            errors.append(f"{label}: sources must be non-empty")
        else:
            for source in data["sources"]:
                if source.get("kind") not in SOURCE_KINDS or not source.get("project") or not source.get("locator"):
                    errors.append(f"{label}: source needs kind, project and locator")
                if source.get("kind") != "own-proposal" and not source.get("url"):
                    errors.append(f"{label}: non-own source needs URL")
                if source.get("url") and urlparse(source["url"]).scheme not in {"http", "https"}:
                    errors.append(f"{label}: source URL must be http(s)")
        document = path.parent / DOCUMENT.get(data.get("type"), "")
        if not document.is_file(): errors.append(f"{label}: missing canonical {document.name}")
        if document.is_file():
            for target in re.findall(r"\]\(([^)#]+)(?:#[^)]+)?\)", document.read_text(encoding="utf-8")):
                if not urlparse(target).scheme and not (document.parent / target).resolve().is_file():
                    errors.append(f"{label}: broken relative link {target}")
        if data.get("type") == "skill":
            skill = path.parent / "SKILL.md"
            fm = frontmatter(skill) if skill.exists() else {}
            if not fm.get("name") or not fm.get("description"):
                errors.append(f"{label}: skill needs SKILL.md name and description")
            if fm.get("name") != path.parent.name:
                errors.append(f"{label}: skill name must match kebab-case directory")
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", fm.get("name", "")) or len(fm.get("name", "")) > 64:
                errors.append(f"{label}: invalid skill name")
            if len(fm.get("description", "")) > 1024:
                errors.append(f"{label}: skill description exceeds 1024 characters")
    graph = {data["id"]: data.get("depends_on", []) for _, data in all_nodes if data.get("id")}
    visiting, visited = set(), set()
    def visit(node):
        if node in visiting: errors.append(f"dependency cycle at {node}"); return
        if node not in visited:
            visiting.add(node)
            for child in graph.get(node, []): visit(child)
            visiting.remove(node); visited.add(node)
    for node in graph: visit(node)
    if errors:
        print("CATALOG INVALID\n" + "\n".join(f"- {x}" for x in errors)); return 1
    print(f"CATALOG VALID: {len(all_nodes)} nodes, {len([d for _, d in all_nodes if d['type']=='skill'])} skills")
    return 0


if __name__ == "__main__": raise SystemExit(main())
