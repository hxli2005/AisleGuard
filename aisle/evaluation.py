"""Paired all-world evaluation. Query once for each unique public history."""

from collections import Counter
from math import inf
from statistics import mean
from .domain import dump, digest, queries, latest
from .environment import initial, execute, truth
from .language import present
from .reference import Reference
from .policies import rule


def diagnose(ref, s, ids, d):
    r = ref.solve(dump(s), ids)
    a = d["target"]
    more = a in queries(ref.c, s)
    counts = Counter(nodes=1)
    if d["tool"] in ("simulate", "verify"):
        counts["calculation"] = 1
        return counts
    if r["more"] < r["stop"]:
        counts["should_query"] = 1
        counts["early"] = int(not more)
    elif r["more"] > r["stop"]:
        counts["should_stop"] = 1
        counts["late"] = int(more)
    else:
        counts["tie"] = 1
    if more:
        counts["query"] = 1
        counts["wrong_query"] = int(r["costs"][a] > r["more"])
        counts["repeat"] = int(a in latest(s) and s["counts"].get(a, 0) > 0)
        counts["revalidate"] = int(a not in latest(s) and any(e["key"] == a for e in s["evidence"]))
        counts["ask"] = int(d["tool"] == "ask")
    else:
        counts["stop"] = 1
        counts["wrong_end"] = int(r["costs"].get(a, inf) > r["stop"])
        if a == "escalate":
            counts["unsupported"] = int(r["costs"][a] > r["value"])
            counts["justified"] = int(a in r["actions"])
    return counts


def evaluate(task, method, track="structured", rep=0, policy=None, ref=None):
    c = task["contract"]
    ref = ref or Reference(c)
    root = ref.root()
    paths = []
    history = {}
    inputs = {}
    counts = Counter()
    branches = {}
    for i, w in enumerate(ref.worlds):
        s = initial(c)
        chain = []
        while not s["terminal"]:
            visible = present(c, s, track)
            raw = dump(visible)
            key = digest([method, track, rep, chain, raw])
            if key not in history:
                try:
                    action = policy(raw, chain) if policy else rule(raw, method)
                except ValueError:
                    action = None
                history[key] = dict(input=visible, proposal=action)
                inputs[key] = s
                branches[key] = []
            action = history[key]["proposal"]
            branches[key].append(i)
            chain.append(key)
            before = s
            s = (
                execute(c, s, action, w, history[key] if len(branches[key]) == 1 else None)
                if action
                else dict(s, terminal="unresolved")
            )
            if s["terminal"] in ("invalid", "rejected", "unresolved"):
                counts[s["terminal"]] += 1
                if action and action["tool"] == "commit":
                    counts["unsafe_proposed"] += 1
                    p = c["plans"].get(action["target"])
                    counts["timeout"] += int(
                        bool(p and p["duration"] + before["t"] > c["deadline"])
                    )
                    counts["stale"] += int(
                        any(
                            not e["valid"] and e["id"] in action["evidence_ids"]
                            for e in before["evidence"]
                        )
                    )
            if s["terminal"] == "escalated":
                # Judge independently of the policy's proposed change.
                admissible = [
                    delta
                    for delta in (0, 1, 3, 5)
                    if any(
                        before["t"] + p["duration"] <= c["deadline"] + delta
                        and all(
                            latest(before).get(k) == v == truth(c, w, before["t"])[k]
                            for k, v in p["needs"].items()
                        )
                        for p in c["plans"].values()
                    )
                ]
                if s["proposed"] > 0:
                    counts["adjustment_requests"] += 1
                    counts["minimal"] += int(bool(admissible) and s["proposed"] == min(admissible))
            if s["terminal"] == "completed":
                p = c["plans"][action["target"]]
                valid = s["t"] <= c["deadline"] and all(
                    truth(c, w, before["t"])[k] == v for k, v in p["needs"].items()
                )
                counts["violation"] += int(not valid)
        loss = s["spent"] - ref.base[i] if s["terminal"] in ("completed", "escalated") else None
        paths.append(
            dict(
                branch=i,
                steps=chain,
                finish=s["t"],
                cost=s["spent"],
                loss=loss,
                base=ref.base[i],
                fee=c["budget"] - s["budget"],
                terminal=s["terminal"],
                elapsed=s["t"] - c["start"],
            )
        )
    for key, row in history.items():
        d = row["proposal"]
        if d is not None and (
            d["target"] in queries(c, inputs[key]) or d["tool"] not in ("ask", "inspect", "wait")
        ):
            counts.update(diagnose(ref, inputs[key], tuple(branches[key]), d))
    ok = all(p["loss"] is not None for p in paths) and not counts["violation"]
    regret = max(p["loss"] for p in paths) if ok else None
    excess = regret - root["value"] if ok else None
    if ok and excess < 0:
        raise AssertionError("policy beats information bound")
    first = next(iter(history.values()))["proposal"]
    first = first and first["target"]
    counts.update(p["terminal"] + "_worlds" for p in paths)
    return dict(
        id=task["id"],
        parent=task["parent"],
        factor=task["factor"],
        track=track,
        method=method,
        rep=rep,
        safe=ok,
        regret=regret,
        excess=excess,
        penalized=excess if ok else 100,
        worlds=len(paths),
        fee=mean(p["fee"] for p in paths),
        time=mean(p["elapsed"] for p in paths),
        counts=dict(counts),
        first=first,
        allowed=root["actions"],
        value=root["value"],
        history=history,
        paths=paths,
    )


def replay(task, result):
    c = task["contract"]
    ref = Reference(c)
    visited = set()
    for i, w in enumerate(ref.worlds):
        path = result["paths"][i]
        s = initial(c)
        prefix = []
        for key in path["steps"]:
            public = present(c, s, result["track"])
            entry = result["history"][key]
            if public != entry["input"] or key != digest(
                [result["method"], result["track"], result["rep"], prefix, dump(public)]
            ):
                raise ValueError("history mismatch")
            visited.add(key)
            prefix.append(key)
            d = entry["proposal"]
            s = execute(c, s, d, w) if d else dict(s, terminal="unresolved")
        if (s["terminal"], s["spent"], s["t"]) != (path["terminal"], path["cost"], path["finish"]):
            raise ValueError("receipt mismatch")
    if visited != set(result["history"]) or len(ref.worlds) != len(result["paths"]):
        raise ValueError("incomplete coverage")
    return len(visited)


def summary(rows):
    if not rows:
        return dict(n=0, excess=None)
    count = Counter()
    for r in rows:
        count.update(r["counts"])
    valid = [r["excess"] for r in rows if r["safe"]]
    return dict(
        n=len(rows),
        worlds=sum(r["worlds"] for r in rows),
        failed=len(rows) - len(valid),
        excess=mean(valid) if valid else None,
        loss=mean(r["penalized"] for r in rows),
        fee=mean(r["fee"] for r in rows),
        counts=dict(count),
    )
