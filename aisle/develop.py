"""Manual sequential hypotheses, automatic measurement and retention on dev only."""

import argparse
from pathlib import Path
from .storage import load, packed, atomic, checkpoint, fingerprint
from .evaluation import evaluate, summary
from .dataset import generate
from .policies import RULES
from .domain import digest


def trial(method, parent, hypothesis):
    path = Path("runs/dev") / (method + ".json.gz")
    dataset = generate("dev")
    key = fingerprint(
        [
            "aisle/" + n + ".py"
            for n in [
                "dataset",
                "evaluation",
                "reference",
                "environment",
                "policies",
                "planning",
                "domain",
                "tools",
            ]
        ]
    )
    if path.exists():
        raise ValueError("retained trial already exists")
    rows = [evaluate(t, method) for t in dataset]
    packed(path, rows)
    base = load(path.with_name(parent + ".json.gz")) if parent else []
    stats = summary(rows)
    keep = not base or (
        (stats["failed"], stats["loss"]) < (summary(base)["failed"], summary(base)["loss"])
        and all(a["safe"] or not b["safe"] for a, b in zip(rows, base))
    )
    print(method, stats)
    for r in rows:
        if r["penalized"]:
            print(r["id"], r["factor"], r["first"], r["allowed"], r["penalized"])
    record = dict(
        method=method,
        parent=parent,
        hypothesis=hypothesis,
        source=key,
        data=digest(dataset),
        stats=stats,
        keep=keep,
        policy=RULES[method],
    )
    atomic(path.with_suffix("").with_suffix(".json"), record)
    best = method if keep else parent
    checkpoint(
        "Dev / " + method,
        f"{hypothesis}。32 题，失败 {stats['failed']}，带惩罚损失 {stats['loss']:.3f}。"
        + ("保留。" if keep else "未超过父版本，保留为对照。"),
        "归类失败并检验下一个假设。",
        candidate=record,
        best=best,
        status="billing_blocked",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("method", choices=RULES)
    p.add_argument("hypothesis")
    p.add_argument("--parent", default="")
    a = p.parse_args()
    trial(a.method, a.parent, a.hypothesis)
