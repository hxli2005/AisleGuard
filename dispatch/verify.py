"""Offline arithmetic and provenance checks, with optional independent native replay."""

import argparse
from collections import Counter

from . import judge, policy, publish, report
from .adapter import SCENARIOS, cap, environment, public, step, stream
from .audit import check_events, order_book, order_hash
from .bench import BASELINES, DEV, ROOT, SCRATCH, TEST, dump, load, receipt, sha
from .points import LIMIT, MODES, execute
from .records import REPORT, crosscheck, read
from .replay import select
from .study import upstream_check, verify_lock


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


class Playback:
    """Reissue an archived series of legal, positive-sample queries. No simulator."""

    def __init__(self, calls, seed, k, base, n):
        self.calls, self.seed, self.k, self.base = calls, seed, k, base
        self.spent, self.limit, self.i = 0, cap(n), 0

    def compare(self, slots, samples):
        batch = self.calls[self.i]
        ensure(
            samples > 0 and batch["samples"] == samples and slots == batch["slots"], "resampling request"
        )
        ensure(batch["stream"] == stream(self.seed, self.k, self.i), "stream id")
        self.spent += (1 + len(slots)) * samples
        ensure(self.spent <= self.limit, "budget")
        self.i += 1
        return batch["scores"], batch["default"], self.base

    def done(self, expected):
        ensure(self.i == len(self.calls) and self.spent == expected, "unaccounted work")


def subjects(primary):
    links = []
    cells = judge.commitments(primary)
    for cell in cells:
        ctx = cell["context"]
        for mode in MODES:
            r = cell["policies"][mode]
            links.extend(r["calls"])
            tool = Playback(
                r["batches"], cell["seed"], cell["decision"], ctx["default"], len(ctx["candidates"])
            )
            ensure(0 < len(r["history"]) <= LIMIT, "action limit")
            for i, h in enumerate(r["history"]):
                try:
                    final, value = execute(h["action"], ctx, r["history"][:i], tool)
                except ValueError as exc:
                    ensure(
                        h["error"] == str(exc) and r["status"] == "invalid" and r["slot"] is None,
                        "unrecorded rejection",
                    )
                    break
                if final:
                    ensure(
                        value == r["slot"] and r["status"] == "submitted" and i + 1 == len(r["history"]),
                        "model action",
                    )
                    break
                ensure(h["result"] == value and h["id"] == f"E{i + 1}", "observation drift")
            else:
                ensure(r["status"] == "unresolved", "incomplete study")
            tool.done(r["branches"])
        key = f"{cell['seed']}-{cell['group']}"
        archive = load(judge.POINTS / f"{key}.truth.gz")
        ensure(len(archive["truth"]) == len(ctx["candidates"]) + 1, "missing point branch")
        ensure(len({i["stream"] for i in archive["events"].values()}) == 1, "unequal exogenous orders")
    actual = [p.stem.removeprefix("call-") for p in judge.LIVE.glob("*/call-*.json")]
    ensure(Counter(actual) == Counter(links) and len(links) == 167, "unpaired or omitted CLI receipt")
    print(len(cells), "matched points,", len(links), "CLI actions and all evidence references verified")


def examples(primary):
    ex = load(ROOT / "replay/examples.json")
    forks = publish.rows("forks")
    all_ids = []
    for cell in read("dev", primary, "Peak", DEV):
        all_ids.extend((cell["row"]["seed"], i) for i, t in enumerate(cell["trace"]) if t[1] is not None)
    ensure(all_ids == [(int(r["seed"]), int(r["decision"])) for r in forks], "incomplete fork census")
    for f in forks:
        d = 100 * (int(f["on_b"]) / int(f["denominator_b"]) - int(f["on_a"]) / int(f["denominator_a"]))
        ensure(d == float(f["delta_pp"]), "branch arithmetic")
    deltas = [float(r["delta_pp"]) for r in forks]
    ensure(
        (len(forks), sum(d > 0 for d in deltas), sum(d < 0 for d in deltas), deltas.count(0))
        == (ex["n"], ex["wins"], ex["losses"], ex["ties"]),
        "fork summary",
    )
    typed = [
        dict(
            r,
            **{
                k: float(r[k]) if r[k] else None
                for k in ("delta_pp", "delta_on", "distance_a", "distance_b", "speed_a", "speed_b")
            },
        )
        for r in forks
    ]
    chosen = [(int(r["seed"]), int(r["decision"])) for r in select(typed)]
    ensure(
        chosen == [(e["source"]["seed"], e["source"]["decision"]) for e in ex["examples"]],
        "selection drift",
    )
    for e in ex["examples"]:
        r = e["source"]
        tool = Playback(
            e["batches"], r["seed"], r["decision"], e["default"], len(e["before"]["candidates"])
        )
        view = {
            "candidates": e["before"]["candidates"],
            "budget": e["budget"],
            "reserved": e["reserved"],
        }
        ensure(
            policy.decide(primary, view, tool.compare) == (e["choice"], r["reason"]),
            "displayed decision",
        )
        tool.done(r["branches"])
        stream_ids, books = [], []
        for side in ("keep", "change"):
            result = e[side]
            log = load(ROOT / "replay" / result["log"])
            stream_ids.append(order_hash(log))
            ensure(check_events(log) == result["audit"], "native audit")
            ensure(
                (log["completed"], log["late"]) == (result["orders_completed"], result["orders_late"]),
                "terminal counts",
            )
            books.append(order_book(log))
        ensure(stream_ids[0] == stream_ids[1], "orders differ")
        a, b = books
        ensure(
            e["saved"] == [i for i in a if a[i]["status"] != "on_time" and b[i]["status"] == "on_time"],
            "saved IDs",
        )
        ensure(
            e["hurt"] == [i for i in a if a[i]["status"] == "on_time" and b[i]["status"] != "on_time"],
            "hurt IDs",
        )
    print(len(forks), "single-decision forks, sample selection, order IDs and paired draws verified")


