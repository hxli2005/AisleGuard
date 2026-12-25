"""Package real offline receipts as a self-contained, network-free teaching replay."""

from pathlib import Path
from .stories import replay_story
from .gold import WORLDS
from .domain import latest, dump
from .storage import atomic


def build():
    cases = {}
    for bits in WORLDS:
        runs = []
        for deadline, method in [(10, "B0"), (9, "B0"), (9, "B3")]:
            result = replay_story(
                dict(scene="gold", bits=bits, deadline=deadline, method=method, fee=1)
            )
            rows = []
            for frame in result["trace"]:
                s = frame["state"]
                d = frame["decision"]
                action = (d or {}).get("target")
                label = {"X": "查库存", "Y": "查工位", "manual": "人工兜底", "auto": "自动线"}.get(
                    action
                )
                facts = latest(s)
                rows.append(
                    dict(
                        t=s["t"],
                        spent=s["spent"],
                        end=s["terminal"],
                        action=label,
                        x={True: "足够", False: "不足"}.get(facts.get("X"), "未知"),
                        y={True: "可用", False: "不可用"}.get(facts.get("Y"), "未知"),
                    )
                )
            losses = [v["loss"] for v in result["cases"]]
            runs.append(
                dict(
                    deadline=deadline,
                    method="动态时钟" if method == "B0" else "静态两步",
                    description="B0 · 每条分支都推进时钟"
                    if method == "B0"
                    else "B3 · 推演时不推进时钟",
                    value=result["reference"]["value"],
                    worst=None if None in losses else max(losses),
                    rows=rows,
                )
            )
        cases[bits] = runs
    template = Path("app/replay.template.html").read_text()
    atomic("reports/replay.html", template.replace("__DATA__", dump(cases).replace("<", "\\u003c")))
    return cases
