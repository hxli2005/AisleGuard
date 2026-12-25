"""Rebuild every story from business inputs; allow immutable event forks."""

from .domain import gold, field, plan, dump, digest
from .environment import initial, execute, inject
from .warehouse import layouts, route, minutes
from .policies import rule
from .gold import exhaustive, WORLDS
from .tools import request
from .evaluation import evaluate
import re

ORDER = "下午四点前完成本波订单，A08 到 A12 中需要封闭一条巷道维修，尽量缩短拣货距离，不能中断正在进行的补货任务。"


def maintenance(index, deadline, fee, order):
    m = re.fullmatch(
        r"下午四点前完成本波订单，A(0[89]|1[012]) 到 A(0[89]|1[012]) 中需要封闭一条巷道维修，尽量缩短拣货距离，不能中断正在进行的补货任务。?",
        order,
    )
    if not m or int(m[1]) > int(m[2]):
        raise ValueError("只支持示例句式，巷道范围为 A08 至 A12。")
    layout = layouts(index)
    routes = {}
    plans = {}
    fields = {
        "free": field("补货通道已释放", fee, source="WCS"),
        "memo": field("联系人在岗", fee, source="值班台"),
    }
    for i in range(int(m[1]), int(m[2]) + 1):
        k = f"A{i:02d}"
        r = route(layout, [i - 7])
        routes[k] = r
        if r:
            needs = {"free": True} if i in (8, 12) else {}
            plans[k] = plan("封闭 " + k, minutes(layout, r), int(r["distance"]), **needs) | dict(
                distance=r["distance"]
            )
    if not plans:
        raise ValueError("所选区间内均有必经货位。请扩大维修区间。")
    return (
        dict(
            title="维修封道",
            start=0,
            deadline=deadline,
            objective="regret",
            steps=4,
            budget=fee * 2,
            fields=fields,
            plans=plans,
            windows=[],
            waits=[],
            known={},
            escalation=180,
        ),
        layout,
        routes,
    )


def scenario(data):
    scene = data["scene"]
    t = int(data["deadline"])
    fee = int(data["fee"])
    if not 1 <= t <= 40 or not 0 <= fee <= 10:
        raise ValueError("参数超出范围")
    if scene == "gold":
        if (
            data["bits"] not in WORLDS
            or t < 8
            or data.get("objective", "regret") not in ("regret", "cost")
        ):
            raise ValueError("金标准需要至少 8 分钟")
        return (
            gold(t, fee, data.get("objective", "regret")),
            dict(zip("XY", [x == "1" for x in data["bits"]])),
            None,
            None,
        )
    if scene == "route":
        index = int(data.get("layout", 0))
        if index not in (0, 1, 2):
            raise ValueError("layout")
        c, l, r = maintenance(index, t, fee, data.get("order", ORDER))
        return c, dict(free=bool(data.get("free", False)), memo=False), l, r
    if scene not in ("change", "late"):
        raise ValueError("scene")
    c = gold(t, fee)
    c.update(
        title="最后时刻的变化" if scene == "change" else "无法承诺的截止时间",
        escalation=32,
        known=dict(permit=True, stock=True),
        steps=5,
        sku="CT-318",
        fields=dict(
            stock=field("主货位库存充足", fee),
            permit=field("质检放行", fee, source="QA"),
            ready=field("装卸口可用", fee, source="调度", approval=True),
        ),
        plans=dict(
            primary=plan("主货位直发", 6, 1, permit=True, stock=True, ready=True),
            alternate=plan("备用批次", 7, 7, permit=True),
            manual=plan("隔离批次人工兜底", 8, 12),
        ),
    )
    return c, dict(ready=True), None, None


def replay_story(data):
    if not isinstance(data, dict) or not isinstance(data.get("scene"), str):
        raise ValueError("场景格式错误")
    if not all(type(data.get(k)) is int for k in ("deadline", "fee")):
        raise ValueError("时限和费用使用整数")
    if "at" in data and (type(data["at"]) is not int or not 0 <= data["at"] < 8):
        raise ValueError("分支位置无效")
    c, w, layout, routes = scenario(data)
    scene = data["scene"]
    actions = data.get("actions", [])
    if type(actions) != list or len(actions) > 8:
        raise ValueError("actions")
    trace = []
    s = initial(c)
    event = data.get("event", "")
    if event and (scene != "change" or event not in ("note", "reserve", "revoke")):
        raise ValueError("event")
    method = data.get("method", "B0")
    if method not in ("B0", "B3", "greedy", "all", "fallback", "dynamic2"):
        raise ValueError("method")
    while True:
        if len(trace) == data.get("at", 1) and event and not s["terminal"]:
            c, s, w = inject(c, s, w, event)
        visible = dict(contract=c, state=s)
        a = None
        if not s["terminal"]:
            try:
                a = rule(dump(visible), method)
            except ValueError:
                a = None
                if len(actions) <= len(trace):
                    s["terminal"] = "unresolved"
            if len(actions) > len(trace):
                target = actions[len(trace)]
                if target not in c["plans"] and target not in c["fields"] and target != "escalate":
                    raise ValueError("手工动作无效")
                a = request(c, s, target, "操作员手动选择")
        row = dict(state=s, decision=a, input=visible)
        trace.append(row)
        if not a:
            break
        s = execute(c, s, a, w)
    result = dict(
        config=c, trace=trace, routes=routes, layout=layout, settings=data, run=digest(data)[:10]
    )
    if scene == "gold":
        result["reference"] = exhaustive(c["deadline"], c["fields"]["X"]["fee"], c["objective"])
        result["comparison"] = {
            str(t): exhaustive(t, c["fields"]["X"]["fee"], c["objective"]) for t in (9, 10)
        }
        cases = []
        for bits in WORLDS:
            x = initial(c)
            world = dict(zip("XY", [v == "1" for v in bits]))
            path = []
            while not x["terminal"]:
                try:
                    d = rule(dump(dict(contract=c, state=x)), method)
                except ValueError:
                    break
                path.append(d["target"])
                x = execute(c, x, d, world)
            loss = x["spent"] - (10 if c["objective"] == "regret" and bits != "11" else 0)
            cases.append(
                dict(
                    bits=bits,
                    path=path,
                    t=x["t"],
                    loss=loss if x["terminal"] == "completed" else None,
                )
            )
        result["cases"] = cases
    elif not event:
        task = dict(id="demo", parent="demo", factor=scene, contract=c)
        evaluation = evaluate(task, method)
        result["review"] = {
            k: evaluation[k] for k in ("value", "regret", "excess", "allowed", "worlds")
        }
    return result
