import json
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest

from controls.context_governance import Blocked, ModelWindow, Occupancy, Policy, Receipt, Run, coordinator_key
from distribution.opencode.evaluation.context_replay import classify, crossings, replay


WINDOW = ModelWindow("synthetic/byte", 1000, 1100, 100, "fixture specification")
USAGE = {"input": 25, "cache_read": 40, "cache_write": 5, "output": 7, "reasoning": 2}


def wire_at(size, reserve=10):
    """A synthetic wire encoder. Its protocol uses one token per prompt byte."""
    base = {"instructions": "policy", "history": ["old"], "cached": ["cached"],
            "tools": [{"result": "café"}], "input": ""}
    prefix_size = len(json.dumps(base, ensure_ascii=False).encode())
    base["input"] = "x" * (size - reserve - prefix_size)
    return bytes([reserve]) + json.dumps(base, ensure_ascii=False).encode()


def measure(wire, window):
    if window != WINDOW:
        raise ValueError("unknown fixture protocol")
    return Occupancy(len(wire[1:]), wire[0], "exact", "one token per prompt byte, fixture specification")


class Governance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "run.db"
        self.key = coordinator_key()
        self.run = Run.create(self.path, self.key, "Ship replay", ["Verify exact replay"],
                              {"done": "Run old verify", "next": "Run pending verify"})
        self.session, _ = self.run.open_session(self.key, "coordinator")
        self.sent = []

    def send(self, body, attempt):
        self.sent.append((body, attempt))
        return Receipt("completed", USAGE)

    def dispatch(self, attempt, occupied, *, session=None, kind="task", sender=None, counter=measure, retry_of=None):
        return self.run.dispatch(session or self.session, attempt, kind, wire_at(occupied), WINDOW,
                                 measure=counter, send=sender or self.send, retry_of=retry_of)

    def test_policy_at_different_capacities(self):
        default = Policy()
        self.assertEqual(default.limits("worker", 32_768), (3932, 4915))
        self.assertEqual(default.limits("coordinator", 500_000), (100_000, 125_000))
        self.assertEqual(default.limits("worker", 2_500_000), (240_000, 300_000))
        self.assertEqual(default.limits("coordinator", 2_500_000), (240_000, 300_000))
        self.assertEqual(Policy(worker=10, ceiling=700, proactive=75).limits("worker", 10_000), (525, 700))
        with self.assertRaises(ValueError):
            Policy(ceiling=300_001)
        with self.assertRaises(ValueError):
            ModelWindow("unknown", 1000, 1000, 100, "")

    def test_proactive_checkpoint_is_durable_before_send_and_hard_limit_latches(self):
        self.dispatch("just-below", 199)
        self.assertIsNone(self.run.latest_checkpoint(self.session))

        def inspect_before_send(payload, attempt):
            saved = Run(self.path).latest_checkpoint(self.session)
            self.assertEqual(saved["reason"], "proactive")
            self.assertEqual(saved["allocation"]["measurement"]["prompt"], 190)
            self.assertEqual(saved["allocation"]["measurement"]["reserve"], 10)
            self.assertEqual(saved["run_consumption"]["prompt_total"], 70)
            self.assertEqual(payload, wire_at(200))
            return self.send(payload, attempt)

        self.dispatch("checkpoint", 200, sender=inspect_before_send)
        self.dispatch("below-hard", 249)
        with self.assertRaises(Blocked):
            self.dispatch("hard", 250)
        with self.assertRaises(Blocked):
            self.dispatch("old-with-smaller-prompt", 199)
        self.assertEqual([attempt for _, attempt in self.sent], ["just-below", "checkpoint", "below-hard"])
        saved = self.run.latest_checkpoint(self.session)
        self.assertEqual(saved["reason"], "hard_limit")
        self.assertEqual(saved["allocation"]["occupied"], 250)
        self.assertEqual(saved["run_consumption"]["prompt_total"], 210)

    def test_unverified_or_model_exceeding_request_never_sent(self):
        with self.assertRaises(ValueError):
            self.dispatch("unverified", 150, counter=lambda *_: None)
        with self.assertRaises(Blocked):
            self.dispatch("too-much-generation", 150,
                          counter=lambda *_: Occupancy(40, 101, "upper_bound", "fixture limit"))
        self.assertEqual(self.sent, [])

    def test_in_flight_admission_is_serialized_across_hosts(self):
        entered, release = Event(), Event()

        def stall(body, attempt):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test did not release transport")
            return self.send(body, attempt)

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self.dispatch, "first", 150, sender=stall)
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(Blocked):
                    Run(self.path).dispatch(self.session, "second", "task", wire_at(150), WINDOW,
                                            measure=measure, send=self.send)
                with self.assertRaises(Blocked):
                    Run(self.path).finish_session(self.key, self.session)
            finally:
                release.set()
            self.assertEqual(future.result().outcome, "completed")
        self.assertEqual([attempt for _, attempt in self.sent], ["first"])

    def test_bounded_tool_output_and_selective_evidence(self):
        original = "line\n" * 3000 + "needle 🧪 evidence\n" + "tail\n" * 3000
        compact = self.run.tool_result(self.session, "t1", "read", {"path": "./audit"}, original, select="needle")
        self.assertIn("needle 🧪 evidence", compact)
        self.assertIn("omitted:", compact)
        self.assertLessEqual(len(compact.encode()), 2048)
        ref = compact.split("sha256:")[1].split()[0]
        self.assertEqual(self.run.tool_result(self.session, "t1", "read", {"path": "./audit"}, original), compact)
        duplicate = self.run.tool_result(self.session, "t2", "read", {"path": "./audit"}, original)
        self.assertIn("unchanged repeated read", duplicate)
        self.assertNotIn("🧪", duplicate)
        self.assertIn("duplicate result", self.run.tool_result(self.session, "t3", "grep", {}, original))
        changed = self.run.tool_result(self.session, "t4", "read", {"path": "./audit"}, "new")
        self.assertIn("\nnew", changed)
        self.assertNotIn("repeated", changed)
        offset = 0
        parts = []
        while offset is not None:
            page, offset = self.run.evidence(ref, offset=offset)
            self.assertLessEqual(len(page), 2048)
            parts.append(page)
        self.assertEqual(b"".join(parts), original.encode())
        stats = self.run.tool_totals()
        self.assertEqual(stats["results"], 4)
        self.assertEqual(stats["raw_bytes"], 3 * len(original.encode()) + 3)
        self.assertEqual(stats["returned_bytes"], sum(len(x.encode()) for x in (
            compact, duplicate, self.run.tool_result(self.session, "t3", "grep", {}, original), changed)))

    def test_authorized_fresh_pickup_retains_done_and_usage_without_history(self):
        self.assertEqual(self.run.claim(self.session, "done"), "Run old verify")
        ref = self.run.record_artifact(b"immutable checked artifact")
        self.run.complete(self.session, "done", ref, verification="check.py: passed")
        self.run.complete(self.session, "done", ref, verification="check.py: passed")
        self.run.notes(self.key, ["Keep the committed output"], ["Review pending result"])
        self.dispatch("one", 200)
        self.run.tool_result(self.session, "t1", "shell", {}, "DON'T TRANSFER THIS TRANSCRIPT")
        with self.assertRaises(PermissionError):
            self.run.open_session("wrong", "coordinator", replace=self.session)
        with self.assertRaises(Blocked):
            self.dispatch("external", 150, session="unregistered")

        # Open the same run from a separate process and rotate exactly once.
        script = """import json, os, sys
from controls.context_governance import Run
run = Run(sys.argv[1])
print(json.dumps(run.open_session(os.environ['FIXTURE_COORDINATOR_KEY'], 'coordinator', replace=sys.argv[2])))
"""
        result = subprocess.check_output([sys.executable, "-B", "-c", script, str(self.path), self.session],
                                         env={**os.environ, "FIXTURE_COORDINATOR_KEY": self.key})
        fresh, checkpoint = json.loads(result)
        self.assertNotEqual(fresh, self.session)
        self.assertEqual(self.run.open_session(self.key, "coordinator", replace=self.session), (fresh, checkpoint))
        self.assertEqual(checkpoint["completed"]["done"]["artifact"], ref)
        self.assertEqual(self.run.evidence(ref), (b"immutable checked artifact", None))
        self.assertEqual(checkpoint["pending"], {"next": "Run pending verify"})
        self.assertEqual(checkpoint["next_action"], "Run pending verify")
        self.assertEqual(checkpoint["decisions"], ["Keep the committed output"])
        self.assertEqual(checkpoint["unresolved"], ["Review pending result"])
        self.assertNotIn("DON'T TRANSFER", self.run.handoff_text({
            **checkpoint, "history": ["DON'T TRANSFER THIS TRANSCRIPT"],
        }))
        self.assertIsNone(self.run.claim(fresh, "done"))
        self.assertEqual(self.run.claim(fresh, "next"), "Run pending verify")
        with self.assertRaises(Blocked):
            self.dispatch("closed", 150)
        self.dispatch("two", 150, session=fresh)
        self.assertEqual(Run(self.path).consumption(), {
            "input": 50, "cache_read": 80, "cache_write": 10, "output": 14, "reasoning": 4,
            "prompt_total": 140, "attempts_without_usage": 0,
        })
        names = {entry["kind"] for entry in self.run.audit()}
        self.assertTrue({"unauthorized", "unregistered_session", "inactive_session"} <= names)

    def test_process_loss_never_resends_or_reclaims_running_action(self):
        self.run.claim(self.session, "done")
        self.run.checkpoint(self.key, self.session)
        script = """import os, sys
from controls.context_governance import ModelWindow, Occupancy, Run
Run(sys.argv[1]).dispatch(sys.argv[2], 'lost', 'task', b'wire',
    ModelWindow('test', 1000, 1100, 100, 'fixture'),
    measure=lambda *_: Occupancy(150, 10, 'exact', 'fixture'),
    send=lambda *_: os._exit(71))
"""
        result = subprocess.run([sys.executable, "-B", "-c", script, str(self.path), self.session], check=False)
        self.assertEqual(result.returncode, 71)
        with self.assertRaises(Blocked):
            self.dispatch("lost", 150)
        with self.assertRaises(Blocked):
            self.dispatch("new", 150)
        with self.assertRaises(Blocked):
            self.run.open_session(self.key, "coordinator", replace=self.session)
        self.run.reconcile_attempt(self.key, "lost", Receipt("unknown"))
        self.run.reconcile_attempt(self.key, "lost", Receipt("unknown"))
        with self.assertRaises(Blocked):
            self.dispatch("lost", 150)
        self.assertEqual(self.sent, [])
        fresh, handoff = self.run.open_session(self.key, "coordinator", replace=self.session)
        self.assertEqual(handoff["running_requires_reconciliation"], {"done": self.session})
        self.assertIsNone(self.run.claim(fresh, "done"))
        self.assertEqual(Run(self.path).consumption()["attempts_without_usage"], 1)
        ref = self.run.record_artifact(b"result found and verified on disk after interruption")
        self.run.complete(self.session, "done", ref, coordinator_key=self.key, verification="verified on disk")
        self.assertIsNone(self.run.claim(fresh, "done"))
        self.assertFalse(self.run.requeue(self.key, self.session, "done", verified_safe="already verified"))

    def test_terminal_and_cache_requests_never_reach_transport_and_retry_is_explicit(self):
        worker, _ = self.run.open_session(self.key, "worker", lane="arena")
        with self.assertRaises(Blocked):
            self.dispatch("warming", 149, session=worker, kind="cache_maintenance")
        self.assertEqual(self.sent, [])
        self.dispatch("initial", 149, session=worker, sender=lambda *_: Receipt("rejected"))
        self.dispatch("retry", 149, session=worker, retry_of="initial")
        with self.assertRaises(Blocked):
            self.dispatch("duplicate-retry", 149, session=worker, retry_of="initial")
        self.assertEqual([attempt for _, attempt in self.sent], ["retry"])
        self.assertEqual(self.run.consumption()["attempts_without_usage"], 1)
        self.run.finish_session(self.key, worker)
        self.run.finish_session(self.key, worker)
        with self.assertRaises(Blocked):
            self.dispatch("post-completion", 149, session=worker)
        with self.assertRaises(Blocked):
            self.dispatch("post-completion-warm", 149, session=worker, kind="cache_maintenance")
        self.assertEqual(len(self.sent), 1)


