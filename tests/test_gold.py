import unittest
from aisle.gold import exhaustive, replay, trees, WORLDS


class Golden(unittest.TestCase):
    def test_all(self):
        self.assertEqual(len(set(trees())), 74)
        for deadline, fee, objective, loss, actions in (
            (10, 1, "regret", 2, ["X", "Y"]),
            (9, 1, "regret", 10, ["manual"]),
            (10, 5, "regret", 10, ["X", "Y", "manual"]),
            (10, 6, "regret", 10, ["manual"]),
            (10, 1, "cost", 10, ["manual"]),
        ):
            r = exhaustive(deadline, fee, objective)
            self.assertEqual((r["value"], r["actions"]), (loss, actions))
        for a, b in ("XY", "YX"):
            for t in (9, 10):
                self.assertEqual(exhaustive(t, prefix=[(a, 0)])["actions"], ["manual"])
                self.assertEqual(
                    exhaustive(t, prefix=[(a, 1)])["actions"], [b if t == 10 else "manual"]
                )
                for i in (0, 1):
                    for j in (0, 1):
                        actions = ["auto"] if i * j else ["manual"] if t == 10 else []
                        self.assertEqual(exhaustive(t, prefix=[(a, i), (b, j)])["actions"], actions)

    def test_worst_branch(self):
        two = ("X", "manual", ("Y", "manual", "auto"))
        self.assertEqual(max(replay(two, w, 10, 1, "cost")["loss"] for w in WORLDS), 12)
        self.assertEqual(max(replay(("Y", "manual", "manual"), w, 10)["loss"] for w in WORLDS), 11)
        self.assertFalse(replay(two, "10", 9)["ok"])
        self.assertTrue(replay(two, "10", 10)["ok"])
