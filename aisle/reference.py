"""Judges only. Information sets are partitions by observations, never by scenario ID."""

from functools import lru_cache
from itertools import product
from math import inf
import json
from .domain import charge, dump, fits, latest, queries
from .environment import initial, worlds, truth, observe


def clairvoyant(c, world):
    """Full knowledge waives only information. Mandatory approvals and clock remain."""

    def search(s):
        valid = latest(s)
        options = [
            p["cost"]
            for p in c["plans"].values()
            if fits(p, s["t"], c["deadline"], truth(c, world, s["t"]))
            and all(
                not c["fields"][k].get("approval") or valid.get(k) == v
                for k, v in p["needs"].items()
            )
        ]
        if c["escalation"] is not None:
            options.append(c["escalation"])
        for a in queries(c, s):
            if c["windows"] or c["fields"].get(a, {}).get("approval"):
                options.append(charge(c, a) + search(observe(c, s, a, world)))
        return min(options, default=inf)

    return search(initial(c))


def optimal(costs):
    best = min(costs.values(), default=inf)
    return dict(value=best, actions=sorted(k for k, v in costs.items() if v == best < inf))


class Reference:
    def __init__(self, c):
        self.c = c
        self.worlds = worlds(c)
        self.ids = tuple(range(len(self.worlds)))
        self.base = [clairvoyant(c, w) for w in self.worlds]
        self.solve = lru_cache(None)(self._solve)

    def branch(self, s, ids, a):
        groups = {}
        for i in ids:
            key = dump(observe(self.c, s, a, self.worlds[i]))
            groups.setdefault(key, []).append(i)
        return [(raw, tuple(group)) for raw, group in groups.items()]

    def root(self):
        return self.solve(dump(initial(self.c)), self.ids)

    def _solve(self, raw, ids):
        c, s = self.c, json.loads(raw)
        base = min(self.base[i] for i in ids) if c["objective"] == "regret" else 0
        stops = {
            k: p["cost"] - base
            for k, p in c["plans"].items()
            if fits(p, s["t"], c["deadline"], latest(s))
            and all(fits(p, s["t"], c["deadline"], truth(c, self.worlds[i], s["t"])) for i in ids)
        }
        if c["escalation"] is not None:
            stops["escalate"] = c["escalation"] - base
        cont = {
            a: charge(c, a) + max(self.solve(key, g)["value"] for key, g in self.branch(s, ids, a))
            for a in queries(c, s)
        }
        stop, more = (min(x.values(), default=inf) for x in (stops, cont))
        return dict(
            **optimal(stops | cont),
            costs=stops | cont,
            stop=stop,
            more=more,
            gain=None if stop == more == inf else stop - more,
        )


def enumerate_small(c):
    """Cartesian product of entire child cost vectors, no Bellman minimization."""
    from .environment import apply

    universe = worlds(c)

    def all_trees(s, ids):
        for a in list(c["plans"]) + (["escalate"] if c["escalation"] is not None else []):
            outcomes = {i: apply(c, s, a, universe[i]) for i in ids}
            yield (
                a,
                {
                    i: v["spent"] if v["terminal"] != "rejected" else inf
                    for i, v in outcomes.items()
                },
            )
        for a in queries(c, s):
            parts = {}
            for i in ids:
                new = apply(c, s, a, universe[i])
                parts.setdefault(dump(new), []).append(i)
            for branches in product(*(all_trees(json.loads(k), g) for k, g in parts.items())):
                yield a, {i: v for _, values in branches for i, v in values.items()}

    bases = [clairvoyant(c, w) if c["objective"] == "regret" else 0 for w in universe]
    best, first, count = inf, set(), 0
    for a, vector in all_trees(initial(c), range(len(universe))):
        count += 1
        worst = max(v - bases[i] if v < inf else inf for i, v in vector.items())
        if worst < best:
            best, first = worst, set()
        if worst == best < inf:
            first.add(a)
    return best, sorted(first), count
