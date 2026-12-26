"""After a shift has been recorded, branch it one decision at a time."""

import gzip
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from .adapter import Trial, environment, public, score, step
from .audit import check_events, events, order_book, order_hash
from .bench import DEV, ROOT, SCRATCH, atomic, dump, load, receipt, sha
from .records import REPORT, table


def after(snapshot, slot):
    child = environment("Peak", snapshots=False)
    child.restore(snapshot)
    _, _, done, _, info = step(child, slot)
    robot = info["prev_choice"]
    while not done:
        _, _, done, _, info = step(child, None)
    return dict(robot=robot, **score(info))


def branch_pair(env, slot):
    before = env.decision_context()
    snapshot = env.snapshot()
    a, b = after(snapshot, None), after(snapshot, slot)
    if env.decision_context() != before:
        raise ValueError("fork moved the original episode")
    return a, b


def action_log(method, seed):
    cell = load(receipt("dev", method, "Peak", seed))
    shadow = events("Peak", seed, [t[1] for t in cell["trace"]])
    check_events(shadow, cell["trace"])
    if len(shadow["offers"]) != len(cell["trace"]):
        raise ValueError("offer count")
    return cell, shadow


def scan(job):
    method, seed = job
    cell, log = action_log(method, seed)
    path = SCRATCH / "post" / method / f"{seed}.json"
    key = sha(dump(cell).encode())
    if path.exists() and load(path)["key"] == key:
        return load(path)["rows"]
    env = environment("Peak")
    obs, _ = env.reset(seed=seed)
    claimed, rows = set(), []
    for k, (record, offer) in enumerate(zip(cell["trace"], log["offers"], strict=True)):
        _n, slot, robot, base, cost, us, reason = record
        rnd, clock, task, order, requested, suggested = offer
        if slot is not None:
            ctx = public(env, obs)
            cars = ctx["candidates"]
            a, b = branch_pair(env, slot)
            if (a["robot"], b["robot"]) != (suggested, requested):
                raise ValueError("reservation mismatch")
            default = next((c for c in cars if c["robot_id"] == suggested), None)
            if base != (default and default["slot"]):
                raise ValueError("base mismatch")
            kind = (
                "deferred"
                if suggested is None
                else "default_collision"
                if (rnd, suggested) in claimed
                else "override_collision"
                if (rnd, robot) in claimed
                else "two_cars"
            )
            delta = b["service_level"] - a["service_level"]
            rows.append(
                {
                    "seed": seed,
                    "decision": k,
                    "clock": clock,
                    "task": task,
                    "order": order,
                    "method": method,
                    "kind": kind,
                    "reason": reason,
                    "branches": cost,
                    "elapsed_us": us,
                    "default": suggested,
                    "robot": robot,
                    "slot": slot,
                    "base_slot": base,
                    "distance_a": default and default["distance_m"],
                    "distance_b": cars[slot]["distance_m"],
                    "speed_a": default and default["speed_mps"],
                    "speed_b": cars[slot]["speed_mps"],
                    "on_a": a["on_time"],
                    "denominator_a": a["denominator"],
                    "on_b": b["on_time"],
                    "denominator_b": b["denominator"],
                    "delta_on": b["on_time"] - a["on_time"],
                    "delta_pp": 100 * delta,
                }
            )
        if robot is not None:
            claimed.add((rnd, robot))
        obs, _, done, _, info = step(env, slot)
        if info["prev_choice"] != robot:
            raise ValueError("replay mismatch")
    if not done or not score(info).items() <= cell["row"].items():
        raise ValueError("terminal mismatch")
    atomic(path, dump({"key": key, "rows": rows}))
    return rows


def select(rows):
    options = [r for r in rows if r["kind"] == "two_cars"]
    if not options:
        raise ValueError("no two-car overrides")
    primary = next((r for r in options if r["delta_on"]), options[0])
    failure = next(
        (r for r in options if r["delta_pp"] < 0), next((r for r in options if r["delta_pp"] == 0), None)
    )
    picks = [primary]
    if failure and failure != primary:
        picks.append(failure)
    if primary["delta_pp"] <= 0:
        win = next((r for r in options if r["delta_pp"] > 0), None)
        if win and win not in picks:
            picks.append(win)
    tradeoff = next(
        (
            r
            for r in options
            if (r["distance_a"] - r["distance_b"])
            * (r["distance_a"] / r["speed_a"] - r["distance_b"] / r["speed_b"])
            < 0
            and r["delta_on"]
        ),
        None,
    )
    if tradeoff and tradeoff not in picks:
        picks.append(tradeoff)
    return picks


