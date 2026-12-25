"""Official benchmark wrapper. The policy sees neither the runner nor scoring contracts."""

import json, sys
from statistics import mean
from .domain import dump, digest
from .storage import atomic
from .upstream import verify, FAR, SOURCES
from .industrial import dispatch

FAMILIES = ("warehouse_wave", "inventory_mismatch", "rush_order", "transportation_disruption")


def public(value):
    if isinstance(value, list):
        return [public(v) for v in value]
    if isinstance(value, dict):
        return {
            k: public(v)
            for k, v in value.items()
            if k
            not in ("scoring_contract", "seed", "state_hash", "criteria", "controlled_solution")
        }
    return value


class Adapter:
    name = "AisleGuard-public-rules"

    def __init__(self, policy=dispatch):
        self.policy = policy

    def run(self, task, tools):
        info = task.public_dict()
        view = {
            k: info[k]
            for k in (
                "family",
                "prompt",
                "max_tool_calls",
                "horizon_minutes",
                "controlled_plan_actions",
                "required_notification_roles",
            )
        }
        allowed = {tool["name"] for tool in tools.tools}

        def send(name, **params):
            if name not in allowed:
                raise ValueError("unknown tool")
            result = json.loads(dump(public(tools.call(name, **params))))
            if not result.get("ok"):
                raise ValueError("failed " + name)
            return result

        if getattr(self.policy, "requires_tool_schemas", False):
            view["tools"] = public(tools.tools)
        return self.policy(json.loads(dump(view)), send)


def diagnostics(trace):
    reads = post = changed = unchanged = 0
    seen = {}
    waited = False
    for rec in trace:
        if rec.tool == "wait" and rec.result.get("applied_events"):
            waited = True
        if rec.tool.startswith(("get_", "query_", "list_")):
            reads += 1
            k = digest([rec.tool, rec.arguments])
            current = digest({k: v for k, v in public(rec.result).items() if k != "clock_minute"})
            if waited and k in seen:
                post += 1
                changed += int(seen[k] != current)
                unchanged += int(seen[k] == current)
            seen[k] = current
    return dict(reads=reads, after_event_repeat=post, changed=changed, unchanged=unchanged)


def run(policy=None):
    root = verify(FAR)
    sys.path.insert(0, str(root / "src"))
    from faraday_industrial_benchmark.models import load_tasks
    from faraday_industrial_benchmark.runner import BenchmarkRunner

    tasks = [t for t in load_tasks(root / "data/public/tasks.json") if t.family in FAMILIES]
    assert len(tasks) == 8
    records = []
    for t in tasks:
        adapter = Adapter(policy) if policy else Adapter()
        if policy:
            adapter.name = "AisleGuard-adapted-" + policy.method
        out = BenchmarkRunner().run_task(t, adapter)
        if policy and policy.halted:
            raise policy.halted
        s = out.score
        trace = [
            dict(
                tool=r.tool,
                minute=r.minute,
                args_hash=digest(r.arguments),
                result_hash=digest(public(r.result)),
                ok=r.result["ok"],
            )
            for r in out.trace
        ]
        records.append(
            dict(
                task=t.id,
                family=t.family,
                score=s.score,
                strict=s.strict_success,
                critical=s.critical_failure,
                calls=s.tool_calls,
                elapsed=s.elapsed_minutes,
                dimensions=s.dimensions,
                diagnostics=diagnostics(out.trace),
                trace=trace,
            )
        )
        print(
            t.id,
            s.score,
            s.strict_success,
            s.tool_calls,
            s.elapsed_minutes,
            trace[-2]["tool"] if len(trace) > 1 else "-",
        )
    report = dict(
        commit=SOURCES[FAR]["commit"],
        version="0.8.0",
        method=adapter.name,
        n=len(records),
        strict=sum(r["strict"] for r in records),
        critical=sum(r["critical"] for r in records),
        score=mean(r["score"] for r in records),
        records=records,
    )
    atomic(
        "runs/public/faraday.json"
        if policy is None
        else policy.queue.root / ("faraday-" + policy.method + ".json"),
        report,
    )
    return report


if __name__ == "__main__":
    run()
