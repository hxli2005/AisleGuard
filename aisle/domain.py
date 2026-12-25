"""Public contracts. Everything here is safe for a policy to see."""

from itertools import product
from hashlib import sha256
import json


def dump(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(value):
    return sha256(dump(value).encode()).hexdigest()


def field(label, fee=1, delay=1, limit=1, source="WMS", **changes):
    return dict(label=label, fee=fee, delay=delay, limit=limit, source=source, **changes)


def plan(label, duration, cost, **needs):
    return dict(label=label, duration=duration, cost=cost, needs=needs)


def gold(deadline=10, fee=1, objective="regret"):
    return dict(
        title="自动线与人工兜底",
        deadline=deadline,
        objective=objective,
        start=0,
        budget=fee * 2,
        steps=3,
        known={},
        windows=[],
        escalation=None,
        waits=[],
        fields={"X": field("可用库存充足", fee), "Y": field("自动工位可用", fee, source="WCS")},
        plans={"auto": plan("自动线", 6, 0, X=True, Y=True), "manual": plan("人工兜底", 8, 10)},
    )


def fits(p, t, deadline, facts):
    return t + p["duration"] <= deadline and all(facts.get(k) == b for k, b in p["needs"].items())


def assignments(keys):
    for values in product([False, True], repeat=len(keys)):
        yield dict(zip(keys, values))


def latest(state):
    return {e["key"]: e["value"] for e in state["evidence"] if e["valid"]}


def available(c, s):
    if s["steps"] <= 1:
        return []
    return [
        k
        for k, f in c["fields"].items()
        if f["fee"] <= s["budget"]
        and s["counts"].get(k, 0) < f["limit"]
        and s["t"] + f["delay"] <= c["deadline"]
    ]


def queries(c, s):
    return available(c, s) + [
        f"wait:{m}" for m in c["waits"] if s["steps"] > 1 and s["t"] + m <= c["deadline"]
    ]


def charge(c, a):
    return c["fields"].get(a, {}).get("fee", 0)


def duration(c, a):
    if a.startswith("wait:"):
        return int(a.split(":")[1])
    return c["fields"][a]["delay"]


def keys(c):
    """Public independent support: one bit per initially unknown or reset field."""
    return sorted(
        [k for k in c["fields"] if k not in c["known"]]
        + [f"{w['key']}@{w['t']}" for w in c["windows"] if w["kind"] != "note"]
    )


def version(c, k, t):
    return sum(w["key"] == k and w["kind"] != "note" and w["t"] <= t for w in c["windows"])


def record(c, s, k, value, as_of, received, source=None):
    f = c["fields"][k]
    s["evidence"].append(
        dict(
            id="E" + str(len(s["evidence"]) + 1),
            key=k,
            value=value,
            scope=c.get("sku", "wave"),
            source=source or f["source"],
            as_of=as_of,
            received_at=received,
            valid=True,
            version=version(c, k, as_of),
            expires=as_of + f["ttl"] if "ttl" in f else None,
            supports=[a for a, p in c["plans"].items() if k in p["needs"]],
        )
    )


def refresh(c, s):
    for e in s["evidence"]:
        if e["version"] != version(c, e["key"], s["t"]):
            e.update(valid=False, reason="版本窗口已跨越")
        elif e["expires"] is not None and s["t"] >= e["expires"]:
            e.update(valid=False, reason="超过有效期")
        elif any(x["key"] == e["key"] and x["as_of"] > e["as_of"] for x in s["evidence"]):
            e.update(valid=False, reason="已被新证据取代")


def references(s, needs):
    ids = {}
    for e in s["evidence"]:
        if e["valid"] and e["key"] in needs:
            ids[e["key"]] = e["id"]
    return list(ids.values())


def adjustment(c, s):
    """First admissible time extension supported by evidence. It grants no approval."""
    return next(
        (
            d
            for d in [0, 1, 3, 5]
            if any(fits(p, s["t"], c["deadline"] + d, latest(s)) for p in c["plans"].values())
        ),
        None,
    )
