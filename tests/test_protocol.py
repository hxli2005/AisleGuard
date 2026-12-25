from unittest import TestCase
from pathlib import Path
from collections import defaultdict
import ast
from aisle.dataset import generate, diff, SPLITS, structure
from aisle.language import resolve
from aisle.domain import dump, digest
from aisle.evaluation import evaluate, replay, summary
from aisle.storage import load


class Protocol(TestCase):
    def test_generation(self):
        parents = set()
        ids = set()
        graphs = set()
        for split, n in SPLITS.items():
            data = generate(split)
            self.assertEqual(len(data), n * 2)
            pairs = defaultdict(list)
            shapes = set()
            for t in data:
                pairs[t["parent"]].append(t)
                ids.add(t["id"])
                shapes.add(structure(t["contract"]))
            self.assertFalse(graphs & shapes)
            graphs |= shapes
            self.assertEqual(len(pairs), n)
            self.assertFalse(pairs.keys() & parents)
            parents.update(pairs)
            for a, b in pairs.values():
                self.assertEqual(diff(a["contract"], b["contract"]), [a["change"]])
        self.assertEqual((len(parents), len(ids)), (60, 120))
        self.assertEqual(digest(generate("dev")), load("runs/dev/greedy.json")["data"])

    def test_guard(self):
        allowed = {
            "domain",
            "planning",
            "policies",
            "tools",
            "language",
            "json",
            "copy",
            "re",
            "math",
            "itertools",
            "functools",
            "hashlib",
        }
        for mod in ("policies", "planning", "language", "tools", "domain"):
            tree = ast.parse(Path("aisle/" + mod + ".py").read_text())
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom):
                    self.assertIn(n.module, allowed)
                elif isinstance(n, ast.Import):
                    self.assertTrue(all(a.name in allowed for a in n.names))
                elif isinstance(n, ast.Name):
                    self.assertNotIn(n.id, ["open", "exec", "eval", "__import__"])
        for task in generate("dev"):
            a = evaluate(task, "B0")
            b = evaluate(task, "B0", "natural")
            self.assertEqual(a["excess"], 0)
            self.assertEqual([p["loss"] for p in a["paths"]], [p["loss"] for p in b["paths"]])
            for record in (a, b):
                for v in record["history"].values():
                    raw = dump(v["input"])
                    for token in (
                        "world",
                        "parent",
                        "seed",
                        "factor",
                        "allowed",
                        "oracle",
                        task["id"],
                    ):
                        self.assertNotIn(token, raw)
                self.assertEqual(len(set(p["steps"][0] for p in record["paths"])), 1)
                self.assertEqual(replay(task, record), len(record["history"]))

    def test_scope(self):
        a = dict(scope="s", source="QA", value=False, key="quality", as_of=1, kind="order")
        self.assertFalse(
            resolve(
                [
                    a,
                    a | dict(source="交班", value=True, as_of=2),
                    a | dict(scope="else", value=True, as_of=3),
                ],
                "s",
            )["quality"]
        )
        self.assertTrue(
            resolve([a, a | dict(value=True, kind="correction", as_of=2)], "s")["quality"]
        )
        self.assertEqual(resolve([a | dict(kind="advice")], "s"), {})

    def test_failure(self):
        task = generate("dev")[0]
        r = evaluate(task, "B0", policy=lambda raw, h: None)
        self.assertIsNone(r["excess"])
        self.assertEqual(summary([r])["loss"], 100)
        self.assertEqual(summary([])["n"], 0)
        r["paths"][0]["cost"] = 1000
        with self.assertRaises(ValueError):
            replay(task, r)
        a = evaluate(task, "B0")
        b = evaluate(task, "B0", rep=1)
        self.assertFalse(a["history"].keys() & b["history"].keys())
