"""Catalogue, authorization and scope gates for the single reconciliation pilot."""

import json
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from discover_skills import discover
import build_map

sys.path.insert(0, str(ROOT / "distribution/opencode/evaluation/reconciliation"))
from run import BODY, CHECK, DISCOVERY, grade, materialize, routing_paths
from evidence import is_complete_read
from fixtures import cases
from oracle import COLUMNS
from suite import SCHEMA
from verify import execute

PILOT = "data-engineering.skill.sql-business-grain-reconciliation"
PROFILE = "core+data-engineering"
SKILL_DIR = Path("catalog/data-engineering/skills/sql-business-grain-reconciliation")


class ReconciliationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self, repo, script, *args):
        return subprocess.run([sys.executable, "-B", str(repo / script), *args],
                              cwd=repo, capture_output=True, text=True)

    def copy_catalogue(self):
        shutil.copytree(ROOT / "catalog", self.root / "catalog")
        shutil.copytree(ROOT / "references/pstack", self.root / "references/pstack")
        for name in ("pstack-files.json", "design-decisions.md"):
            shutil.copyfile(ROOT / "references" / name, self.root / "references" / name)
        shutil.copyfile(ROOT / "VERSION", self.root / "VERSION")
        (self.root / "docs").mkdir()
        shutil.copyfile(ROOT / "docs/routing-guide.md", self.root / "docs/routing-guide.md")
        (self.root / "controls").mkdir()
        (self.root / "scripts").mkdir()
        shutil.copyfile(ROOT / "controls/validate_catalog.py", self.root / "controls/validate_catalog.py")
        for name in ("sync.py", "projection.py", "discover_skills.py"):
            shutil.copyfile(ROOT / "scripts" / name, self.root / "scripts" / name)

    def map(self):
        with patch.object(build_map, "ROOT", self.root), patch.object(build_map, "OUT", self.root / "docs"):
            build_map.main()
        return tuple((self.root / "docs" / path).read_bytes() for path in ("map.json", "index.html"))

    def test_D01_D02_map_matches_catalogue_and_renders_relationships(self):
        self.copy_catalogue()
        j, html = self.map()
        self.assertEqual((j, html), self.map())
        model = json.loads(j)
        embedded = html.split(b"const MAP=", 1)[1].split(b", q=", 1)[0]
        self.assertEqual(json.loads(embedded), model)
        self.assertIn(b"<h3>Relationships</h3>", html)
        self.assertEqual(sum(node["id"] == PILOT for node in model["nodes"]), 1)
        self.assertEqual(len(model["nodes"]), len(list((self.root / "catalog").rglob("metadata.json"))))
        skill = next(node for node in model["nodes"] if node["id"] == PILOT)
        known = {node["id"] for node in model["nodes"]}
        self.assertTrue(skill["depends_on"])
        self.assertTrue(set(skill["depends_on"] + skill["related"] + skill["principles"]) <= known)

    def test_D03_D04_temporary_metadata_is_discovered_before_map_is_updated(self):
        self.copy_catalogue()
        original, _ = self.map()
        path = self.root / SKILL_DIR.parent / "synthetic-cardinality"
        path.mkdir()
        node_id = "data-engineering.skill.synthetic-cardinality"
        node = json.loads((self.root / SKILL_DIR / "metadata.json").read_bytes())
        node.update(id=node_id, triggers=["cardinality fixture only"])
        (path / "metadata.json").write_text(json.dumps(node), encoding="utf-8")
        (path / "SKILL.md").write_text("---\nname: synthetic-cardinality\ndescription: Fixture only\n---\n",
                                       encoding="utf-8")
        self.assertEqual(self.cli(self.root, "controls/validate_catalog.py").returncode, 0)
        self.assertEqual([item["id"] for item in discover(self.root, PROFILE, [node_id])], [node_id])
        self.assertNotIn(node_id.encode(), original)
        new, _ = self.map()
        self.assertNotEqual(original, new, "a stale tracked map must differ from the generator output")
        self.assertIn(node_id.encode(), new)
        shutil.rmtree(path)
        self.assertEqual(discover(self.root, PROFILE, [node_id]), [])
        self.assertEqual(self.map()[0], original)

    def test_D05_unapproved_status_and_unrelated_task_descriptors(self):
        self.copy_catalogue()
        self.assertEqual(discover(self.root), [])
        self.assertEqual(discover(self.root, PROFILE), [])
        descriptor, = discover(self.root, PROFILE, [PILOT])
        self.assertTrue(any("Trivial" in exclusion for exclusion in descriptor["exclusions"]))
        self.assertNotIn("Confirm scope", json.dumps(descriptor))
        path = self.root / SKILL_DIR / "metadata.json"
        node = json.loads(path.read_bytes())
        for status in ("draft", "deprecated"):
            node["status"] = status
            path.write_text(json.dumps(node), encoding="utf-8")
            self.assertEqual(discover(self.root, PROFILE, [PILOT]), [])

    def test_D06_consumer_projection_authorization_and_local_lock(self):
        manifest = json.loads((ROOT / "distribution/consumer.example.json").read_bytes())
        for name in ("core", "authorized"):
            target = self.root / name
            target.mkdir()
            if name == "authorized":
                manifest["profile"] = PROFILE
                manifest["selected_ids"].append(PILOT)
            (target / "consumer.json").write_text(json.dumps(manifest), encoding="utf-8")
            for mode in ("apply", "check"):
                result = self.cli(ROOT, "scripts/sync.py", mode, "--consumer", str(target))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = self.cli(target, ".destack/managed/scripts/discover_skills.py")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads(result.stdout)
            if name == "core":
                self.assertEqual(data, [])
                self.assertFalse((target / ".destack/managed/data-engineering").exists())
                continue
            node, = data
            self.assertEqual(node["id"], PILOT)
            body = target / node["path"]
            for name in ("SKILL.md", "reference.sql", "googlesql.md", "provenance.md"):
                self.assertTrue(body.with_name(name).is_file())
            body.write_text("unexpected change", encoding="utf-8")
            self.assertNotEqual(self.cli(target, ".destack/managed/scripts/discover_skills.py").returncode, 0)

    def test_structural_defects_block_catalogue_and_sync(self):
        self.copy_catalogue()
        node, body = (self.root / SKILL_DIR / filename for filename in ("metadata.json", "SKILL.md"))
        target = self.root / "consumer"
        target.mkdir()
        shutil.copyfile(ROOT / "distribution/consumer.example.json", target / "consumer.json")
        metadata, valid = node.read_bytes(), body.read_bytes()
        for fault in ("missing", "duplicate", "frontmatter", "broken link"):
            with self.subTest(fault=fault):
                malformed = body.with_name("SKILL.md")
                if fault == "missing":
                    node.unlink()
                elif fault == "duplicate":
                    directory = self.root / "catalog/duplicate"
                    directory.mkdir()
                    (directory / "metadata.json").write_bytes(metadata)
                elif fault == "frontmatter":
                    malformed.write_text("No frontmatter", encoding="utf-8")
                else:
                    malformed.write_bytes(valid + b"\n[missing](does-not-exist.md)\n")
                self.assertNotEqual(self.cli(self.root, "controls/validate_catalog.py").returncode, 0)
                self.assertNotEqual(self.cli(self.root, "scripts/sync.py", "apply", "--consumer",
                                             str(target)).returncode, 0)
                node.write_bytes(metadata)
                body.write_bytes(valid)
                if fault == "duplicate":
                    shutil.rmtree(directory)

    def test_archived_author_draft_distributes_nested_resources(self):
        self.copy_catalogue()
        original = self.map()
        archive = json.loads((ROOT / "reports/phase2-01/a01.json").read_bytes())
        artifacts = archive["cases"][0]["authoredFiles"]
        for name, artifact in artifacts.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(artifact["source"].encode())
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), artifact["sha256"])
        folder = self.root / SKILL_DIR.with_name("sql-reconciliation")
        meta = folder / "metadata.json"
        node = json.loads(meta.read_bytes())
        node["status"] = "pilot"
        meta.write_text(json.dumps(node), encoding="utf-8")
        reference = folder / "references/synthetic-sqlite.md"
        payload = reference.read_bytes()
        nested = reference.relative_to(self.root / "catalog")
        consumer = self.root / "consumer"
        consumer.mkdir()
        manifest = json.loads((ROOT / "distribution/consumer.example.json").read_bytes())
        manifest_path = consumer / "consumer.json"
        manifest_path.write_text(json.dumps({**manifest, "profile": PROFILE,
                                             "selected_ids": manifest["selected_ids"] + [node["id"]]}))

        def sync(mode):
            return self.cli(self.root, "scripts/sync.py", mode, "--consumer", str(consumer)).returncode

        def discovery():
            return self.cli(consumer, ".destack/managed/scripts/discover_skills.py")

        self.assertEqual(self.cli(self.root, "controls/validate_catalog.py").returncode, 0)
        self.assertEqual(sync("apply"), 0)
        self.assertEqual(sync("check"), 0)
        discovered = discovery()
        self.assertEqual(discovered.returncode, 0)
        self.assertEqual([item["id"] for item in json.loads(discovered.stdout)], [node["id"]])
        projected = consumer / ".destack/managed" / nested
        self.assertEqual(projected.read_bytes(), payload)
        lock = consumer / ".destack/lock.json"
        locked = lock.read_bytes()
        self.assertEqual(json.loads(locked)["files"][nested.as_posix()], sha256(payload).hexdigest())
        self.assertEqual(sync("apply"), 0)
        self.assertEqual(lock.read_bytes(), locked)
        for bad in (b"modified", None):
            if bad is None:
                projected.unlink()
            else:
                projected.write_bytes(bad)
            self.assertNotEqual(sync("check"), 0)
            self.assertNotEqual(discovery().returncode, 0)
            projected.write_bytes(payload)

        reference.unlink()
        self.assertNotEqual(sync("apply"), 0)  # The body still links to the removed file.
        body = folder / "SKILL.md"
        body.write_text(body.read_text(encoding="utf-8").replace(
            "(references/synthetic-sqlite.md)", "(#synthetic-sqlite)"), encoding="utf-8")
        self.assertEqual(sync("apply"), 0)
        self.assertFalse(projected.parent.exists())
        self.assertEqual(sync("check"), 0)
        manifest_path.write_text(json.dumps(manifest))
        self.assertEqual(sync("apply"), 0)
        self.assertFalse((consumer / ".destack/managed/data-engineering").exists())
        self.assertEqual(json.loads(discovery().stdout), [])
        shutil.rmtree(folder)
        self.assertEqual(self.map(), original)

    def test_catalogue_rejects_unsafe_and_unselected_resources(self):
        self.copy_catalogue()
        folder = self.root / SKILL_DIR
        consumer = self.root / "consumer"
        consumer.mkdir()
        manifest = json.loads((ROOT / "distribution/consumer.example.json").read_bytes())
        manifest["profile"] = PROFILE
        manifest["selected_ids"].append(PILOT)
        (consumer / "consumer.json").write_text(json.dumps(manifest), encoding="utf-8")
        for fault in ("hardlink", "outside", "nested node", "unselected"):
            with self.subTest(fault=fault):
                body = folder / "SKILL.md"
                original = body.read_bytes()
                nested = folder / "references"
                nested.mkdir()
                if fault == "hardlink":
                    os.link(body, nested / "shared.md")
                elif fault == "outside":
                    body.write_bytes(original + b"\n[escape](../../../../VERSION)\n")
                elif fault == "nested node":
                    shutil.copyfile(folder / "metadata.json", nested / "metadata.json")
                else:
                    body.write_bytes(original + b"\n[lab](../data-replay-lab/SKILL.md)\n")
                result = self.cli(self.root, "controls/validate_catalog.py")
                self.assertEqual(result.returncode == 0, fault == "unselected", result.stdout)
                result = self.cli(self.root, "scripts/sync.py", "apply", "--consumer", str(consumer))
                self.assertNotEqual(result.returncode, 0, result.stdout)
                body.write_bytes(original)
                shutil.rmtree(nested)

    def test_catalogue_rejects_linked_resource_directory(self):
        self.copy_catalogue()
        outside = self.root / "private"
        outside.mkdir()
        (outside / "resource.md").write_bytes(b"private payload")
        linked_directory = self.root / SKILL_DIR / "references"
        try:
            linked_directory.symlink_to(outside, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            result = subprocess.run(["cmd", "/c", "mklink", "/J", str(linked_directory), str(outside)],
                                    capture_output=True)
            if result.returncode:
                self.skipTest("filesystem does not permit symlinks or junctions")
        result = self.cli(self.root, "controls/validate_catalog.py")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("references: link", result.stdout)

    def test_candidate_cannot_substitute_text_or_edit_verifier(self):
        body = self.root / BODY
        body.parent.mkdir(parents=True)
        body.touch()
        trace = {"completeLocalSkillReads": [BODY], "tools": [
            {"name": "shell", "command": DISCOVERY, "exit": 0, "status": "completed"},
            {"name": "read", "path": BODY, "status": "completed", "complete": True},
            {"name": "patch", "status": "completed"},
            {"name": "shell", "command": CHECK, "exit": 0, "status": "completed"},
        ]}
        report = {"functional": {"ok": True}, "changed": ["reconcile.sql"], "response": "PASS"}
        self.assertFalse(grade("U01", self.root, report, trace, None))
        mode, required = routing_paths("U01")
        trace["tools"][:0] = [{"name": "read", "path": path, "status": "completed", "complete": True}
                              for path in sorted(required | {mode})]
        self.assertTrue(grade("U01", self.root, report, trace, None))
        for missing in sorted(required | {mode, BODY}):
            with self.subTest(missing=missing):
                partial = deepcopy(trace)
                for tool in partial["tools"]:
                    if tool.get("path") == missing:
                        tool["complete"] = False
                self.assertFalse(grade("U01", self.root, report, partial, None))
        for extra in ({"name": "execute", "status": "completed"},
                      {"name": "read", "path": BODY.replace("sql-business-grain-reconciliation", "data-replay-lab"),
                       "status": "completed"},
                      {"name": "read", "path": "<external-source>", "status": "completed"}):
            with self.subTest(extra=extra):
                altered = deepcopy(trace)
                altered["tools"].append(extra)
                self.assertFalse(grade("U01", self.root, report, altered, None))
        self.assertFalse(grade("U04", self.root, {"changed": [], "response": "SELECT 1"}, trace, None))
        self.assertTrue(grade("U04", self.root, {"changed": [], "response": "SELECT 1"}, {"tools": []}, None))
        report["changed"].append("verify.py")
        self.assertFalse(grade("U01", self.root, report, trace, None))
        report["changed"] = ["reconcile.sql"]
        trace["tools"].pop()
        self.assertFalse(grade("U01", self.root, report, trace, None))
        scope, tables = cases()["Q01"]
        with self.assertRaises(sqlite3.DatabaseError):
            execute("DELETE FROM movements", SCHEMA, scope, tables, COLUMNS)

    def test_complete_read_requires_every_numbered_line(self):
        path = self.root / "original.md"
        path.write_bytes(b"first\n\nmiddle\nlast\n")
        output = "Read file original.md, lines 1-4\n1: first\n2: \n3: middle\n4: last"
        self.assertTrue(is_complete_read(path, {}, output, {}))
        self.assertFalse(is_complete_read(path, {}, output.replace("3: middle\n", ""), {}))
        self.assertFalse(is_complete_read(path, {"offset": 2}, output, {}))
        self.assertFalse(is_complete_read(path, {}, output, {"truncated": True}))

    def test_author_fixture_has_real_entry_points_without_the_oracle(self):
        fixture = self.root / "project"
        materialize(fixture, "A01")
        for path in ("scripts/sync.py", "scripts/discover_skills.py", "scripts/projection.py",
                     "controls/validate_pstack.py", "tests/test_destack.py", "authoring_smoke.py"):
            self.assertEqual((fixture / path).is_file(), True, path)
        for path in ("distribution/opencode/evaluation", "docs/evaluation.md", "reports", SKILL_DIR):
            self.assertFalse((fixture / path).exists(), str(path))
        self.assertEqual(self.cli(fixture, "controls/validate_pstack.py").returncode, 0)


if __name__ == "__main__":
    unittest.main()
