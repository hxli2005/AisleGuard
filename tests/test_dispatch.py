"""Fast, offline invariants. Integration tests run in the optional Rust environment."""

import ast
from importlib.util import find_spec
from pathlib import Path
from unittest import TestCase, skipUnless

from dispatch import policy
from dispatch.adapter import Trial, cap, stream
from dispatch.audit import order_book
from dispatch.bench import DEV, TEST
from dispatch.points import SEEDS, execute
from dispatch.records import paired


class Mask:
    def sum(self):
        return 10


class Synthetic:
    def action_masks(self):
        return Mask()

    def rollout(self, **kw):
        assert kw["samples"] > 0
        return [0.6] * 10, 0.5, 1


def state(n):
    return {
        "candidates": [
            {"slot": i, "robot_id": 10 + i, "est_travel_s": i + 1, "distance_m": i + 1} for i in range(n)
        ],
        "budget": cap(n),
        "reserved": [],
    }


class Dispatch(TestCase):
    def test_streams(self):
        # Same transformation as Rust rollout.rs. The high 32 bits of the
        # inner keys are disjoint for every batch; the low bits identify a decision.
        mask = 2**64 - 1

        def mix(z):
            z = (z + 0x9E3779B97F4A7C15) & mask
            z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
            z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
            return z ^ (z >> 31)

        self.assertEqual(len(set(DEV + TEST + tuple(SEEDS))), 60)
        high = [(stream(2000, 0, b) ^ mix(j)) >> 32 for b in range(19) for j in range(16)]
        self.assertEqual(len(set(high)), len(high))
        self.assertLess(stream(max(SEEDS), 1_000_002), 2**32)
        self.assertEqual(stream(2000, 2), 2000 * 1_000_003 + 2)

    def test_legal_and_budget(self):
        t = Trial(Synthetic(), 2001, 3)
        for slots, n in [([1], 0), ([-1], 2), ([10], 1), ([1, 1], 1), ([True], 1), ([1], 19), ([], 1)]:
            with self.assertRaises(ValueError):
                t.compare(slots, n)
        t.compare(list(range(8)), 2)
        for _ in range(9):
            t.compare([2], 1)
        self.assertEqual(t.spent, 36)
        self.assertEqual(len({b["stream"] for b in t.calls}), 10)
        with self.assertRaises(ValueError):
            t.compare([2], 1)

    def test_decisions(self):
        def run(method, n):
            calls = []

            def ask(slots, k):
                calls.append((slots, k))
                self.assertLessEqual(sum((1 + len(s)) * m for s, m in calls), cap(n))
                return [0.8 if i == 1 else 0.5 for i in slots], 0.5, 0

            result = policy.decide(method, state(n), ask)
            if n == 1:
                self.assertEqual(result[0], None)
                self.assertFalse(calls)
            elif method != "reserve":
                self.assertEqual(result[0], 1)
                self.assertTrue(all(s == [1] and k == 1 for s, k in calls[1:]))
            return result, calls

        for method in policy.METHODS:
            for n in (1, 2, 3, 7, 8, 9, 40):
                self.assertEqual(run(method, n), run(method, n))

    def test_lucky_winner_is_kept_out(self):
        calls = []

        def ask(slots, k):
            calls.append(slots)
            if len(calls) == 1:
                return [0.4, 0.95, 0.7], 0.4, 0
            self.assertEqual(slots, [1])
            return [0.4], 0.5, 0

        self.assertIsNone(policy.decide("adaptive", state(3), ask)[0])
        self.assertEqual(len(calls), 3)
        tied = lambda slots, k: ([0.5] * len(slots), 0.5, 0)
        self.assertEqual(policy.decide("review", state(3), tied), (None, "no_gain"))

    def test_policy_boundary(self):
        tree = ast.parse(Path("dispatch/policy.py").read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(a.name in ("json", "sys") for a in node.names))
            self.assertNotIsInstance(node, ast.ImportFrom)
            if isinstance(node, ast.Name):
                self.assertNotIn(
                    node.id, ["open", "eval", "exec", "__import__", "seed", "env", "fork", "restore"]
                )
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn(
                    node.value, ["episode_seed", "order_id", "task_id", "test", "truth", "snapshot"]
                )

    def test_order_identity(self):
        log = {"orders": [[0, 0.0, 5.0, [], 2]], "tasks": [[1, 0], [2, 0]], "end": 10.0, "events": []}
        for task, t in [(1, 2.0), (1, 3.0)]:
            log["events"].append(
                {"event_type": "TaskComplete", "timestamp": t, "details": {"task_id": task}}
            )
        self.assertEqual(order_book(log)[0]["status"], "overdue")
        log["events"].append({"event_type": "TaskComplete", "timestamp": 5.0, "details": {"task_id": 2}})
        self.assertEqual(order_book(log)[0]["status"], "on_time")

    def test_pairing_and_missing(self):
        base = dict.fromkeys(TEST, 0.42)
        self.assertEqual(paired(base, dict(reversed(list(base.items()))))["ties"], 30)
        with self.assertRaises(ValueError):
            paired(base, dict.fromkeys(TEST[:-1], 0.42))

    def test_model_permission(self):
        t = Trial(Synthetic(), 3000, 1)
        ctx = dict(state(10), default=1)
        a = {"action": "compare", "slots": [3], "samples": 4, "evidence": ["P"], "reason": "核实"}
        self.assertFalse(execute(a, ctx, [], t)[0])
        for bad in [
            dict(a, slots=[0, 0]),
            dict(a, samples=0),
            dict(a, slots=[20]),
            dict(a, evidence=[]),
            dict(a, evidence=["E3"]),
            dict(a, action="override", slots=[1], samples=0),
        ]:
            with self.assertRaises(ValueError):
                execute(bad, ctx, [], t)
        self.assertEqual(t.spent, 8)
        self.assertEqual(execute(dict(a, action="keep", slots=[], samples=0), ctx, [], t), (True, None))
        self.assertEqual(execute(dict(a, action="override", samples=0), ctx, [], t), (True, 3))

    def test_live_closed(self):
        from aisle.runner import Stop
        from dispatch.live import gate

        with self.assertRaises(Stop):
            gate(False)

    @skipUnless(find_spec("waremax_gym"), "optional simulator")
    def test_snapshot(self):
        from dispatch.pilot import fork_check

        r = fork_check()
        self.assertEqual((r["delegate"]["on_time"], r["alternative"]["on_time"]), (102, 100))

    @skipUnless(find_spec("waremax_gym"), "optional simulator")
    def test_no_action_on_point_probe(self):
        from dispatch.adapter import public
        from dispatch.judge import numeric
        from dispatch.points import point

        env, obs, k, c = point(3000, "first")
        trial = Trial(env, 3000, k)
        a = trial.compare([c["nearest"]], 1)
        self.assertEqual(public(env, obs)["task_id"], c["task_id"])
        self.assertEqual(a, Trial(env, 3000, k).compare([c["nearest"]], 1))
        self.assertEqual(numeric(3000, "first", "adaptive")["context"], c)

    def test_early_impossibility_is_conservative(self):
        # One positive and four non-positive pairs. Even three more wins
        # would leave four votes out of eight.
        def choose(method):
            diffs = iter((0.03, -0.01, -0.01, -0.01, -0.01, 0.2, 0.2, 0.2))

            def ask(slots, n):
                if n > 1:
                    return [0.7 if i == 1 else 0.5 for i in slots], 0.5, 0
                return [0.5 + next(diffs)], 0.5, 0

            return policy.decide(method, state(10), ask)

        self.assertEqual(choose("adaptive"), (None, "unconfirmed"))
        self.assertEqual(choose("veto"), (None, "majority_impossible"))
        self.assertEqual(choose("reuse"), (None, "majority_impossible"))

    def test_reuse_guard(self):
        def wrong_default(slots, n):
            return [0.5 for i in slots], 0.5, 1

        with self.assertRaises(ValueError):
            policy.decide("reuse", state(9), wrong_default)
        view = state(9)
        for car in view["candidates"]:
            car["est_travel_s"] += 5
        self.assertEqual(policy.decide("reuse", view, wrong_default), (None, "no_gain"))

    def test_reject_foreign_split(self):
        from dispatch.bench import run_one

        with self.assertRaises(ValueError):
            run_one("dev", "auction", "Peak", TEST[0], 1)
        with self.assertRaises(ValueError):
            run_one("test", "auction", "Peak", DEV[0], 1)

    def test_raw_native_pilot(self):
        from dispatch.audit import check_events
        from dispatch.bench import ROOT, load

        logs = [load(ROOT / f"pilot-{m}.json.gz") for m in ["auction", "slot26"]]
        self.assertTrue(all(len(log["nodes"]) == 25 for log in logs))
        a, b = [check_events(log) for log in logs]
        self.assertEqual(a["stream"], b["stream"])
        self.assertEqual(a["repeat_completion_events"], 2)
        self.assertEqual(b["repeat_completion_events"], 1)
        self.assertGreater(a["same_clock_rounds"], 0)
        self.assertEqual(a["boundary_errors"], 0)
