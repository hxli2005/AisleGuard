"""Selection uses observations alone. The evaluator lives in a different module."""

from .adapter import environment, public, step

SEEDS = range(3000, 3020)
GROUPS = ("first", "stress")
MODES = ("history", "summary")
MODEL = "gpt-6.3-astra"
LIMIT = 5


def point(seed, group):
    if seed not in SEEDS or group not in GROUPS:
        raise ValueError("supplement only")
    env = environment("Peak")
    obs, _ = env.reset(seed=seed)
    previous, reserved = None, set()
    k = 0
    while True:
        ctx = public(env, obs)
        if (
            previous is None
            or ctx["sim_time_s"] != previous["sim_time_s"]
            or ctx["task_id"] <= previous["task_id"]
        ):
            reserved.clear()
        cars = ctx["candidates"]
        fast = min(cars, key=lambda c: c["est_travel_s"])
        near = min(cars, key=lambda c: (c["distance_m"], c["est_travel_s"] if group == "stress" else 0))
        if group == "first":
            qualifies = fast != near
        else:
            qualifies = (
                ctx["sim_time_s"] >= 240
                and near["distance_m"] < fast["distance_m"]
                and near["est_travel_s"] > fast["est_travel_s"]
                and fast["est_travel_s"] < 5
                and reserved.isdisjoint([near["robot_id"], fast["robot_id"]])
            )
        if qualifies:
            # Even with no remaining work, a busy car has a five-second penalty.
            if fast["est_travel_s"] >= 5:
                raise ValueError("default cannot be inferred")
            ctx.update(default=fast["slot"], nearest=near["slot"], reserved=sorted(reserved))
            return env, obs, k, ctx
        previous = ctx
        obs, _, done, _, info = step(env, None)
        if done:
            return None
        if info["prev_choice"] is not None:
            reserved.add(info["prev_choice"])
        k += 1


PROMPT = """你是高峰仓库当前一项拣货任务的唯一派单员。这是数据实验。不要调用任何外部工具、文件、代码、网络或其他代理。
只按给出的现场决定下一步。目标是班末按时订单数除以已完成及逾期未完订单总数。订单全部任务做完才算完成。
剩余班次按 auction 执行。一项决定会改变车、工位、排队，最近或最快未必带来最佳全局结果。
只能提一个 JSON 动作。read 查看 slots 指定车和开放订单的可见细节。compare 在同样的重采样未来中比较指定的 1 至 8 个不同槽位和委托，前瞻最多 300 秒，samples 选 1、2、4 或 8，消耗 (车数+1) × samples，不得超预算。结果是有噪声的均值。
keep 保持默认，slots=[]。override 改派一台非默认车，slots=[槽位]。不要混淆机器人编号和槽位。同轮已经选过的车仍可见，再选往往失效。
除 compare 外 samples=0（表示不调用模拟）。在动作次数用完前提交。evidence 必须非空，只能引用当前资料编号 P 或之前的结果编号 E1、E2 等。
reason 用一句简短中文给出可展示的依据或待解分歧，最多 100 字。不要给出推理过程。"""


def request(ctx, history, remaining, mode):
    if mode not in MODES:
        raise ValueError(mode)
    fields = (
        "sim_time_s",
        "task_id",
        "order_id",
        "due_s",
        "quantity",
        "pickup_node",
        "station",
        "station_queue",
        "pending_tasks",
        "default",
        "nearest",
        "reserved",
    )
    view = {k: ctx[k] for k in fields}
    view["order"] = next((o for o in ctx["open_orders"] if o["order_id"] == ctx["order_id"]), None)
    view["columns"] = [
        "slot",
        "robot_id",
        "node",
        "distance_m",
        "speed_mps",
        "est_travel_s",
        "queue_len",
    ]
    view["cars"] = [[round(c[k], 4) for k in view["columns"]] for c in ctx["candidates"]]
    state = {"P": view, "branches_left": remaining, "actions_left": LIMIT - len(history)}
    if mode == "history":
        return dict(state, history=history)
    compact = []
    for item in history:
        answer = item["result"]
        if "scores" in answer:
            answer = {
                "samples": item["action"]["samples"],
                "default": answer["default"],
                "delta": [
                    (s, v - answer["default"]) for s, v in zip(item["action"]["slots"], answer["scores"])
                ],
            }
        compact.append({"id": item["id"], "result": answer})
    return dict(state, evidence=compact, unresolved=history[-1]["action"]["reason"] if history else None)


def schema(n, history):
    fields = {
        "action": {"type": "string", "enum": ["read", "compare", "keep", "override"]},
        "slots": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": n - 1}},
        "samples": {"type": "integer", "enum": [0, 1, 2, 4, 8]},
        "evidence": {
            "type": "array",
            "items": {"type": "string", "enum": ["P"] + [h["id"] for h in history]},
        },
        "reason": {"type": "string"},
    }
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def execute(action, ctx, history, trial):
    """Validate permissions and cost. No ranking or suggested substitute on errors."""
    cars = ctx["candidates"]
    if not isinstance(action, dict) or set(action) != set(schema(len(cars), history)["properties"]):
        raise ValueError("shape")
    kind, slots, n = action["action"], action["slots"], action["samples"]
    ids = ["P"] + [h["id"] for h in history]
    refs = action["evidence"]
    if (
        not isinstance(action["reason"], str)
        or not 0 < len(action["reason"].strip()) <= 100
        or not isinstance(refs, list)
        or not refs
        or not all(x in ids for x in refs)
        or type(n) is not int
        or not isinstance(slots, list)
        or any(type(i) is not int or not 0 <= i < len(cars) for i in slots)
        or len(set(slots)) != len(slots)
        or len(slots) > 8
        or (kind != "compare" and n != 0)
    ):
        raise ValueError("arguments")
    if kind == "keep" and not slots:
        return True, None
    if kind == "override" and len(slots) == 1 and slots[0] != ctx["default"]:
        return True, slots[0]
    if kind == "read" and slots:
        return False, {"cars": [cars[s] for s in slots], "open_orders": ctx["open_orders"]}
    if kind == "compare" and slots and n in (1, 2, 4, 8):
        scores, default, base = trial.compare(slots, n)
        if base != ctx["default"]:
            raise RuntimeError("unexpected auction recommendation")
        return False, {"scores": scores, "default": default}
    raise ValueError("action")