def native(primary):
    from math import isclose
    from statistics import stdev

    from scipy.stats import t
    from waremax_gym.stats import paired_test

    from .adapter import score
    from .audit import inspect_all
    from .records import paired, scores

    upstream_check()
    inspect_all()
    from .cohort import cohort
    from .records import table

    gold = REPORT / "due-orders.csv"
    fresh = SCRATCH / "due-check.csv"
    table(fresh, list(cohort(primary)))
    ensure(gold.read_bytes() == fresh.read_bytes(), "fixed denominator replay")
    total, rich = 0, 0
    for sc in SCENARIOS:
        cases = {m: read("test", m, sc, TEST) for m in (*BASELINES, primary)}
        for m in BASELINES:
            a, b = scores(cases[primary]), scores(cases[m])
            out = paired(a, b)
            upstream = paired_test(list(a.values()), list(b.values()))
            ci = t.ppf(0.975, 29) * stdev([a[s] - b[s] for s in TEST]) / (30**0.5)
            ensure(
                isclose(100 * ci, out["upper"] - out["diff"], abs_tol=1e-10)
                and isclose(100 * upstream["ci"], 100 * ci, abs_tol=1e-10),
                "CI drift",
            )
        for m, cells in cases.items():
            for cell in cells:
                seed = cell["row"]["seed"]
                file = receipt("test", m, sc, seed).name
                frozen = cell["evidence_sha"]
                evidence = None
                for folder in ("evidence", "replica-evidence"):
                    p = SCRATCH / folder / m / file
                    if p.exists():
                        raw = load(p)
                        ensure(sha(dump(raw).encode()) == frozen, "sample digest")
                        evidence = dict(raw)
                        break
                env = environment(sc, snapshots=False)
                obs, _ = env.reset(seed=seed)
                last, held = None, set()
                ret = 0.0
                for k, (n, slot, robot, base, cost, _, reason) in enumerate(cell["trace"]):
                    ensure(int(obs["action_mask"].sum()) == n, "mask drift")
                    if evidence is not None and m == primary:
                        ctx = public(env, obs)
                        if last is None or ctx["sim_time_s"] != last[0] or ctx["task_id"] <= last[1]:
                            held.clear()
                        last = ctx["sim_time_s"], ctx["task_id"]
                        tool = Playback(evidence.pop(k, []), seed, k, base, n)
                        view = {"candidates": ctx["candidates"], "budget": cap(n), "reserved": held}
                        ensure(
                            policy.decide(m, view, tool.compare) == (slot, reason), "policy action drift"
                        )
                        tool.done(cost)
                        rich += 1
                        if robot is not None:
                            held.add(robot)
                    if m == "nearest_robot":
                        obs, reward, done, _, info = env.step_heuristic(m)
                    else:
                        obs, reward, done, _, info = step(env, slot)
                    ensure(
                        info["prev_choice"] == robot and done == (k + 1 == len(cell["trace"])),
                        "action drift",
                    )
                    ret += reward
                    total += 1
                ensure(
                    score(info).items() <= cell["row"].items() and ret == cell["row"]["return_routed"],
                    "terminal replay",
                )
                if evidence is not None and m == primary:
                    ensure(not evidence, "extra draws")
    print(
        total, "public actions replayed in Gym, plus", rich, "controller checks from local sample logs"
    )


def verify(with_native=False):
    primary = verify_lock()
    ensure(
        not any(r["discrepancies"] for split in ("test", "dev") for r in crosscheck(split)),
        "upstream discrepancy: see control-check.csv",
    )
    ensure(len([*ROOT.glob("test/*/*.gz")]) == 240, "incomplete public grid")
    subjects(primary)
    examples(primary)
    if with_native:
        native(primary)
    files = sorted(REPORT.glob("*.csv")) + [REPORT / "results.md", REPORT / "demo.html"]
    prior = {p: sha(p.read_bytes()) for p in files}
    report.build()
    generated = publish.render(publish.build_data())
    ensure(generated == (REPORT / "demo.html").read_text(), "offline bundle differs")
    ensure(prior == {p: sha(p.read_bytes()) for p in files}, "report drift")
    print("Offline artefacts reproduced. No model calls or network needed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true")
    verify(parser.parse_args().native)
