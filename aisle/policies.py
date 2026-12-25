"""One decision from a serialized observation. No file or evaluator imports."""

import json
from .domain import latest, queries, adjustment
from .planning import choose
from .tools import request

RULES = {
    "fallback": (0, False),
    "greedy": (1, False),
    "static1": (1, True),
    "B3": (2, True),
    "adaptive": (2, False),
    "dynamic2": (2, False),
    "B0": (None, False),
    "all": (None, False),
}


def explain(c, s, a):
    if a in c["fields"]:
        f = c["fields"][a]
        remain = c["deadline"] - s["t"] - f["delay"]
        affected = "、".join(p["label"] for p in c["plans"].values() if a in p["needs"])
        return f"核实{f['label']}，结果会影响{affected or '无关项'}。返回时还剩 {remain} 分钟。"
    if a in c["plans"]:
        p = c["plans"][a]
        left = c["deadline"] - s["t"]
        return f"已满足所需条件。用时 {p['duration']} 分钟，完成后余 {left - p['duration']} 分钟。"
    if a == "escalate":
        d = adjustment(c, s)
        impossible = all(s["t"] + p["duration"] > c["deadline"] for p in c["plans"].values())
        return ("已证实时限不可行。" if impossible else "目前无法证明可按期执行。") + (
            f"建议延后 {d} 分钟，等待主管批准。" if d else "请求主管核实资源和授权。"
        )
    return "等待公开的状态更新窗口。"


def rule(raw, method="B0"):
    view = json.loads(raw)
    if "brief" in view:
        from .language import interpret

        view = interpret(view)
    c, s = view["contract"], view["state"]
    depth, static = RULES[method]
    if method == "adaptive":
        # Spend deeper search only when one affordable option has more open predicates.
        open_width = max(
            (
                sum(k not in latest(s) for k in p["needs"])
                for p in c["plans"].values()
                if p["duration"] + s["t"] <= c["deadline"]
            ),
            default=0,
        )
        depth = max(depth, min(open_width, s["steps"] - 1))
    a = None
    if method == "all" and queries(c, s):
        a = sorted(queries(c, s))[0]
    if a is None:
        a = choose(c, s, depth, static)
    if a is None:
        raise ValueError("no safe completion")
    return request(c, s, a, explain(c, s, a))
