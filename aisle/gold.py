"""Independent exhaustive policy trees. Observer only."""

from itertools import product

WORLDS = ("00", "01", "10", "11")


def trees(fields="XY"):
    yield "auto"
    yield "manual"
    for k in fields:
        children = tuple(trees(fields.replace(k, "")))
        for left, right in product(children, repeat=2):
            yield (k, left, right)


def replay(tree, world, deadline, fee=1, objective="regret", elapsed=0):
    path = []
    while isinstance(tree, tuple):
        key = tree[0]
        bit = int(world["XY".index(key)])
        elapsed += 1
        path.append((key, bit))
        tree = tree[1 + bit]
    auto = tree == "auto"
    finish = elapsed + (6 if auto else 8)
    ok = finish <= deadline and (not auto or world == "11")
    cost = len(path) * fee + (0 if auto else 10)
    base = 10 if world != "11" and objective == "regret" else 0
    return dict(path=path, decision=tree, finish=finish, ok=ok, cost=cost, loss=cost - base)


def exhaustive(deadline, fee=1, objective="regret", prefix=()):
    fields = "".join(k for k in "XY" if k not in dict(prefix))
    possible = [w for w in WORLDS if all(int(w["XY".index(k)]) == v for k, v in prefix)]
    candidates = []
    for tree in trees(fields):
        rows = {w: replay(tree, w, deadline, fee, objective, len(prefix)) for w in possible}
        if all(x["ok"] for x in rows.values()):
            candidates.append((max(x["loss"] for x in rows.values()), tree, rows))
    if not candidates:
        return dict(value=None, actions=[], branches={})
    best = min(c[0] for c in candidates)
    optimal = [c for c in candidates if c[0] == best]
    return dict(
        value=best,
        actions=sorted({c[1][0] if isinstance(c[1], tuple) else c[1] for c in optimal}),
        branches=optimal[0][2],
        feasible=len(candidates),
    )


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("--fee", type=int, default=1)
    parser.add_argument("--objective", choices=["regret", "cost"], default="regret")
    args = parser.parse_args()
    print("自动线与人工兜底 |", len(list(trees())), "trees")
    for t in (10, 9):
        print(t, json.dumps(exhaustive(t, **vars(args)), ensure_ascii=False))