def details(r, folder):
    """Recompute the recorded evidence without passing any outcomes into the decision."""
    from .policy import decide

    k, method, seed = r["decision"], r["method"], r["seed"]
    cell, shadow = action_log(method, seed)
    env = environment("Peak")
    obs, _ = env.reset(seed=seed)
    prefix = [t[1] for t in cell["trace"][:k]]
    for slot in prefix:
        obs, _, _, _, _ = step(env, slot)
    ctx = public(env, obs)
    rnd = shadow["offers"][k][0]
    held = sorted({o[4] for o in shadow["offers"][:k] if o[0] == rnd and o[4] is not None})
    trial = Trial(env, seed, k)
    view = {"candidates": ctx["candidates"], "reserved": held, "budget": trial.limit}
    slot, reason = decide(method, view, trial.compare)
    if (slot, reason, trial.spent, trial.base) != (
        r["slot"],
        r["reason"],
        r["branches"],
        r["base_slot"],
    ):
        raise ValueError("archived decision did not reproduce")
    a, b = branch_pair(env, slot)
    if (a["on_time"], b["on_time"], 100 * (b["service_level"] - a["service_level"])) != (
        r["on_a"],
        r["on_b"],
        r["delta_pp"],
    ):
        raise ValueError("branches did not reproduce")
    ledgers = []
    for outcome, action in ((a, None), (b, slot)):
        log = events("Peak", seed, prefix + [action])
        check = check_events(log)
        if order_hash(log) != order_hash(shadow):
            raise ValueError("external order streams differ")
        if (log["completed"], log["late"], log["end"]) != (
            outcome["orders_completed"],
            outcome["orders_late"],
            outcome["sim_time_s"],
        ):
            raise ValueError("snapshot and event log differ")
        if not any(
            e["event_type"] == "TaskAssign"
            and e["timestamp"] == ctx["sim_time_s"]
            and e["details"]["task_id"] == ctx["task_id"]
            and e["details"]["robot_id"] == outcome["robot"]
            for e in log["events"]
        ):
            raise ValueError("chosen vehicle did not receive the task")
        ledger = order_book(log)
        ledgers.append(ledger)
        name = f"{seed}-{k}-{'keep' if action is None else 'change'}.json.gz"
        atomic(folder / name, gzip.compress(dump(log).encode(), mtime=0))
        outcome.update(audit=check, log=name)
    x, y = ledgers
    changes = [{"id": i, "before": x[i], "after": y[i]} for i in x if x[i]["status"] != y[i]["status"]]
    saved = [r["id"] for r in changes if r["after"]["status"] == "on_time"]
    hurt = [r["id"] for r in changes if r["before"]["status"] == "on_time"]
    if len(saved) - len(hurt) != b["audit"]["unique_on"] - a["audit"]["unique_on"]:
        raise ValueError("unique net mismatch")
    oid = ctx["order_id"]
    return {
        "source": r,
        "before": ctx,
        "round": rnd,
        "reserved": held,
        "prefix": prefix,
        "choice": slot,
        "default": trial.base,
        "budget": trial.limit,
        "batches": trial.calls,
        "keep": a,
        "change": b,
        "saved": saved,
        "hurt": hurt,
        "changes": changes,
        "focus": {"id": oid, "before": x[oid], "after": y[oid]},
        "nodes": shadow["nodes"],
    }


def build(jobs=4):
    from .study import verify_lock

    method = verify_lock()
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        rows = [r for group in pool.map(scan, [(method, s) for s in DEV]) for r in group]
    table(REPORT / "forks.csv", rows)
    folder = ROOT / "replay"
    examples = [details(r, folder) for r in select(rows)]
    data = {
        "method": method,
        "n": len(rows),
        "kinds": Counter(r["kind"] for r in rows),
        "wins": sum(r["delta_pp"] > 0 for r in rows),
        "losses": sum(r["delta_pp"] < 0 for r in rows),
        "ties": sum(r["delta_pp"] == 0 for r in rows),
        "examples": examples,
    }
    atomic(folder / "examples.json", json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(method, len(rows), [(r["source"]["seed"], r["source"]["decision"]) for r in examples])
