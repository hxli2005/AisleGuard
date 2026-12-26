"""Run complete episodes. One resumable receipt per (split, method, scene, seed)."""

from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
import gzip
import hashlib
import json
import math
import os
import traceback

from .adapter import HEURISTICS, SCENARIOS, SHA, Trial, cap, environment, score, step

ROOT = Path("runs/dispatch")
SCRATCH = Path(".cache/dispatch")
DEV = tuple(range(2000, 2010))
TEST = tuple(range(1000, 1030))
BASELINES = (*HEURISTICS, "fixed4")
HIGH = ("fixed8", "fixed16")


def dump(data):
    return json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(",", ":"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(data.encode() if isinstance(data, str) else data)
    tmp.replace(path)


def load(path):
    if path.suffix == ".gz":
        return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_bytes())


def receipt(split, method, scene, seed):
    return ROOT / split / method / f"{scene}-{seed}.json.gz"


def pct(xs, p):
    return sorted(xs)[math.ceil(len(xs) * p / 100) - 1]


def episode(method, scene, seed, controller=None):
    from waremax_gym.evaluation import parse_rollout

    fixed = method in ("fixed4", *HIGH)
    samples = int(method[5:]) if fixed else 4
    ref = parse_rollout(f"rollout:auction:{samples}:300:8") if fixed else None
    env = environment(scene, snapshots=method not in HEURISTICS, v1=controller is not None)
    t0 = perf_counter()
    obs, _ = env.reset(seed=seed)
    trace, times = [], []
    done, reward = False, 0.
    while not done:
        k = len(trace)
        t = perf_counter()
        n = int(obs["action_mask"].sum())
        trial = Trial(env, seed, k, cap(n) * samples // 4)
        reason = method
        if ref:
            obs, r, done, cut, info = ref.act(trial, obs, k, seed)
        elif method in HEURISTICS:
            obs, r, done, cut, info = trial.step_heuristic(method)
        else:
            trial.slot, reason = controller.act(trial, obs)
            obs, r, done, cut, info = step(env, trial.slot)
        elapsed = round((perf_counter() - t) * 1_000_000)
        if cut or info["invalid_action"] or info["errored"]:
            raise RuntimeError("invalid step")
        if controller:
            controller.observe(info["prev_choice"])
        reward += r
        times.append(elapsed)
        trace.append([n, trial.slot, info["prev_choice"], trial.base, trial.spent, elapsed, reason])
    wall = perf_counter() - t0
    row = dict(scene=scene, method=method, seed=seed, decisions=len(trace),
               rollout_decisions=sum(t[4] > 0 for t in trace), wall_s=wall,
               return_routed=reward, branches=sum(t[4] for t in trace),
               budget=sum(cap(t[0]) for t in trace),
               overrides=sum(t[1] is not None for t in trace),
               p50_us=pct(times, 50), p95_us=pct(times, 95), **score(info))
    return dict(row=row, trace=trace)


def run_one(split, method, scene, seed, jobs):
    path = receipt(split, method, scene, seed)
    if path.exists():
        row = load(path)["row"]
        if (row["seed"], row["scene"], row["method"]) != (seed, scene, method):
            raise ValueError("wrong cached cell")
        return row, "cached"
    start = datetime.now(timezone.utc).isoformat()
    try:
        if method in (*BASELINES, *HIGH):
            out = episode(method, scene, seed)
        else:
            from .controller import Controller
            with Controller(method) as policy:
                out = episode(method, scene, seed, policy)
        out.update(start=start, jobs=jobs, upstream=SHA, split=split)
        atomic(path, gzip.compress(dump(out).encode(), mtime=0))
        return out["row"], "done"
    except BaseException:
        atomic(ROOT / "failures" / f"{split}-{scene}-{method}-{seed}-{os.getpid()}.txt",
               start + "\n" + traceback.format_exc())
        raise


def batch(split, methods, scenes, seeds, jobs):
    if split == "test":
        from .study import verify_lock
        if tuple(methods) != (*BASELINES, verify_lock()) or seeds != TEST or tuple(scenes) != tuple(SCENARIOS):
            raise ValueError("benchmark is indivisible")
    elif split != "dev" or not set(seeds) <= set(DEV):
        raise ValueError("wrong split")
    tasks = [(split, m, sc, s, jobs) for s in seeds for sc in scenes for m in methods]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(run_one, *task) for task in tasks]
        for f in as_completed(futures):
            r, status = f.result()
            if split == "test":
                print(status, r["method"], r["scene"], r["seed"], flush=True)
            else:
                print(status, r["method"], r["scene"], r["seed"],
                      f'{100*r["service_level"]:.3f}% {r["branches"]} branches {r["wall_s"]:.2f}s', flush=True)
