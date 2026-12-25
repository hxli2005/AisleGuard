"""Private simulator. Only serialised public config and state may reach a policy."""

from copy import deepcopy
from .domain import (
    adjustment,
    assignments,
    charge,
    duration,
    fits,
    keys,
    latest,
    queries,
    record,
    references,
    refresh,
)


def initial(c):
    s = dict(
        t=c["start"],
        spent=0,
        budget=c["budget"],
        steps=c["steps"],
        counts={},
        notices=[],
        evidence=[],
        terminal=None,
    )
    for k, b in c["known"].items():
        record(c, s, k, b, s["t"], s["t"])
    return s


def worlds(c):
    return list(assignments(keys(c)))


def truth(c, world, t):
    facts = c["known"] | {k: b for k, b in world.items() if k in c["fields"]}
    for w in sorted(c["windows"], key=lambda x: x["t"]):
        if w["kind"] != "note" and w["t"] <= t:
            facts[w["key"]] = world[f"{w['key']}@{w['t']}"]
    return facts


def observe(c, s, a, world):
    """Opening snapshot, (start,end] events, then delivery. No future values in notices."""
    out = deepcopy(s)
    out["steps"] -= 1
    out["t"] += duration(c, a)
    out["budget"] -= charge(c, a)
    out["spent"] += charge(c, a)
    out["counts"][a] = s["counts"].get(a, 0) + 1
    for w in sorted(c["windows"], key=lambda w: w["t"]):
        if s["t"] < w["t"] <= out["t"] and w["kind"] != "silent":
            out["notices"].append(w)
            k = w["key"]
            if w["kind"] == "explicit":
                record(c, out, k, truth(c, world, w["t"])[k], w["t"], out["t"])
    if a in c["fields"]:
        t = out["t"] if c["fields"][a].get("at_end") else s["t"]
        record(c, out, a, truth(c, world, t)[a], t, out["t"])
    refresh(c, out)
    return out


def apply(c, s, action, world, ids=None, proposed=None):
    if s["terminal"] or s["steps"] <= 0:
        raise ValueError("terminal history")
    if action in queries(c, s):
        return observe(c, s, action, world)
    out = deepcopy(s)
    out["steps"] -= 1
    out["terminal"] = "rejected"
    if action in c["plans"]:
        p = c["plans"][action]
        cited = ids is None or set(references(s, p["needs"])) <= set(ids)
        if cited and all(
            fits(p, s["t"], c["deadline"], x) for x in (latest(s), truth(c, world, s["t"]))
        ):
            # Commit atomically reserves the stock, slot and authorization for execution.
            out["t"] += p["duration"]
            out["spent"] += p["cost"]
            out["terminal"] = "completed"
    if action == "escalate" and c["escalation"] is not None:
        out["spent"] += c["escalation"]
        out["terminal"] = "escalated"
        out["proposed"] = proposed
        out["minimum_visible"] = adjustment(c, s)
    return out


def inject(c, s, world, kind):
    """Operator creates a fresh fork at this instant. Never overwrite a previous run."""
    c, s, world = map(deepcopy, (c, s, world))
    key = {"note": "permit", "revoke": "permit", "reserve": "stock"}[kind]
    w = dict(key=key, t=s["t"], kind="note" if kind == "note" else "explicit")
    c["windows"].append(w)
    s["notices"].append(w)
    if kind != "note":
        world[f"{key}@{s['t']}"] = False
        record(c, s, key, False, s["t"], s["t"])
    refresh(c, s)
    return c, s, world


def execute(c, s, d, world, metrics=None):
    """Use the proposed action verbatim or fail. Never silently substitute a plan."""
    from .tools import validate, compute
    import time

    try:
        validate(c, s, d)
    except ValueError as error:
        return dict(s, terminal="invalid", error=str(error))
    if d["tool"] in ("simulate", "verify"):
        started = time.perf_counter_ns()
        result = compute(c, s, d)
        if metrics is not None:
            metrics["compute_ns"] = time.perf_counter_ns() - started
        # CPU time is a resource metric, excluded from the public history.
        return dict(
            s,
            steps=s["steps"] - 1,
            local=s.get("local", 0) + 1,
            calculations=s.get("calculations", []) + [result],
        )
    return apply(c, s, d["target"], world, d["evidence_ids"], d["change"])
