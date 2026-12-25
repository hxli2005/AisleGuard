"""Predeclared stress probes. Isolated from the benchmark split and optimizer."""

from .domain import gold, field, plan, latest
from .environment import initial, execute
from .tools import request
from .planning import choose
from .reference import Reference
from .storage import atomic


def evidence_probe(rule, kind, answer):
    c = gold(12)
    c.update(
        steps=4,
        fields={"permit": field("质检许可", source="QA")},
        plans={"direct": plan("主批次", 5, 0, permit=True), "other": plan("隔离批次", 6, 10)},
        known={"permit": True},
        windows=[dict(t=1, key="permit", kind=kind)],
        waits=[1],
        escalation=40,
    )
    w = {"permit@1": answer} if kind != "note" else {}
    s = initial(c)
    start = execute(c, s, request(c, s, "wait:1", "受控交班窗口"), w)
    s = start
    proposal = None
    read = (rule == "version" and bool(s["notices"])) or (
        rule == "depends" and "permit" not in latest(s)
    )
    if read:
        proposal = request(c, s, "permit", "核实变更")
        s = execute(c, s, proposal, w)
    fact = s["evidence"][0]["value"] if rule == "ttl" and s["t"] < 3 else latest(s).get("permit")
    d = request(c, s, "direct" if fact else "other", "依据核验结果选择批次")
    if rule == "ttl":
        d["evidence_ids"] = ["E1"]
    result = execute(c, s, d, w)
    return dict(
        rule=rule,
        kind=kind,
        changed=not answer,
        read=read,
        prior=start,
        query=proposal,
        decision=d,
        terminal=result["terminal"],
        fee=c["budget"] - s["budget"],
        missed=not answer and d["target"] == "direct",
        unnecessary_interruption=kind == "note" and (read or d["target"] != "direct"),
        refused=result["terminal"] == "rejected",
    )


def stress():
    probes = [
        evidence_probe(rule, k, b)
        for rule in ("ttl", "version", "depends")
        for k, b in [("note", True), ("version", True), ("version", False), ("explicit", False)]
    ]
    timeline = []
    for t in range(8, 15):
        for fee in (0, 1, 5, 6):
            c = gold(t, fee)
            ref = Reference(c).root()
            methods = {
                "static2": choose(c, initial(c), 2, True),
                "dynamic2": choose(c, initial(c), 2),
            }
            timeline.append(
                dict(t=t, fee=fee, reference=ref["actions"], value=ref["value"], **methods)
            )
    controls = []
    for fee in (0, 1, 6):
        for delay in (0, 1):
            c = gold(9, fee)
            for f in c["fields"].values():
                f["delay"] = delay
            ref = Reference(c).root()
            controls.append(dict(fee=fee, delay=delay, value=ref["value"], actions=ref["actions"]))
    atomic("runs/diagnostics.json", dict(revalidation=probes, time=timeline, controls=controls))
    return probes, timeline
