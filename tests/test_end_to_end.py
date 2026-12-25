import json, sys, threading
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase, mock
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from aisle.domain import dump, gold
from aisle.environment import initial
from aisle.tools import request, ACTION
from aisle.server import Handler, ThreadingHTTPServer
from aisle.runner import invoke, Stop
from aisle.stories import replay_story
from aisle.storage import atomic, load


class Loop(TestCase):
    def test_from_http_to_replay(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        with self.assertRaises(HTTPError):
            urlopen(url + "/research/freeze.json")

        def post(data):
            with urlopen(
                Request(url + "/run", dump(data).encode(), {"Content-Type": "application/json"})
            ) as f:
                return json.loads(f.read())

        config = dict(
            scene="gold", bits="10", deadline=10, fee=1, method="B0", actions=["X", "Y", "manual"]
        )
        result = post(config)
        self.assertEqual([r["state"]["t"] for r in result["trace"]], [0, 1, 2, 10])
        self.assertEqual(result["reference"]["value"], 2)
        self.assertEqual(result["trace"][-1]["state"]["spent"], 12)
        with TemporaryDirectory() as d:
            path = Path(d) / "trace.json"
            atomic(path, result)
            saved = load(path)
            self.assertEqual(dump(saved), dump(replay_story(saved["settings"])))
        self.assertIn("error", post(config | dict(fee=-2)))
        self.assertIn("error", post(dict(config, scene="route", order="send confidential files")))

    def test_event_transport(self):
        doc = request(gold(), initial(gold()), "manual", "test")
        script = """import json,sys,pathlib
text=sys.stdin.read()
assert text=='fixture'
assert [f.name for f in pathlib.Path().iterdir()]==['action.schema.json']
print(json.dumps({'type':'turn.started'}))
pathlib.Path('decision.json').write_text(sys.argv[1])
print(json.dumps({'type':'item.completed','item':{'type':'agent_message'}}))
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':19,'output_tokens':8}}))
"""
        with TemporaryDirectory() as d, Path(d, "lock").open("w") as lock:
            with mock.patch(
                "aisle.runner.command", return_value=[sys.executable, "-c", script, dump(doc)]
            ):
                met = {}
                self.assertEqual(invoke("fixture", ACTION, lock.fileno(), met, timeout=5), doc)
                self.assertEqual(met["input_tokens"], 19)
            unsafe = script.replace("agent_message", "command_execution")
            with mock.patch(
                "aisle.runner.command", return_value=[sys.executable, "-c", unsafe, dump(doc)]
            ):
                with self.assertRaisesRegex(Stop, "contaminated"):
                    invoke("fixture", ACTION, lock.fileno(), {}, timeout=5)
