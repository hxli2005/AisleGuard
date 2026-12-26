"""Only development receipts participate in selection. Freeze once, then fail closed."""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from .adapter import FIXED, SCENARIOS, SHA
from .bench import BASELINES, DEV, HIGH, ROOT, SCRATCH, TEST, atomic, dump, receipt, sha
from .policy import MARGIN, METHODS
from .records import REPORT, RESEARCH, crosscheck, load, read, summary, table

LOCK = RESEARCH / "freeze.json"
SCREEN = (*HIGH, "reserve")
ELIGIBLE = tuple(m for m in METHODS if m not in SCREEN)
FULL = (*BASELINES, *ELIGIBLE)
SOURCES = [
    f"dispatch/{name}.py"
    for name in ("__init__", "__main__", "policy", "controller", "adapter", "bench", "study", "records")
]
SOURCES += [
    "requirements-dispatch.lock",
    "scripts/dispatch_setup.sh",
    "research/dispatch/protocol.md",
    "data/dispatch/baselines_v1.csv",
    "data/dispatch/dev-controls.csv",
]


def hashes(paths):
    return {str(p): sha(Path(p).read_bytes()) for p in paths}


def development():
    """Complete matrix; intentionally short screens cannot win."""
    for method in (*FULL, *SCREEN):
        seeds = DEV if method in FULL else DEV[:2]
        for scene in SCENARIOS:
            yield summary(read("dev", method, scene, seeds))


def select(rows):
    index = {(r["method"], r["scene"]): r for r in rows}
    line = index["fixed4", "Tight"]["level_pct"] - 1
    candidates = []
    for m in ELIGIBLE:
        peak, tight = index[m, "Peak"], index[m, "Tight"]
        if min(peak["n"], tight["n"]) != len(DEV):
            raise ValueError("incomplete development rows")
        candidates.append(
            {
                "method": m,
                "peak": peak["level_pct"],
                "tight": tight["level_pct"],
                "eligible": tight["level_pct"] >= line,
                "branches": peak["total_branches"] + tight["total_branches"],
            }
        )
    rank = sorted(
        candidates,
        key=lambda r: (not r["eligible"], -r["peak"], r["branches"], ELIGIBLE.index(r["method"])),
    )
    return rank


def inputs():
    return hashes(
        receipt("dev", m, sc, s)
        for m in (*FULL, *SCREEN)
        for sc in SCENARIOS
        for s in (DEV if m in FULL else DEV[:2])
    )


def cost_proof():
    """Require action-level identity, not just coincidentally equal KPIs."""
    rows = []
    for scene in SCENARIOS:
        for seed in DEV:
            reference, veto, reuse, merge = [
                load(receipt("dev", m, scene, seed)) for m in ("adaptive", "veto", "reuse", "merge")
            ]
            for x, y, z, w in zip(
                reference["trace"], veto["trace"], reuse["trace"], merge["trace"], strict=True
            ):
                unchanged = w[:3] == z[:3] and (z[3] == w[3] or (w[4] == 0 and w[-1] == "equivalent"))
                if not (unchanged and x[:4] == y[:4] == z[:4] and x[4] >= y[4] >= z[4] >= w[4]):
                    raise ValueError(f"cost-only ablation changed a decision: {scene} {seed}")
            rows.append(
                {
                    "scene": scene,
                    "seed": seed,
                    "identical_actions": len(reference["trace"]),
                    "adaptive": reference["row"]["branches"],
                    "veto": veto["row"]["branches"],
                    "reuse": reuse["row"]["branches"],
                    "merge": merge["row"]["branches"],
                }
            )
    return rows


def verify_lock():
    lock = load(LOCK)
    if (
        hashes(SOURCES) != lock["source"]
        or SHA != lock["upstream"]
        or lock["dev"] != list(DEV)
        or lock["public"] != list(TEST)
        or inputs() != lock["receipts"]
        or lock["primary"] != lock["rank"][0]["method"]
        or sha(dump({k: v for k, v in lock.items() if k != "digest"}).encode()) != lock["digest"]
    ):
        raise ValueError("freeze drift")
    return lock["primary"]


def upstream_check():
    import importlib.metadata

    import waremax_gym

    root = SCRATCH / "waremax"

    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

    if git("rev-parse", "HEAD") != SHA or git("status", "--porcelain"):
        raise ValueError("unexpected upstream checkout")
    for dep in Path("requirements-dispatch.lock").read_text().splitlines() + ["waremax-gym==0.3.0"]:
        package, version = dep.split("==")
        if importlib.metadata.version(package) != version:
            raise ValueError(f"dependency drift {package}")
    native_source = root / "crates/waremax-gym/python/waremax_gym"
    for p in native_source.glob("*.py"):
        if p.read_bytes() != Path(waremax_gym.__file__).with_name(p.name).read_bytes():
            raise ValueError(f"vendored package mismatch {p.name}")


def freeze():
    if LOCK.exists():
        print("Already frozen:", verify_lock())
        return
    if (ROOT / "test").exists():
        raise ValueError("benchmark results already exist")
    upstream_check()
    rows = list(development())
    rank = select(rows)
    table(REPORT / "savings.csv", cost_proof())
    checks = list(crosscheck("dev"))
    if any(r["discrepancies"] for r in checks):
        raise ValueError("inspect control discrepancy before freeze")
    table(REPORT / "dev-control-check.csv", checks)
    table(REPORT / "development.csv", rows)
    lock = {
        "utc": datetime.now(UTC).isoformat(),
        "upstream": SHA,
        "registered": SCENARIOS,
        "dev": list(DEV),
        "public": list(TEST),
        "primary": rank[0]["method"],
        "rank": rank,
        "source": hashes(SOURCES),
        "receipts": inputs(),
        "controls": list(BASELINES),
        "comparison": FIXED,
        "metric": "info.service_level",
        "selection": "Tight >= fixed4 minus 1 pp, then Peak mean, fewer branches across both scenes, simpler rule",
        "inference": "paired differences (pp), two-sided Student t 95%, df 29. Peak primary, Tight regression. Auction secondary.",
        "failure": "No stopping by score. Skip verified receipts. Missing/infrastructure only. Incomplete is not a result.",
        "parameters": {
            "base": "auction",
            "horizon_s": 300,
            "max_candidates": 8,
            "margin": MARGIN,
            "screen": 2,
            "review_limit": 8,
            "early": 2,
            "busy_surcharge": 5,
            "finish": "mean > margin and positive pairs strictly outnumber others",
            "budget": "4*(min(n,8)+1), zero if n<=1",
            "streams": "upstream key XOR (batch<<48)",
        },
    }
    lock["digest"] = sha(dump(lock).encode())
    atomic(LOCK, json.dumps(lock, ensure_ascii=False, indent=2) + "\n")
    print(verify_lock(), lock["digest"])
