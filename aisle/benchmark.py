"""Freeze before evaluation. Reuse exact completed cells, never tune on held-out outcomes."""

import argparse
from pathlib import Path
from .dataset import generate, SEED, SPLITS, structure
from .domain import digest, dump
from .evaluation import evaluate, replay, summary
from .policies import RULES
from .storage import load, atomic, packed, checkpoint, fingerprint
from .reference import Reference

TRACKS = ["structured", "natural"]
SOURCES = [
    "aisle/" + m + ".py"
    for m in (
        "benchmark",
        "dataset",
        "domain",
        "environment",
        "reference",
        "evaluation",
        "policies",
        "tools",
        "planning",
        "language",
    )
] + ["research/protocol.md"]
LOCK = Path("research/freeze.json")
CHOICE = Path("research/selection.json")


def protocol():
    groups = set()
    all_tasks = {}
    for split in SPLITS:
        tasks = generate(split)
        structures = {structure(t["contract"]) for t in tasks}
        if structures & groups:
            raise ValueError("structural overlap")
        groups |= structures
        all_tasks[split] = [
            {k: t[k] for k in ("id", "parent", "factor", "change")}
            | {"sha256": digest(t["contract"])}
            for t in tasks
        ]
    return dict(
        format="AG-1",
        seed_commit=digest(SEED),
        source=fingerprint(SOURCES),
        tasks=all_tasks,
        stats_seed=1907,
        resamples=2000,
        tolerance=0,
        reps=1,
        methods=list(RULES),
        tracks=TRACKS,
        comparators=["B0", "adaptive", "dynamic2", "B3"],
        primary=["dynamic2", "B3"],
        failure_cost=100,
    )


def check_lock():
    if load(LOCK) != protocol():
        raise ValueError("protocol drift. Preserve existing results and issue a new protocol.")


def cell(split, track, method):
    return Path(f"runs/AG-1/{split}/{track}/{method}.json.gz")


def read(split, track, method):
    p = cell(split, track, method)
    rows = load(p)
    if rows is None:
        return []
    if load(p.with_suffix(".sha")) != digest(rows):
        raise ValueError("corrupt cell " + str(p))
    return rows


def measure(split):
    tasks = generate(split)
    refs = {r["id"]: Reference(r["contract"]) for r in tasks}
    changed = False
    for track in TRACKS:
        for method in RULES:
            p = cell(split, track, method)
            if p.exists():
                read(split, track, method)
                continue
            results = [evaluate(t, method, track, ref=refs[t["id"]]) for t in tasks]
            atomic(p.with_suffix(".sha"), dump(digest(results)))
            packed(p, results)
            changed = True
    if not changed:
        return
    checkpoint(
        "AG-1 / " + split,
        f"完成 {split} {len(tasks)} 题 × {len(TRACKS)} 轨 × {len(RULES)} 规则。",
        "按冻结清单复核轨迹和区间。",
        status="billing_blocked",
        protocol=digest(load(LOCK)),
    )


def select():
    results = {m: summary(read("validation", "natural", m)) for m in load(LOCK)["comparators"]}
    best = min(results, key=lambda m: (results[m]["failed"], results[m]["loss"], results[m]["fee"]))
    return dict(
        protocol=digest(load(LOCK)), metrics=results, best=best, primary=load(LOCK)["primary"]
    )


def bench():
    check_lock()
    for split in ["dev", "validation"]:
        measure(split)
    if not CHOICE.exists():
        atomic(CHOICE, select())
    if load(CHOICE) != select():
        raise ValueError("selection drift")
    for split in ["frozen_test", "ood"]:
        measure(split)


def verify():
    check_lock()
    if load(CHOICE) != select():
        raise ValueError("invalid validation selection")
    count = nodes = 0
    for split in SPLITS:
        tasks = generate(split)
        for track in TRACKS:
            for method in RULES:
                rows = read(split, track, method)
                if len(rows) != len(tasks):
                    raise ValueError("missing rows")
                for t, r in zip(tasks, rows):
                    if (r["id"], r["method"], r["track"]) != (t["id"], method, track):
                        raise ValueError("wrong pairing")
                    nodes += replay(t, r)
                    count += 1
    print(f"AG-1 verified {count} question × track × rule records, {nodes} unique decisions")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["freeze", "bench", "verify"])
    op = p.parse_args().action
    if op == "freeze":
        if LOCK.exists():
            check_lock()
        else:
            atomic(LOCK, protocol())
    elif op == "bench":
        bench()
    else:
        verify()
