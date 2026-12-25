from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
import os
from aisle.runner import Queue, Stop, Temporary, event, command, classify, invoke
from aisle.budget import assess, clean_env
from aisle.domain import gold, dump
from aisle.environment import initial
from aisle.tools import ACTION, request, check_shape
from aisle.storage import atomic, load
from aisle.autopilot import schedule, ledger, process
from aisle.agent import build, extracted

READY = dict(status="ready", auth="ChatGPT", model="default", cli="fixture")
D = request(gold(), initial(gold()), "manual", "fixture")


class Billing(TestCase):
    def test_signals(self):
        self.assertEqual(assess({})["status"], "billing_blocked")
        self.assertEqual(assess({}, confirmed=True)["credits"], "unknown")
        self.assertEqual(
            assess({"ordinaryUsageAllowed": False}, confirmed=True)["status"], "quota_exhausted"
        )
        for credit in ({"hasCredits": True}, {"unlimited": True}, {"balance": "0.1"}):
            self.assertEqual(
                assess({"rateLimits": dict(credits=credit)}, confirmed=True)["status"],
                "billing_blocked",
            )
        self.assertEqual(
            assess({}, [dict(primary={"usedPercent": 100}, secondary={"usedPercent": 3})], True)[
                "status"
            ],
            "quota_exhausted",
        )
        self.assertEqual(classify("429"), "billing_blocked")
        self.assertEqual(classify("429 quota"), "quota_exhausted")
        self.assertEqual(classify("server overloaded"), "temporary")

    def test_envelope(self):
        with mock.patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "fixture", "HTTPS_PROXY": "fixture", "CODEX_API_KEY": "fixture"},
        ):
            self.assertEqual(set(clean_env()), {"HOME", "PATH", "LANG", "AISLEGUARD_BUDGET_USD"})
        self.assertIn("--ignore-user-config", command())
        self.assertIn("read-only", command())
        usage = {}
        event('{"type":"turn.completed","usage":{"input_tokens":17,"ignored":12}}', usage)
        self.assertEqual(usage, {"input_tokens": 17})
        for k in (
            "command_execution",
            "mcp_tool_call",
            "web_search",
            "file_change",
            "collab_tool_call",
        ):
            with self.assertRaises(Stop):
                event(dump(dict(type="item.started", item={"type": k})), {})
        with self.assertRaises(ValueError):
            check_shape(D | dict(tool="execute"))
        with self.assertRaises(ValueError):
            check_shape(D | dict(reason="z" * 321))

    def test_timeout(self):
        import sys

        with TemporaryDirectory() as temp:
            with (
                Path(temp, "lock").open("w") as f,
                mock.patch(
                    "aisle.runner.command",
                    return_value=[sys.executable, "-c", "import time;time.sleep(2)"],
                ),
            ):
                with self.assertRaisesRegex(Stop, "request_unknown"):
                    invoke("safe", ACTION, f.fileno(), {}, timeout=0.05)

    def test_variants(self):
        raw = dump(dict(contract=gold(), state=initial(gold())))
        self.assertNotEqual(build(raw, "B1", []), build(raw, "E", []))
        parsed = dict(
            deadline=9,
            evidence=[],
            plans=[
                dict(id="manual", duration=8, cost=10, yes=[], no=[]),
                dict(id="auto", duration=6, cost=0, yes=["X", "Y"], no=[]),
            ],
        )
        self.assertEqual(extracted(raw, parsed)["target"], "manual")


