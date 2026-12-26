"""Catalogue, authorization and scope gates for the single reconciliation pilot."""

import json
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
from run import BODY, CHECK, DISCOVERY, grade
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
        shutil.copyfile(ROOT / "VERSION", self.root / "VERSION")
        (self.root / "docs").mkdir()
        (self.root / "controls").mkdir()
        (self.root / "scripts").mkdir()
        shutil.copyfile(ROOT / "controls/validate_catalog.py", self.root / "controls/validate_catalog.py")
        for name in ("sync.py", "projection.py"):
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

    def test_candidate_cannot_substitute_text_or_edit_verifier(self):
        body = self.root / BODY
        body.parent.mkdir(parents=True)
        body.touch()
        trace = {"completeLocalSkillReads": [BODY], "tools": [
            {"name": "shell", "command": DISCOVERY, "exit": 0, "status": "completed"},
            {"name": "patch", "status": "completed"},
            {"name": "shell", "command": CHECK, "exit": 0, "status": "completed"},
        ]}
        report = {"functional": {"ok": True}, "changed": ["reconcile.sql"], "response": "PASS"}
        self.assertTrue(grade("U01", self.root, report, trace, None))
        report["changed"].append("verify.py")
        self.assertFalse(grade("U01", self.root, report, trace, None))
        report["changed"] = ["reconcile.sql"]
        trace["tools"].pop()
        self.assertFalse(grade("U01", self.root, report, trace, None))
        scope, tables = cases()["Q01"]
        with self.assertRaises(sqlite3.DatabaseError):
            execute("DELETE FROM movements", SCHEMA, scope, tables, COLUMNS)


if __name__ == "__main__":
    unittest.main()
