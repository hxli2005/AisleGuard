"""Read back traces and check the delivery without regenerating model outputs."""

import argparse, csv, hashlib, re
from pathlib import Path
from .evaluation import replay
from .dataset import generate
from .storage import load, atomic
from .upstream import SOURCES, verify
from .warehouse import layouts, route


def example():
    for method in ("B3", "dynamic2"):
        task = next(t for t in generate("dev") if t["id"] == "cda07e1ba7cf7c27")
        row = next(r for r in load(f"runs/dev/{method}.json.gz") if r["id"] == task["id"])
        replay(task, row)
        print(method, "reference", row["value"], "excess", row["excess"])
        for path in row["paths"]:
            seq = []
            for key in path["steps"]:
                turn = row["history"][key]
                seq.append(f"t={turn['input']['state']['t']} {turn['proposal']['target']}")
            print(
                path["branch"],
                " → ".join(seq),
                path["terminal"],
                path["cost"],
                "-",
                path["base"],
                "=",
                path["loss"],
            )


def sprp():
    root = verify("SPRP-SS")
    with (root / "results/results_SPRP-SS.csv").open() as f:
        rows = list(csv.DictReader(f))
    data = []
    for i in (0, 1):
        layout = layouts(i + 1)
        assert (root / "instances" / layout["name"]).read_bytes() == Path(
            "data/sprp", layout["name"]
        ).read_bytes()
        (match,) = [
            v
            for v in rows
            if [
                v[k]
                for k in (
                    "unit demand",
                    "num aisles",
                    "num cells",
                    "num articles",
                    "alpha",
                    "random seed",
                    "num pick positions",
                )
            ]
            == ["true", "10", "30", "3", "2", str(i), str(len(layout["bins"]))]
        ]
        result = route(layout)
        distance = result["distance"]
        assert distance == float(match["GS MIP cost"]) == float(match["Netw MIP cost"])
        data.append(
            dict(
                name=layout["name"],
                distance=distance,
                reported=float(match["Netw MIP cost"]),
                gap=0,
                path=result["path"],
                picks=result["picks"],
            )
        )
    atomic("runs/public/sprp.json", data)
    print("Single block SPRP-SS benchmark distances:", [x["distance"] for x in data])


def rescore():
    """Rebuild local losses from saved actions, not from the aggregate table."""
    from .benchmark import read, TRACKS, SPLITS, RULES
    from .reference import Reference
    from .domain import charge
    from statistics import mean
    from collections import Counter
    import gzip

    count = 0
    with open("reports/metrics.csv") as f:
        table = {(r["split"], r["track"], r["method"]): r for r in csv.DictReader(f)}
    for split in SPLITS:
        tasks = generate(split)
        refs = {t["id"]: Reference(t["contract"]) for t in tasks}
        for track in TRACKS:
            for m in RULES:
                rows = read(split, track, m)
                for r, t in zip(rows, tasks):
                    ref = refs[r["id"]]
                    root = ref.root()
                    assert (r["value"], r["allowed"]) == (root["value"], root["actions"])
                    losses = []
                    c = t["contract"]
                    for i, path in enumerate(r["paths"]):
                        actions = [r["history"][k]["proposal"]["target"] for k in path["steps"]]
                        fees = sum(charge(c, a) for a in actions)
                        final = actions[-1]
                        terminal = (
                            c["escalation"] if final == "escalate" else c["plans"][final]["cost"]
                        )
                        loss = fees + terminal - ref.base[i]
                        assert (path["fee"], path["base"], path["loss"]) == (
                            fees,
                            ref.base[i],
                            loss,
                        )
                        losses.append(loss)
                    assert r["regret"] == max(losses)
                    assert r["excess"] == r["penalized"] == max(losses) - root["value"]
                    assert len(r["history"]) == r["counts"]["nodes"]
                    count += len(losses)
                saved = table[(split, track, m)]
                assert len(rows) == int(saved["n"])
                assert mean(r["excess"] for r in rows) == float(saved["excess"])
                assert mean(r["fee"] for r in rows) == float(saved["fee"])
                totals = Counter(p["terminal"] for r in rows for p in r["paths"])
                assert totals["completed"] == int(saved["completed_worlds"])
                assert totals["escalated"] == int(saved["escalated_worlds"])
    print(f"Recomputed {count} branch losses and 64 metric rows.")
    for file in Path("runs").rglob("*.json*"):
        if "live" in file.parts or not file.is_file():
            continue
        raw = gzip.decompress(file.read_bytes()) if file.suffix == ".gz" else file.read_bytes()
        if re.search(
            rb"(?i)bearer [a-z0-9._-]{12,}|sk-[a-z0-9_-]{16,}|/Users/|auth[.]json|BEGIN [A-Z ]*PRIVATE KEY",
            raw,
        ):
            raise ValueError("sensitive output in " + str(file))


def audit():
    rescore()
    for file, info in SOURCES["SPRP-SS"]["files"].items():
        if file.startswith("instances/") or file == "LICENSE":
            assert (
                hashlib.sha256(Path("data/sprp", Path(file).name).read_bytes()).hexdigest()
                == info["sha256"]
            )
    for i, r in enumerate(load("runs/public/sprp.json"), 1):
        assert route(layouts(i))["distance"] == r["reported"] == r["distance"]
    for depth in (0, 1, 2, 6):
        base = f"runs/public/diva-test-d{depth}"
        rows = load(base + ".json.gz")
        m = load(base + ".json")
        assert m["commit"] == SOURCES["diva"]["commit"] and len(rows) == 800
        assert abs(sum(r["regret100"] for r in rows) / len(rows) - m["total"]["regret100"]) < 1e-9
        assert all(
            r["invalid"] == 0 and len(set(r["requests"])) == len(r["response_digests"])
            for r in rows
        )
    for name, count in [("faraday-r1", 6), ("faraday-r2", 6), ("faraday", 8)]:
        report = load(f"runs/public/{name}.json")
        assert len(report["records"]) == report["n"] == 8 and report["strict"] == count
        assert sum(int(r["strict"]) for r in report["records"]) == count
        for r in report["records"]:
            names = [t["tool"] for t in r["trace"]]
            assert len(names) == r["calls"] and names[-1] == "finish"
            assert names.index("request_approval") < names.index("execute_action")
    for p in [
        Path("README.md"),
        Path("STATUS.md"),
        *Path("docs").glob("*.md"),
        Path("reports/latest.md"),
    ]:
        if not p.is_file():
            raise ValueError(str(p))
        for target in re.findall(r"\]\(([^)]+)\)", p.read_text()):
            if (
                not target.startswith(("https://", "http://", "#"))
                and not (p.parent / target.split("#")[0]).exists()
            ):
                raise ValueError(f"dead link {p} {target}")
    print(
        "Verified bundled public result digests, route costs, approval ordering and documentation links."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["replay", "sprp", "audit"])
    {"replay": example, "sprp": sprp, "audit": audit}[parser.parse_args().mode]()