class Serial(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "live"
        self.send = mock.Mock(return_value=D)
        self.q = Queue(self.root, lambda: READY, self.send, lambda n: None)

    def ask(self, n):
        return self.q.ask("public", ACTION, {"rep": n})

    def test_stop_lock_and_cache(self):
        with self.q.session():
            with self.assertRaisesRegex(Stop, "already_running"), self.q.session():
                self.fail()
            self.ask(1)
            self.ask(1)
            atomic(self.q.stop, "user_stopped")
            with self.assertRaisesRegex(Stop, "user_stopped"):
                self.ask(2)
        with self.assertRaises(Stop), self.q.session():
            self.fail()
        with self.q.session(True):
            self.ask(1)
            self.ask(2)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(ledger(self.root)["done"], 2)

    def test_interrupt(self):
        self.send.side_effect = KeyboardInterrupt()
        with self.assertRaisesRegex(Stop, "request_unknown"), self.q.session():
            self.ask(1)
        with self.assertRaisesRegex(Stop, "request_unknown"), self.q.session(True):
            self.ask(1)
        self.assertEqual(self.send.call_count, 1)

    def test_quota_midpair(self):
        self.q.check = mock.Mock(side_effect=[READY, READY, dict(status="quota_exhausted")])
        with self.assertRaisesRegex(Stop, "quota_exhausted"), self.q.session():
            self.ask(1)
            self.ask(2)
        self.assertTrue(self.q.stop.exists())
        self.q.check = lambda: READY
        with self.q.session(True):
            self.ask(1)
            self.ask(2)
        self.assertEqual(self.send.call_count, 2)

    def test_identity_change(self):
        self.q.check = mock.Mock(side_effect=[READY, READY | dict(auth="api")])
        with self.assertRaisesRegex(Stop, "billing_blocked"), self.q.session():
            self.ask(1)
        self.send.assert_not_called()

    def test_backoff_and_malformed(self):
        self.send.side_effect = [
            Temporary(1),
            Temporary(2),
            D,
            {},
            D,
            dict(D, reason="sk-" + "ab" * 12),
            {},
        ]
        with self.q.session():
            self.assertEqual(self.ask(1), D)
            self.assertEqual(self.ask(2), D)
            with self.assertRaises(ValueError):
                self.ask(3)
        self.assertEqual(self.send.call_count, 7)
        self.assertNotIn("sk-", "".join(p.read_text() for p in self.root.glob("*.json")))

    def test_acceptance(self):
        atomic(self.root / "accepted", "done")
        with self.assertRaisesRegex(Stop, "completed"), self.q.session():
            self.fail()
        self.send.assert_not_called()

    def test_continuity(self):
        self.assertEqual(len(list(schedule(range(200)))), 1804)
        from aisle.dataset import generate

        groups = {}
        for t in generate("dev"):
            groups.setdefault(t["parent"], []).append(t)
        events = []
        with self.q.session():
            process(self.q, groups, lambda item, r: events.append(item))
        self.assertEqual(len(events), 148)
        self.assertEqual(len(list(self.root.glob("contrast-*.json"))), 16)
        self.assertTrue(any(not load(p)["keep"] for p in self.root.glob("contrast-*.json")))
        self.assertGreater(ledger(self.root)["done"], 200)


class Study(TestCase):
    def test_isolation_fails_closed(self):
        from aisle.model_study import confirm

        with TemporaryDirectory() as d:
            q = Queue(Path(d) / "live", lambda: READY)
            with self.assertRaisesRegex(Stop, "environment_blocked"), q.session():
                confirm(q, None, None)

    def test_locked_protocol_on_independent_synthetic_fixture(self):
        from aisle.model_study import confirm
        from aisle.dataset import generate
        from aisle.evaluation import evaluate

        # Test protocol order with a development fixture, not any held-out model feedback.
        t = generate("dev")[0]
        fixture = {t["parent"]: [t]}
        calls = []

        def worker(queue, meta, tasks, depth):
            calls.append(meta["stage"])
            return [
                evaluate(case, "B0" if meta["method"] == "B0" else "fallback", meta["track"])
                for case in tasks
            ]

        with (
            TemporaryDirectory() as d,
            mock.patch("aisle.model_study.groups_for", return_value=fixture),
        ):
            q = Queue(
                Path(d) / "live",
                lambda: READY | dict(isolation="verified"),
                send=lambda *a: self.fail(),
            )
            with q.session():
                selected = confirm(q, worker, lambda *a: None)
                self.assertEqual(selected["comparator"], "B0")
                self.assertEqual(calls, ["validation"] * 18 + ["frozen_test"] * 18 + ["ood"] * 18)
                calls.clear()
                confirm(q, worker, lambda *a: None)
                self.assertNotIn("validation", calls)
