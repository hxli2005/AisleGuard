import unittest
from aisle.stories import replay_story
from aisle.tools import compute, request
from aisle.domain import gold
from aisle.environment import initial, execute


class Stories(unittest.TestCase):
    def test_four(self):
        def run(scene, t=10, **opts):
            return replay_story(dict(scene=scene, deadline=t, fee=1, bits="10", **opts))

        for scene, t, expected in [
            ("gold", 10, "manual"),
            ("gold", 9, "manual"),
            ("route", 15, "A09"),
            ("late", 4, "escalate"),
        ]:
            record = run(scene, t)
            self.assertEqual(record["trace"][-2]["decision"]["target"], expected)
            self.assertEqual(run(scene, t), record)
        self.assertEqual(run("late", 4)["trace"][-1]["state"]["proposed"], 3)
        self.assertEqual(run("route", 15, free=True)["trace"][-2]["decision"]["target"], "A08")
        for event, plan in [("note", "primary"), ("reserve", "alternate"), ("revoke", "manual")]:
            record = run("change", event=event)
            self.assertEqual(record["trace"][-2]["decision"]["target"], plan)
            self.assertEqual(record["trace"][0], run("change")["trace"][0])
        self.assertEqual(
            run("gold", actions=["auto"])["trace"][-1]["state"]["terminal"], "rejected"
        )
        self.assertEqual(run("gold", 10, method="B3")["cases"][2]["loss"], 2)
        self.assertIsNone(run("gold", 9, method="B3")["cases"][2]["loss"])

    def test_proof(self):
        c = gold()
        c.update(escalation=30)
        s = initial(c)
        d = request(c, s, "auto", "test")
        d.update(tool="simulate", assumptions=["X=true", "Y=true"])
        self.assertTrue(compute(c, s, d)["conditional"])
        new = execute(c, s, d, {"X": False, "Y": False})
        self.assertEqual(new, execute(c, s, d, {"X": True, "Y": True}))
        self.assertEqual(new["calculations"][0]["checks"]["X"]["status"], "unknown")
        d.update(tool="verify", assumptions=[])
        self.assertEqual(execute(c, new, d, {})["steps"], 1)
        self.assertEqual(execute(c, s, d | dict(target="*"), {})["terminal"], "invalid")
