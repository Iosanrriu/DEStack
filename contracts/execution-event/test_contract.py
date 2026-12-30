import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parent


def validate(stream):
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "validate.py"), "-"],
        input=stream, text=True, capture_output=True, check=False,
    )


class ContractTests(unittest.TestCase):
    def test_all_event_families_validate(self):
        stream = (ROOT / "fixtures/valid.ndjson").read_text(encoding="utf-8")
        self.assertEqual(validate(stream).returncode, 0, validate(stream).stderr)

    def test_each_negative_fixture_fails_independently(self):
        for line in (ROOT / "fixtures/invalid.ndjson").read_text(encoding="utf-8").splitlines():
            with self.subTest(line=line):
                result = validate(line)
                self.assertEqual(result.returncode, 1)
                self.assertIn("line 1:", result.stderr)

    def test_replay_and_out_of_order_revisions(self):
        event = json.loads((ROOT / "fixtures/valid.ndjson").read_text(encoding="utf-8").splitlines()[0])
        later = {**event, "revision": 1, "event_id": "later"}
        stream = "\n".join(map(json.dumps, (later, event, later)))
        self.assertEqual(validate(stream).returncode, 0)
        for conflict in ({**later, "event_id": event["event_id"]},
                         {**event, "event_id": "conflicting-revision"}):
            with self.subTest(conflict=conflict):
                result = validate(stream + "\n" + json.dumps(conflict))
                self.assertEqual(result.returncode, 1)
                self.assertIn("line 4:", result.stderr)

    def test_duplicate_json_keys_and_empty_input_fail(self):
        for stream in ('{"version":1,"version":1}', ""):
            self.assertEqual(validate(stream).returncode, 1)
