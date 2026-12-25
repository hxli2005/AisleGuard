"""Feasibility at a loss threshold, using only the public contract and paid observations."""

from functools import lru_cache
from copy import deepcopy
from math import inf
from .domain import assignments, charge, duration, fits, keys, latest, queries, record, refresh


def symbol(c, k, t):
    return next(
        (
            f"{k}@{at}"
            for at in sorted(
                (
                    w["t"]
                    for w in c["windows"]
                    if w["kind"] != "note" and w["key"] == k and w["t"] <= t
                ),
                reverse=True,
            )
        ),
        k,
    )


def support(c, s):
    fixed = {symbol(c, e["key"], e["as_of"]): e["value"] for e in s["evidence"]}
    return [
        c["known"] | fixed | assignment
        for assignment in assignments([k for k in keys(c) if k not in fixed])
    ]


def floor_cost(c, case):
    """Price with perfect knowledge. Waiting and procedural permissions still matter."""
    if c["objective"] == "cost":
        return 0
    agenda = [(c["start"], 0, c["steps"], {}, dict.fromkeys(c["known"], c["start"]))]
    best = c["escalation"] if c["escalation"] is not None else inf
    while agenda:
        t, cost, left, counts, signatures = agenda.pop()
        for p in c["plans"].values():
            if cost + p["cost"] >= best or t + p["duration"] > c["deadline"]:
                continue
            for k, v in p["needs"].items():
                f = c["fields"][k]
                at = signatures.get(k)
                if case[symbol(c, k, t)] != v or (
                    f.get("approval")
                    and (
                        at is None
                        or symbol(c, k, at) != symbol(c, k, t)
                        or t - at >= f.get("ttl", inf)
                    )
                ):
                    break
            else:
                best = cost + p["cost"]
        if left <= 1 or cost >= best:
            continue
        for a in queries(c, dict(steps=left, t=t, budget=c["budget"] - cost, counts=counts)):
            f = c["fields"].get(a, {})
            if not c["windows"] and not f.get("approval"):
                continue
            end = t + duration(c, a)
            signed = signatures.copy()
            if f.get("approval"):
                signed[a] = end if f.get("at_end") else t
            for w in c["windows"]:
                if t < w["t"] <= end and w["kind"] == "explicit":
                    signed[w["key"]] = w["t"]
            agenda.append(
                (end, cost + charge(c, a), left - 1, counts | {a: counts.get(a, 0) + 1}, signed)
            )
    return best


def forecast(c, s, a, cases, static=False):
    """Split hypotheses by answers, never by their unobserved bits."""
    t = s["t"]
    end = t if static else t + duration(c, a)
    arrivals = [
        (w["key"], w["t"]) for w in c["windows"] if t < w["t"] <= end and w["kind"] == "explicit"
    ]
    if a in c["fields"]:
        arrivals.append((a, end if c["fields"][a].get("at_end") else t))
    groups = {}
    for i, case in enumerate(cases):
        values = tuple(case[symbol(c, k, at)] for k, at in arrivals)
        groups.setdefault(values, []).append(i)
    for values, index in groups.items():
        new = deepcopy(s)
        new.update(t=end, budget=s["budget"] - charge(c, a), steps=s["steps"] - 1)
        new["counts"][a] = s["counts"].get(a, 0) + 1
        for (k, at), b in zip(arrivals, values):
            record(c, new, k, b, at, end)
        refresh(c, new)
        yield new, index


def choose(c, s, depth=None, static=False, limit=None):
    """Binary search for a feasible guarantee. Stop on ties and prefer cheaper plans."""
    cases = support(c, s)
    floors = [floor_cost(c, w) for w in cases]
    cap = c["budget"] + max([c["escalation"] or 0] + [p["cost"] for p in c["plans"].values()])

    def visit(state, idx, left):
        @lru_cache(None)
        def successors(a):
            return [
                visit(new, tuple(idx[k] for k in sub), left - 1)
                for new, sub in forecast(c, state, a, [cases[i] for i in idx], static)
            ]

        facts = latest(state)
        choices = sorted(
            (p["cost"], k)
            for k, p in c["plans"].items()
            if fits(p, state["t"], c["deadline"], facts)
        )
        if c["escalation"] is not None:
            choices.append((c["escalation"], "escalate"))
        base = min(floors[i] for i in idx)
        actions = sorted(queries(c, state), key=lambda k: (k in facts, charge(c, k), k))[:limit]

        @lru_cache(None)
        def feasible(bound):
            for price, k in choices:
                if price <= bound + base:
                    return k
            if left > 0:
                for a in actions:
                    if all(child(bound - charge(c, a)) for child in successors(a)):
                        return a
            return None

        return feasible

    feasible = visit(s, tuple(range(len(cases))), s["steps"] - 1 if depth is None else depth)
    lo, hi = -cap, cap
    while lo < hi:
        mid = (lo + hi) // 2
        if feasible(mid) is None:
            lo = mid + 1
        else:
            hi = mid
    return feasible(lo)
