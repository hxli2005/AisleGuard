"""Supplement only. Freeze every action before any single-point outcome is evaluated."""

import gzip
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import mean
from time import perf_counter

from .adapter import FIXED, Trial, cap
from .bench import ROOT, atomic, dump, load, sha
from .points import GROUPS, MODEL, MODES, PROMPT, SEEDS, point, request, schema
from .records import REPORT, paired, table

LIVE = ROOT / "model"
POINTS = ROOT / "points"


class Pending(Trial):
    """Ask the upstream policy to commit an action without stepping the snapshot."""

    def step(self, slot):
        return slot

    def step_heuristic(self, name):
        if name != "auction":
            raise ValueError("wrong base")


def numeric(seed, group, primary):
    from waremax_gym.evaluation import parse_rollout

    from .controller import Controller

    target = point(seed, group)
    if not target:
        return None
    env, obs, k, ctx = target
    results = {}
    for name in dict.fromkeys(["fixed4", "adaptive", primary]):
        trial = Pending(env, seed, k)
        if name == "fixed4":
            start = perf_counter()
            slot = parse_rollout(FIXED).act(trial, obs, k, seed)
            reason = "fixed4"
            elapsed = perf_counter() - start
        else:
            with Controller(name) as policy:
                policy.clock, policy.reserved = ctx["sim_time_s"], set(ctx["reserved"])
                start = perf_counter()
                slot, reason = policy.act(trial, obs)
                elapsed = perf_counter() - start
        if trial.calls and trial.base != ctx["default"]:
            raise ValueError("recommendation mismatch")
        results[name] = {
            "slot": slot,
            "branches": trial.spent,
            "seconds": elapsed,
            "status": "submitted",
            "reason": reason,
            "batches": trial.calls,
        }
    return {"seed": seed, "group": group, "decision": k, "context": ctx, "policies": results}


def prepare(primary):
    for seed in SEEDS:
        for group in GROUPS:
            path = POINTS / f"{seed}-{group}.json"
            if not path.exists():
                data = numeric(seed, group, primary)
                atomic(path, dump(data))
            data = load(path)
            if data and primary not in data["policies"]:
                raise ValueError("primary mismatch")


def verify_subject(root, mode, ctx):
    r = load(root / f"{mode}.json")
    history, spent, seconds, tokens = [], 0, 0, Counter()
    for link, h in zip(r["calls"], r["history"], strict=True):
        rec = load(root / f"call-{link}.json")
        state = request(ctx, history, cap(len(ctx["candidates"])) - spent, mode)
        prompt = PROMPT + "\n" + dump(state)
        key = sha(dump([MODEL, "medium", prompt, schema(len(ctx["candidates"]), history)]).encode())
        if (
            key != rec["input_sha"]
            or rec["input_sha"] != link
            or rec["status"] != "done"
            or rec["answer"] != h["action"]
            or rec["model"] != MODEL
            or rec["effort"] != "medium"
        ):
            raise ValueError("model receipt mismatch")
        seconds += rec["seconds"]
        tokens.update(rec["usage"])
        if "result" in h and h["action"]["action"] == "compare":
            a = h["action"]
            spent += (1 + len(a["slots"])) * a["samples"]
        history.append(h)
    if spent != r["branches"] or spent > cap(len(ctx["candidates"])):
        raise ValueError("model budget")
    return dict(r, seconds=seconds, tokens=dict(tokens))


def commitments(primary):
    jobs = []
    for seed in SEEDS:
        for group in GROUPS:
            name = f"{seed}-{group}"
            data = load(POINTS / (name + ".json"))
            root = LIVE / name
            if not data:
                if load(root / "missing.json") != {"seed": seed, "group": group}:
                    raise ValueError("selector disagreement")
                continue
            ctx = data["context"]
            subject = load(root / "point.json")
            if not all(subject[k] == data[k] for k in subject):
                raise ValueError("snapshots differ")
            if primary not in data["policies"]:
                raise ValueError("primary missing")
            for mode in MODES:
                data["policies"][mode] = verify_subject(root, mode, ctx)
            jobs.append(data)
    return jobs


def outcomes(data):
    from .replay import after

    seed, group = data["seed"], data["group"]
    path = POINTS / f"{seed}-{group}.truth.gz"
    key = sha(dump(data).encode())
    if path.exists():
        if load(path)["commitment"] != key:
            raise ValueError("changed actions")
        return
    env, _, k, ctx = point(seed, group)
    if k != data["decision"] or ctx != data["context"]:
        raise ValueError("snapshot drift")
    snap = env.snapshot()
    truth = [after(snap, None)] + [after(snap, i) for i in range(len(ctx["candidates"]))]
    if truth[0] != truth[1 + ctx["default"]]:
        raise ValueError("auction did not match predicted robot")
    if env.decision_context()["task_id"] != ctx["task_id"]:
        raise ValueError("mutated original")
    # Audit only submitted actions and their common control against native events.
    from .audit import check_events, events

    checks = {}
    actions = {None, *(r["slot"] for r in data["policies"].values())}
    for slot in sorted(actions, key=lambda v: -1 if v is None else v):
        index = 0 if slot is None else slot + 1
        log = events("Peak", seed, [None] * k + [slot])
        score = truth[index]
        if (log["completed"], log["late"], log["end"]) != (
            score["orders_completed"],
            score["orders_late"],
            score["sim_time_s"],
        ):
            raise ValueError("point/native mismatch")
        checks[str(index)] = check_events(log)
    if len({r["stream"] for r in checks.values()}) != 1:
        raise ValueError("orders changed")
    atomic(
        path,
        gzip.compress(dump({"commitment": key, "truth": truth, "events": checks}).encode(), mtime=0),
    )


