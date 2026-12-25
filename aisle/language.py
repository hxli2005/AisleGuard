"""A controlled bilingual dispatch grammar. No inference of facts from absence."""

from copy import deepcopy
import re

POS = ("必须具备", "不得不满足", "requires", "不可缺少")
NEG = ("不得具备", "必须排除", "forbids", "须排除")
YES = ("已确认", "并非未通过", "confirmed", "准予")
NO = ("已否决", "撤回原许可", "denied", "不予")
SOURCES = {"WMS": 3, "WCS": 3, "QA": 4, "调度": 3, "主管": 3, "交班": 1}


def resolve(messages, scope):
    """An advisory note cannot override authorized scope. Later corrections win among peers."""
    chosen = {}
    for m in messages:
        if m["scope"] != scope or m["source"] not in SOURCES:
            continue
        if m["kind"] not in ("order", "approval", "correction") or SOURCES[m["source"]] < 3:
            continue
        if m["key"] == "quality" and m["source"] != "QA":
            continue
        rank = (SOURCES[m["source"]], m["as_of"])
        if m["key"] not in chosen or rank >= chosen[m["key"]][0]:
            chosen[m["key"]] = (rank, m["value"])
    return {k: v[1] for k, v in chosen.items()}


def present(c, s, track):
    if track == "structured":
        return dict(contract=c, state=s)
    # Tool declarations (scope, prices, timestamps) stay machine-readable on both tracks.
    contract, state = deepcopy((c, s))
    i = contract.pop("style")
    lines = [
        f"出库单 {c['sku']}。{contract.pop('memo')}。优先缩短工时，质量授权为硬条件。",
        f"调度更正：截止 t={contract.pop('deadline')}，含端点。",
    ]
    for a, p in contract["plans"].items():
        needs = p.pop("needs")
        req = "，".join((POS if v else NEG)[i] + " " + k for k, v in needs.items())
        lines.append(
            f"主管指令 {a} / {p['label']}，耗时 {p.pop('duration')} 分，费用 {p.pop('cost')}。"
            + (req or "本方案豁免上述前提")
            + "。"
        )
    for e in state["evidence"]:
        lines.append(
            f"{e['source']} 回执 {e['id']}，{e['key']} {(YES if e.pop('value') else NO)[i]}。"
        )
    contract["known"] = list(contract["known"])
    return dict(brief="\n".join(lines), contract=contract, state=state)


def interpret(view):
    view = deepcopy(view)
    c, s = view["contract"], view["state"]
    lines = view.pop("brief").splitlines()
    c["deadline"] = int(re.fullmatch(r"调度更正：截止 t=(\d+)，含端点。", lines[1])[1])
    for line in lines[2:]:
        if line.startswith("主管指令"):
            a, minutes, price, req = re.fullmatch(
                r"主管指令 (\w+) / [^，]+，耗时 (\d+) 分，费用 (\d+)。(.*)。", line
            ).groups()
            needs = {}
            if req != "本方案豁免上述前提":
                for clause in req.split("，"):
                    term, k = clause.split(" ")
                    if term not in POS + NEG or k not in c["fields"]:
                        raise ValueError("unrecognized clause")
                    needs[k] = term in POS
            c["plans"][a].update(duration=int(minutes), cost=int(price), needs=needs)
        else:
            source, eid, key, term = re.fullmatch(r"(\S+) 回执 (E\d+)，(\w+) (.+)。", line).groups()
            e = next(r for r in s["evidence"] if r["id"] == eid)
            if (
                source != e["source"]
                or source not in SOURCES
                or e["key"] != key
                or term not in YES + NO
            ):
                raise ValueError("unrecognized evidence")
            e["value"] = term in YES
    c["known"] = {k: next(e["value"] for e in s["evidence"] if e["key"] == k) for k in c["known"]}
    return view
