import json
import unittest
from pathlib import Path
try:
    from labs.cases.replay_candidates import candidate_a, candidate_b
except ModuleNotFoundError:
    from replay_candidates import candidate_a, candidate_b

EVENTS = json.loads((Path(__file__).parents[1] / "fixtures/events.json").read_text())
class ReplayTest(unittest.TestCase):
    def test_candidates_have_one_row_per_logical_key(self):
        self.assertEqual(set(candidate_a(EVENTS)), {'a', 'b'})
        self.assertEqual(set(candidate_b(EVENTS)), {'a', 'b'})
    def test_reference_is_idempotent(self): self.assertEqual(candidate_b(EVENTS), candidate_b(EVENTS + EVENTS))
    def test_reference_retains_first_accepted_event(self): self.assertEqual(candidate_b(EVENTS)['a']['amount'], 10)
    def test_bad_candidate_exposes_duplicate_failure(self): self.assertNotEqual(candidate_a(EVENTS)["a"]["amount"], 10)
if __name__ == '__main__': unittest.main()
