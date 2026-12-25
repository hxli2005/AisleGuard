"""Post-isolation study protocol. The current CLI has no certified blind mode.

This controller is callable only behind the transport capability check. There is
deliberately no command-line or environment override for that check.
"""

from collections import defaultdict
from .storage import atomic, load, fingerprint
from .dataset import generate
from .evaluation import summary
from .stats import effect
from .domain import digest

PRIMARY = ("B0", "B1", "B4", "C", "E")
OTHERS = ("B2", "A", "B", "D")
TRACKS = ("natural", "structured")


def code_version():
    return fingerprint(
        [
            "aisle/" + m + ".py"
            for m in (
                "runner",
                "budget",
                "agent",
                "autopilot",
                "model_study",
                "external_agent",
                "diva",
                "faraday",
                "diva_policy",
            )
        ]
    )


def groups_for(split):
    result = defaultdict(list)
    for task in generate(split):
        result[task["parent"]].append(task)
    return result


def rank(rows):
    stats = summary(rows)
    return stats["failed"], stats["loss"], stats["fee"]


def challenge(root):
    """One prespecified challenger, selected using only development records."""
    wins = defaultdict(int)
    for p in root.glob("contrast-*.json"):
        data = load(p)
        if data["parent"]["stage"] == "dev" and data["keep"]:
            wins[data["depth"]] += 1
    return max(sorted(wins), key=wins.get) if wins else 2


def matrix(queue, split, worker, depths, notify):
    if queue.isolation != "verified":
        queue.halt("environment_blocked")
    aggregate = defaultdict(list)
    for parent, tasks in groups_for(split).items():
        for track in TRACKS:
            for name, depth in depths.items():
                if queue.stop.exists():
                    queue.halt(queue.stop.read_text().strip())
                method = name.split("-")[0]
                meta = dict(
                    stage=split,
                    parent=parent,
                    track=track,
                    method=method,
                    rep=0,
                    protocol=digest(load("research/freeze.json")),
                    source=code_version(),
                )
                rows = worker(queue, meta, tasks, depth)
                if [r["id"] for r in rows] != [t["id"] for t in tasks]:
                    queue.halt("environment_blocked")
                aggregate[track, name].extend(rows)
                notify(dict(stage=split, method=name, track=track), len(rows))
    return aggregate


def confirm(queue, worker, notify):
    if queue.isolation != "verified":
        queue.halt("environment_blocked")
    validation_path = queue.root / "validation-lock.json"
    selection = load(validation_path)
    if not selection:
        candidate = challenge(queue.root)
        methods = dict.fromkeys(PRIMARY + OTHERS, 2)
        if candidate != 2:
            methods["E-alt"] = candidate
        data = matrix(queue, "validation", worker, methods, notify)
        best = min(["B0", "B1", "B4", "B2"], key=lambda m: rank(data["natural", m]))
        chosen = min(
            (k for k in methods if k.startswith("E")), key=lambda m: rank(data["natural", m])
        )
        selection = dict(
            comparator=best,
            primary="E",
            chosen=chosen,
            depth=methods[chosen],
            version=code_version(),
            validation={m: summary(data["natural", m]) for m in methods},
        )
        atomic(validation_path, selection)
    if selection["version"] != code_version():
        queue.halt("environment_blocked")
    methods = dict.fromkeys(PRIMARY + OTHERS, 2)
    if selection["depth"] != 2:
        methods["E-alt"] = selection["depth"]
    for split in ("frozen_test", "ood"):
        result = matrix(queue, split, worker, methods, notify)
        report = {}
        for track in TRACKS:
            report[track] = dict(
                metrics={m: summary(result[track, m]) for m in methods},
                primary=effect(result[track, "E"], result[track, "B1"]),
                selected=effect(
                    result[track, selection["chosen"]], result[track, selection["comparator"]]
                ),
            )
        atomic(queue.root / (split + "-metrics.json"), report)
    return selection


def external(queue):
    if queue.isolation != "verified":
        queue.halt("environment_blocked")
    from . import diva, faraday
    from .external_agent import DivaCLI, FaradayCLI

    for method in ("B1", "DIVA-DP", "E"):
        result = queue.root / f"diva-test-{method}.json"
        if not result.exists():
            diva.run("test", policy=DivaCLI(queue, method))
    for method in ("B1", "E"):
        if not (queue.root / f"faraday-{method}.json").exists():
            faraday.run(policy=FaradayCLI(queue, method))