def evaluate(primary, jobs=3):
    prepare(primary)
    data = commitments(primary)  # no outcomes until all matched submissions exist
    if jobs == 1:
        for cell in data:
            outcomes(cell)
    else:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            list(pool.map(outcomes, data))
    report(primary)


def by_shift(rows, field):
    groups = defaultdict(list)
    for row in rows:
        groups[row["seed"]].append(row[field])
    return mean(mean(v) for v in groups.values()) if groups else None


def report(primary):
    rows = []
    for data in commitments(primary):
        seed, group, ctx = data["seed"], data["group"], data["context"]
        record = load(POINTS / f"{seed}-{group}.truth.gz")
        if record["commitment"] != sha(dump(data).encode()):
            raise ValueError("unsealed decisions")
        truth = record["truth"]
        baseline = truth[0]["service_level"]
        best = max(q["service_level"] for q in truth)
        nearest = truth[1 + ctx["nearest"]]["service_level"]
        for policy, r in data["policies"].items():
            slot = r["slot"]
            completed = r["status"] == "submitted"
            outcome = truth[1 + slot] if completed and slot is not None else truth[0]
            delta = 100 * (outcome["service_level"] - baseline)
            checks = record["events"]
            key = str(1 + slot if completed and slot is not None else 0)
            clean_delta = 100 * (checks[key]["unique_service"] - checks["0"]["unique_service"])
            if not completed:
                kind = r["status"]
            elif slot is None:
                kind = "correct_keep" if baseline == best else "missed_gain"
            else:
                kind = "gain" if delta > 0 else "harm" if delta < 0 else "tie"
            rows.append(
                {
                    "group": group,
                    "seed": seed,
                    "decision": data["decision"],
                    "method": policy,
                    "status": r["status"],
                    "type": kind,
                    "chosen_slot": slot,
                    "robot": outcome["robot"],
                    "default_robot": truth[0]["robot"],
                    "default_level": baseline,
                    "nearest_level": nearest,
                    "keep_vs_nearest": int(completed and slot is None and baseline >= nearest),
                    "level": outcome["service_level"],
                    "best": best,
                    "delta_pp": delta,
                    "unique_delta_pp": clean_delta,
                    "matched_valid": int(
                        all(data["policies"][m]["status"] == "submitted" for m in MODES)
                    ),
                    "calls": len(r.get("calls", [])),
                    "seconds": r["seconds"],
                    "branches": r["branches"],
                    "input_tokens": r.get("tokens", {}).get("input_tokens", 0),
                    "output_tokens": r.get("tokens", {}).get("output_tokens", 0),
                }
            )
    table(REPORT / "points.csv", rows)
    result, contrasts = [], []
    for group in (*GROUPS, "pooled_by_seed"):
        levels = {}
        for policy in dict.fromkeys(r["method"] for r in rows):
            subset = [
                r for r in rows if r["method"] == policy and group in (r["group"], "pooled_by_seed")
            ]
            by_seed = defaultdict(list)
            for r in subset:
                by_seed[r["seed"]].append(r["delta_pp"] / 100)
            levels[policy] = {k: mean(v) for k, v in by_seed.items()}
            count = Counter(r["type"] for r in subset)
            stats = paired(levels[policy], {s: 0.0 for s in by_seed})
            result.append(
                dict(
                    group=group,
                    method=policy,
                    points=len(subset),
                    **stats,
                    **{
                        k: count[k]
                        for k in (
                            "correct_keep",
                            "missed_gain",
                            "gain",
                            "harm",
                            "tie",
                            "invalid",
                            "timeout",
                            "unresolved",
                        )
                    },
                    not_submitted=sum(r["status"] != "submitted" for r in subset),
                    nearest_keep=sum(r["keep_vs_nearest"] for r in subset),
                    unresolved_rate=sum(r["status"] != "submitted" for r in subset) / len(subset),
                    valid_mean_pp=by_shift(
                        [r for r in subset if r["status"] == "submitted"], "delta_pp"
                    ),
                    matched_valid_points=sum(r["matched_valid"] for r in subset),
                    matched_valid_pp=by_shift([r for r in subset if r["matched_valid"]], "delta_pp"),
                    unique_mean_pp=by_shift(subset, "unique_delta_pp"),
                    calls=sum(r["calls"] for r in subset),
                    seconds=sum(r["seconds"] for r in subset),
                    avg_branches=mean(r["branches"] for r in subset),
                    input_tokens=sum(r["input_tokens"] for r in subset),
                    output_tokens=sum(r["output_tokens"] for r in subset),
                )
            )
        for against in dict.fromkeys(["history", "fixed4", "adaptive", primary]):
            effect = paired(levels["summary"], levels[against])
            contrasts.append(dict(group=group, method="summary", reference=against, **effect))
    table(REPORT / "point-contrasts.csv", contrasts)
    table(REPORT / "point-summary.csv", result)
