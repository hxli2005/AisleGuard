"""Post-hoc only. Verify native events against the Gym receipt. Never imported by a policy."""

import json
import subprocess
from collections import Counter, defaultdict
from itertools import pairwise

from .bench import SCRATCH, dump, sha


def events(scene, seed, slots, base="auction"):
    data = dump({"scene": scene, "seed": seed, "slots": slots, "base": base})
    binary = SCRATCH / "events-target/release/dispatch-events"
    return json.loads(subprocess.check_output([binary], input=data.encode(), timeout=60))


def order_book(log):
    """Sensitivity check: all distinct tasks must have their own TaskComplete."""
    tasks = defaultdict(list)
    for task, order, *_ in log["tasks"]:
        tasks[order].append(task)
    first = {}
    for event in log["events"]:
        if event["event_type"] == "TaskComplete":
            first.setdefault(event["details"]["task_id"], event["timestamp"])
    result = {}
    for oid, arrival, due, _, total, *_ in log["orders"]:
        if len(tasks[oid]) != total:
            raise ValueError("order line count")
        end = max(first.get(k, float("inf")) for k in tasks[oid])
        if end == float("inf"):
            tag = "overdue" if due <= log["end"] else "open"
            end = None
        else:
            tag = "on_time" if end <= due else "late"
        result[oid] = {"arrival": arrival, "due": due, "tasks": tasks[oid], "end": end, "status": tag}
    return result


def order_hash(log):
    return sha(dump([order[:5] for order in log["orders"]]).encode())


def check_events(log, trace=None):
    offers = log["offers"]
    if trace is not None and [o[4] for o in offers] != [t[2] for t in trace]:
        raise ValueError("Gym / event replay choice mismatch")
    assigned = Counter()
    completed, tasks = [], []
    for event in log["events"]:
        d = event["details"]
        if event["event_type"] == "TaskAssign":
            assigned[event["timestamp"], d["task_id"], d["robot_id"]] += 1
        elif event["event_type"] == "TaskComplete":
            tasks.append(d["task_id"])
        else:
            completed.append(d["order_id"])
    if len(completed) != log["completed"]:
        raise ValueError("incomplete trace")
    reserved, duplicate, accepted = set(), [], Counter()
    for k, (rnd, clock, task, _, car, _) in enumerate(offers):
        if car is None:
            continue
        if (rnd, car) in reserved:
            duplicate.append(k)
        else:
            accepted[clock, task, car] += 1
            reserved.add((rnd, car))
    if accepted != assigned:
        raise ValueError("TaskAssign reconciliation")
    counts = Counter(o["status"] for o in order_book(log).values())
    denom = sum(counts.values()) - counts["open"]
    return {
        "stream": order_hash(log),
        "orders": len(log["orders"]),
        "assigned": sum(assigned.values()),
        "deferred": sum(o[4] is None for o in offers),
        "dropped": len(duplicate),
        "dropped_overrides": sum(trace[k][1] is not None for k in duplicate) if trace else None,
        "same_clock_rounds": sum(a[0] != b[0] and a[1] == b[1] for a, b in pairwise(offers)),
        "boundary_errors": sum(
            (a[0] != b[0]) != (a[1] != b[1] or b[2] <= a[2]) for a, b in pairwise(offers)
        ),
        "repeat_completion_events": len(completed) - len(set(completed)),
        "repeat_task_events": len(tasks) - len(set(tasks)),
        "unique_on": counts["on_time"],
        "unique_denominator": denom,
        "unique_service": counts["on_time"] / denom if denom else 0.0,
    }


def audit(cell):
    row, trace = cell["row"], cell["trace"]
    base = "nearest_robot" if row["method"] == "nearest_robot" else "auction"
    log = events(row["scene"], row["seed"], [t[1] for t in trace], base)
    if (log["end"], log["completed"], log["late"]) != (
        row["sim_time_s"],
        row["orders_completed"],
        row["orders_late"],
    ):
        raise ValueError("Gym / native terminal mismatch")
    return check_events(log, trace)


def inspect_all():
    import gzip

    from .bench import BASELINES, DEV, ROOT, TEST, atomic, load, receipt
    from .records import SCENARIOS
    from .study import FULL, SCREEN, verify_lock

    primary = verify_lock()
    rows = []
    for split, methods in (("dev", (*FULL, *SCREEN)), ("test", (*BASELINES, primary))):
        for scene in SCENARIOS:
            for seed in DEV if split == "dev" else TEST:
                stream = None
                for method in methods:
                    if method in SCREEN and seed not in DEV[:2]:
                        continue
                    path = receipt(split, method, scene, seed)
                    cell = load(path)
                    result = audit(cell)
                    if stream and result["stream"] != stream:
                        raise ValueError(f"different external orders {scene} {seed} {method}")
                    stream = result["stream"]
                    rows.append(
                        dict(
                            split=split,
                            method=method,
                            scene=scene,
                            seed=seed,
                            receipt=sha(path.read_bytes()),
                            **result,
                        )
                    )
    path = ROOT / "events.json.gz"
    if path.exists() and load(path) != rows:
        raise ValueError("native replay differs from archived check")
    if not path.exists():
        atomic(path, gzip.compress(dump(rows).encode(), mtime=0))
    print(len(rows), "complete native replays with matched offers, assignments and order streams")
