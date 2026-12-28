import json
from hashlib import sha256
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class DEStackIntegrationTest(unittest.TestCase):
    def run_cmd(self, *args, **kwargs):
        return subprocess.run([sys.executable, *args], cwd=ROOT, text=True, capture_output=True, **kwargs)

    def test_catalog_and_deterministic_map(self):
        self.assertEqual(self.run_cmd('controls/validate_catalog.py').returncode, 0)
        self.assertEqual(self.run_cmd('scripts/build_map.py').returncode, 0)
        first = (ROOT / 'docs/map.json').read_bytes(), (ROOT / 'docs/index.html').read_bytes()
        self.assertEqual(self.run_cmd('scripts/build_map.py').returncode, 0)
        self.assertEqual(first, ((ROOT / 'docs/map.json').read_bytes(), (ROOT / 'docs/index.html').read_bytes()))

    def test_router_positive_and_negative(self):
        yes = self.run_cmd('scripts/destack.py', 'route', '--task', 'replay duplicate incremental data')
        no = self.run_cmd('scripts/destack.py', 'route', '--task', 'rename heading')
        self.assertIn('data-engineering.skill.data-replay-lab', yes.stdout)
        self.assertIn('"selected": null', no.stdout)
        excluded = self.run_cmd('scripts/destack.py', 'route', '--task', 'replay real customer data in production')
        overlap = self.run_cmd('scripts/destack.py', 'route', '--task', 'review a replay skill catalogue')
        self.assertIn('replay lab exclusion', excluded.stdout)
        self.assertIn('"status": "ambiguous"', overlap.stdout)

    def test_selected_sync_and_personal_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            consumer = Path(tmp); (consumer/'consumer.json').write_text((ROOT/'labs/consumer/consumer.json').read_text())
            (consumer/'personal-note.txt').write_text('keep')
            self.assertEqual(self.run_cmd('scripts/sync.py', 'apply', '--consumer', str(consumer)).returncode, 0)
            self.assertEqual(self.run_cmd('scripts/sync.py', 'check', '--consumer', str(consumer)).returncode, 0)
            self.assertEqual((consumer/'personal-note.txt').read_text(), 'keep')
            self.assertTrue((consumer/'.destack/managed/core/skills/destack-mode/SKILL.md').exists())
            self.assertTrue((consumer/'.destack/managed/labs/cases/test_replay.py').exists())
            managed = consumer/'.destack/managed/core/skills/destack-mode/SKILL.md'
            managed.write_text('manual edit')
            self.assertNotEqual(self.run_cmd('scripts/sync.py', 'check', '--consumer', str(consumer)).returncode, 0)
            self.assertNotEqual(self.run_cmd('scripts/sync.py', 'apply', '--consumer', str(consumer)).returncode, 0)

    def test_sync_refuses_unowned_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            consumer = Path(tmp); (consumer/'consumer.json').write_text((ROOT/'labs/consumer/consumer.json').read_text())
            collision = consumer/'.destack/managed/core/skills/destack-mode/SKILL.md'; collision.parent.mkdir(parents=True); collision.write_text('not managed')
            self.assertNotEqual(self.run_cmd('scripts/sync.py', 'apply', '--consumer', str(consumer)).returncode, 0)

    def test_governance_is_projected_without_skill_selection(self):
        policy = "docs/change-control.md"
        gate = "controls/change_gate.py"
        with tempfile.TemporaryDirectory() as tmp:
            consumer = Path(tmp)
            manifest = {"version": (ROOT / "VERSION").read_text().strip(),
                        "profile": "core", "selected_ids": []}
            (consumer / "consumer.json").write_text(json.dumps(manifest), encoding="utf-8")
            template = (ROOT / "distribution/consumer-AGENTS.md").read_bytes()
            self.assertIn(f".destack/managed/{policy}".encode(), template)
            self.assertIn(f"]({policy})".encode(), (ROOT / "AGENTS.md").read_bytes())
            (consumer / "AGENTS.md").write_bytes(template)
            for mode in ("apply", "check"):
                result = self.run_cmd("scripts/sync.py", mode, "--consumer", str(consumer))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            lock = json.loads((consumer / ".destack/lock.json").read_bytes())
            self.assertEqual(lock["files"], {
                path: sha256((ROOT / path).read_bytes()).hexdigest() for path in (policy, gate)
            })
            for path in (policy, gate):
                self.assertEqual((consumer / ".destack/managed" / path).read_bytes(), (ROOT / path).read_bytes())
            self.assertEqual((consumer / "AGENTS.md").read_bytes(), template)

if __name__ == '__main__': unittest.main()
