"""Rebuild tables from compact receipts, also in a Python-only checkout."""

import csv
from io import StringIO
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

from .adapter import FIXED, SCENARIOS, SHA, cap
from .bench import BASELINES, DEV, HIGH, TEST, atomic, load, pct, receipt

REPORT = Path("reports/dispatch")
RESEARCH = Path("research/dispatch")
DATA = Path("data/dispatch")
# Two-sided Student t quantiles, validated with waremax_gym.stats and SciPy.
T95 = {9: 2.2621571627982036, 17: 2.1098155778333174, 19: 2.0930240544083087, 29: 2.0452296421327016}


def table(path, rows):
    if not rows:
        raise ValueError("empty table")
    f = StringIO()
    out = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    atomic(path, f.getvalue())


def paired(a, b):
    if a.keys() != b.keys() or len(a) < 2:
        raise ValueError("missing pairs")
    d = [100 * (a[k] - b[k]) for k in sorted(a)]
    m = mean(d)
    half = T95[len(d) - 1] * stdev(d) / sqrt(len(d))
    return {
        "n": len(d),
        "diff": m,
        "lower": m - half,
        "upper": m + half,
        "wins": sum(x > 0 for x in d),
        "ties": d.count(0),
        "losses": sum(x < 0 for x in d),
    }


def validate(cell, split, method, scene, seed):
    row, trace = cell["row"], cell["trace"]
    allowed = DEV if split == "dev" else TEST
    if (cell["split"], cell["upstream"], row["scene"], row["method"], row["seed"]) != (
        split,
        SHA,
        scene,
        method,
        seed,
    ) or seed not in allowed:
        raise ValueError("identity mismatch")
    for n, slot, robot, base, spend, us, reason in trace:
        limit = cap(n) * (int(method[5:]) // 4 if method in HIGH else 1)
        if not (
            1 <= n <= 40
            and 0 <= spend <= limit
            and us >= 0
            and reason
            and (robot is None or 0 <= robot < 40)
            and (base is None or 0 <= base < n)
            and (slot is None or (n > 1 and 0 <= slot < n and slot != base))
        ):
            raise ValueError("action or compute bound")
        if method in (*HIGH, "fixed4") and spend != limit:
            raise ValueError("reference rollout count")
        if method in BASELINES[:2] and (slot is not None or spend != 0):
            raise ValueError("heuristic delegation")
    times = [r[5] for r in trace]
    on = row["orders_completed"] - row["orders_late"]
    denom = row["orders_completed"] + row["orders_open_overdue"]
    expected = {
        "on_time": on,
        "denominator": denom,
        "not_due": row["orders_open"] - row["orders_open_overdue"],
        "service_level": on / denom,
        "decisions": len(trace),
        "overrides": sum(r[1] is not None for r in trace),
        "branches": sum(r[4] for r in trace),
        "budget": sum(cap(r[0]) for r in trace),
        "rollout_decisions": sum(r[4] > 0 for r in trace),
        "p50_us": pct(times, 50),
        "p95_us": pct(times, 95),
    }
    if not expected.items() <= row.items() or row["wall_s"] <= 0:
        raise ValueError("receipt arithmetic")
    return row


def read(split, method, scene, seeds):
    cells = []
    for seed in seeds:
        cell = load(receipt(split, method, scene, seed))
        validate(cell, split, method, scene, seed)
        cells.append(cell)
    return cells


def scores(cells):
    return {c["row"]["seed"]: c["row"]["service_level"] for c in cells}


def summary(cells):
    rows = [c["row"] for c in cells]
    times = [t[5] for c in cells for t in c["trace"]]
    result = {
        "scene": rows[0]["scene"],
        "method": rows[0]["method"],
        "n": len(rows),
        "level_pct": 100 * mean(r["service_level"] for r in rows),
    }
    for k in (
        "on_time",
        "denominator",
        "orders_completed",
        "orders_late",
        "orders_open_overdue",
        "not_due",
        "throughput_per_hour",
        "p95_lateness_s",
        "decisions",
        "rollout_decisions",
        "branches",
        "budget",
        "overrides",
        "wall_s",
    ):
        result[k] = mean(r[k] for r in rows)
    return dict(
        result,
        override_pct=100 * result["overrides"] / result["decisions"],
        p50_ms=pct(times, 50) / 1e3,
        p95_ms=pct(times, 95) / 1e3,
        mean_ms=mean(times) / 1e3,
        total_branches=sum(r["branches"] for r in rows),
    )


def crosscheck(split):
    """Compare every deterministic column at the upstream export precision,
    plus full precision against integer counts, retaining the actual residual."""
    public = split == "test"
    name = "baselines_v1.csv" if public else "dev-controls.csv"
    seeds = TEST if public else DEV
    with (DATA / name).open(encoding="utf8", newline="") as f:
        upstream = list(csv.DictReader(f))
    for scene, scenario in SCENARIOS.items():
        dev_id = "big-mix-due1-r12" if scene == "Peak" else "big-mix-due1-r9"
        for method in BASELINES:
            label = FIXED if method == "fixed4" else method
            source = [
                r
                for r in upstream
                if r["policy"] == label
                and (r["scenario"] == scenario if public else r["candidate"] == dev_id)
            ]
            if sorted(int(r["seed"]) for r in source) != list(seeds):
                raise ValueError("reference seeds")
            for ref in sorted(source, key=lambda r: int(r["seed"])):
                seed = int(ref["seed"])
                if public and ref["env_id"] != f"Waremax/{scenario}-v1":
                    raise ValueError("wrong registered scenario")
                row = validate(load(receipt(split, method, scene, seed)), split, method, scene, seed)
                ours = dict(
                    row,
                    on_time_pct=100 * row["on_time_rate"],
                    service_level_pct=100 * row["service_level"],
                )
                missed = []
                for k, v in ref.items():
                    if k in ("candidate", "scenario", "policy", "env_id", "wall_s"):
                        continue
                    if round(ours[k], 6) != float(v):
                        missed.append(f"{k} {ours[k]} vs {v}")
                completed = int(ref["orders_completed"])
                level = (completed - int(ref["orders_late"])) / (
                    completed + int(ref["orders_open_overdue"])
                )
                if level != row["service_level"]:
                    missed.append("exact service level")
                yield {
                    "split": split,
                    "scene": scene,
                    "method": method,
                    "seed": seed,
                    "local": ours["service_level_pct"],
                    "published": ref["service_level_pct"],
                    "csv_residual_pp": ours["service_level_pct"] - float(ref["service_level_pct"]),
                    "exact_diff_pp": 100 * (row["service_level"] - level),
                    "local_wall_s": row["wall_s"],
                    "original_wall_s": ref["wall_s"],
                    "discrepancies": " | ".join(missed),
                }
