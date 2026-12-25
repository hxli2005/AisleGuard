from unittest import TestCase
from random import Random
from aisle.domain import gold, latest
from aisle.environment import initial, apply, worlds
from aisle.reference import Reference, enumerate_small
from aisle.planning import choose
from aisle.warehouse import layouts, route, validate, minutes
from aisle.gold import exhaustive


class Engine(TestCase):
    def test_crosscheck(self):
        r = Random(81)
        for i in range(36):
            t = r.randrange(8, 13)
            c = gold(t, r.randrange(7))
            if i % 3:
                c.update(
                    escalation=30,
                    budget=r.randrange(8),
                    windows=[
                        dict(kind=r.choice(["silent", "note", "explicit", "version"]), t=1, key="Y")
                    ],
                )
                c["fields"]["X"].update(at_end=bool(i % 2), approval=bool(i % 4))
            ref = Reference(c)
            value, actions, count = enumerate_small(c)
            self.assertEqual((value, actions), (ref.root()["value"], ref.root()["actions"]))
            self.assertIn(choose(c, initial(c)), actions)
            if i % 3 == 0:
                self.assertEqual(count, 74)
                self.assertEqual(value, exhaustive(t, c["fields"]["X"]["fee"])["value"])

    def test_prefixes_and_floor(self):
        for t in (9, 10):
            c = gold(t)
            ref = Reference(c)
            self.assertEqual(ref.base, [10, 10, 10, 0])
            ref.root()

            def visit(raw, g, prefix):
                import json

                s = json.loads(raw)
                r = ref.solve(raw, g)
                self.assertEqual(r["actions"], exhaustive(t, prefix=prefix)["actions"])
                for a in "XY":
                    if a not in dict(prefix):
                        for key, ids in ref.branch(s, g, a):
                            visit(key, ids, prefix + [(a, int(latest(json.loads(key))[a]))])

            from aisle.domain import dump

            visit(dump(initial(c)), ref.ids, [])

    def test_event(self):
        c = gold(16)
        c.update(start=6, windows=[dict(key="X", t=7, kind="silent")])
        c["fields"]["X"]["limit"] = 2
        w = {"X": True, "Y": True, "X@7": False}
        s = apply(c, initial(c), "X", w)
        self.assertEqual(
            (s["evidence"][0]["as_of"], s["t"], s["notices"], latest(s)), (6, 7, [], {})
        )
        self.assertTrue(s["evidence"][0]["value"])
        self.assertFalse(latest(apply(c, s, "X", w))["X"])
        c["fields"]["X"]["at_end"] = True
        self.assertFalse(latest(apply(c, initial(c), "X", w))["X"])
        c["windows"][0]["kind"] = "note"
        self.assertTrue(latest(apply(c, initial(c), "X", w))["X"])
        c["fields"]["X"]["ttl"] = 1
        self.assertNotIn("X", latest(apply(c, apply(c, initial(c), "X", w), "Y", w)))

    def test_limits(self):
        c = gold(7)
        self.assertEqual(Reference(c).root()["actions"], [])
        c = gold()
        c.update(budget=0)
        self.assertEqual(Reference(c).root()["actions"], ["manual"])
        c = gold(10, 0)
        self.assertEqual(Reference(c).root()["value"], 0)
        c["fields"]["X"].update(approval=True, fee=1)
        c.update(budget=1)
        self.assertEqual(Reference(c).base[-1], 1)
        self.assertEqual(apply(c, initial(c), "auto", worlds(c)[-1])["terminal"], "rejected")

    def test_routes(self):
        for i, distance in enumerate((82, 32, 52)):
            l = layouts(i)
            self.assertEqual(route(l)["distance"], distance)
        l = layouts(0)
        self.assertEqual(minutes(l, route(l)), 11)
        self.assertIsNone(route(l, [4]))
        self.assertGreater(route(l, [3])["distance"], route(l)["distance"])
        with self.assertRaises(ValueError):
            validate(l, route(l), [4])
        l["demand"]["R4"] = 5
        self.assertIsNone(route(l))