class Replay(unittest.TestCase):
    def test_classification_keeps_retry_rejection_aborts_and_terminal_timing_separate(self):
        session = {"outcome": "succeeded", "last_inference": "2026-12-29T12:10:05+00:00",
                   "time": {"idle": "2026-12-29T12:10:06+00:00"}}
        rejection = {"type": "cache_warming_failed", "provider_code": "subscription_sharing_usage_limit_exceeded",
                     "started": "2026-12-29T12:10:07+00:00"}
        self.assertEqual(classify(rejection, session), ("cache_maintenance", "rejected", "after_completed_and_idle"))
        self.assertEqual(classify({**rejection, "type": "cache_warming_started"}, session),
                         ("cache_maintenance", "started", "after_completed_and_idle"))
        self.assertEqual(classify({**rejection, "type": "cache_warming_scheduled"}, session),
                         ("cache_maintenance", "scheduled", "after_completed_and_idle"))
        self.assertEqual(classify({**rejection, "started": "2026-12-29T12:10:06+00:00",
                                   "after_last_retained_inference": True}, session),
                         ("cache_maintenance", "rejected", "after_last_retained_only"))
        self.assertEqual(classify({"type": "inference", "error": {"type": "aborted"}}, session),
                         ("inference", "aborted", "not_evaluated"))
        self.assertEqual(classify({"type": "inference", "error": {"type": "provider.chatgpt-limit"}}, session),
                         ("inference", "rejected", "not_evaluated"))
        self.assertEqual(classify({"type": "retry"}, session), ("retry", "recorded", "not_evaluated"))

    def test_replay_uses_measured_input_not_retro_projected_components(self):
        steps = [{"phase": "fixture", "session_step": i,
                  "context": {"prompt_tokens": tokens, "prompt_capacity_tokens": 1000,
                              "component_sum_estimated": 2000}}
                 for i, tokens in enumerate((None, 179, 180, 230), 1)]
        result = crossings(steps, Policy(), "coordinator", reserve=20)
        self.assertEqual(result["checkpoint"]["step"], 3)
        self.assertEqual(result["hard_limit"]["step"], 4)

    @unittest.skipUnless(os.environ.get("DESTACK_CONSUMPTION_AUDIT"), "private retrospective input not supplied")
    def test_frozen_private_dataset(self):
        report = replay(Path(os.environ["DESTACK_CONSUMPTION_AUDIT"]))
        self.assertEqual(report["sha256"], {
            "inference_events.jsonl": "c4f37c38bb68ce925ca2990ba2a069b530a2a5c7913b06ddae65568754231db6",
            "sessions.json": "6174cf191ff8fa340f0989f4ef67f234c44903c315f5e2e94a9d785d96021bf9",
        })
        self.assertEqual(report["event_count"], 2337)
        self.assertEqual(report["after_completed_openai_arena"],
                         {"rejections": 70, "sessions": 23, "sessions_with_multiple": 20,
                          "max_rejections_in_one_session": 6})
        self.assertEqual(report["events"], {
            "cache_maintenance.rejected": 70, "cache_maintenance.scheduled": 76, "cache_maintenance.started": 532,
            "inference.aborted": 7, "inference.rejected": 3, "inference.completed": 1649,
        })
        self.assertEqual(report["coordinator"]["cumulative_prompt"], 50_285_320)
        self.assertEqual(report["coordinator"]["measured_prompt_only"]["checkpoint"]["step"], 40)
        self.assertEqual(report["coordinator"]["measured_prompt_only"]["hard_limit"]["step"], 53)


if __name__ == "__main__":
    unittest.main()
