"""Exploratory sensitivity check. Fix the denominator to the orders due by 720s."""

from .audit import check_events, events, order_book
from .bench import BASELINES, ROOT, TEST, load, receipt
from .records import REPORT, SCENARIOS, paired, table
from .study import verify_lock


def cohort(primary):
    checks = {
        (r["scene"], r["method"], r["seed"]): r
        for r in load(ROOT / "events.json.gz")
        if r["split"] == "test"
    }
    for scene in SCENARIOS:
        for seed in TEST:
            denom = None
            for method in (*BASELINES, primary):
                cell = load(receipt("test", method, scene, seed))
                trace = cell["trace"]
                log = events(
                    scene,
                    seed,
                    [t[1] for t in trace],
                    "nearest_robot" if method == "nearest_robot" else "auction",
                )
                audit = check_events(log, trace)
                if not audit.items() <= checks[scene, method, seed].items():
                    raise ValueError("different native events")
                book = order_book(log)
                due = [i for i, o in book.items() if o["due"] <= 720]
                if denom is not None and due != denom:
                    raise ValueError("exogenous order set mismatch")
                denom = due
                # The numerator also excludes any early completions of later-due orders.
                on = [i for i in due if book[i]["status"] == "on_time"]
                yield {
                    "scene": scene,
                    "method": method,
                    "seed": seed,
                    "stream": audit["stream"],
                    "due": len(due),
                    "on_time": len(on),
                    "fraction": len(on) / len(due),
                    "due_ids": " ".join(map(str, due)),
                    "on_ids": " ".join(map(str, on)),
                }


def analyze(rows, primary):
    effects = []
    for scene in SCENARIOS:
        by_method = {}
        seen = {}
        for m in (*BASELINES, primary):
            values = {}
            for r in rows:
                if (r["scene"], r["method"]) != (scene, m):
                    continue
                seed = int(r["seed"])
                ids = r["due_ids"].split()
                on = r["on_ids"].split()
                if (
                    int(r["due"]) != len(set(ids))
                    or int(r["on_time"]) != len(set(on))
                    or not set(on) <= set(ids)
                    or (ids, r["stream"]) != seen.setdefault(seed, (ids, r["stream"]))
                    or seed in values
                ):
                    raise ValueError("cohort mismatch")
                values[seed] = len(on) / len(ids)
                if float(r["fraction"]) != values[seed]:
                    raise ValueError("cohort arithmetic")
            if sorted(values) != list(TEST):
                raise ValueError("missing paired cohorts")
            by_method[m] = values
        for other in BASELINES:
            a, b = by_method[primary], by_method[other]
            effects.append(
                dict(
                    scene=scene,
                    primary=primary,
                    reference=other,
                    primary_pct=100 * sum(a.values()) / len(a),
                    other_pct=100 * sum(b.values()) / len(b),
                    **paired(a, b),
                )
            )
    return effects


if __name__ == "__main__":
    method = verify_lock()
    data = list(cohort(method))
    table(REPORT / "due-orders.csv", data)
    table(REPORT / "due-effects.csv", analyze(data, method))
