"""Supervised exploratory queue. Model inputs never include the ledger or judge."""

import argparse, json, math, sys
from statistics import median
from .agent import build, extracted, FLAGS
from .benchmark import check_lock
from .dataset import generate
from .domain import dump, digest, gold
from .environment import initial, execute
from .evaluation import evaluate, summary
from .runner import Queue, Stop, invoke
from .storage import load, atomic, checkpoint, packed
from .model_study import code_version, confirm, external


class CodexCliPolicy:
    def __init__(self, queue, method, meta, depth=2):
        self.queue, self.method, self.meta, self.depth = queue, method, meta, depth
        self.history = {}

    def __call__(self, raw, chain):
        past = [self.history[k] for k in chain]
        prompt, spec = build(raw, self.method, past, self.depth)
        meta = self.meta | dict(
            history=digest([raw, chain]), depth=self.depth, flags=FLAGS[self.method]
        )
        answer = self.queue.ask(prompt, spec, meta)
        action = extracted(raw, answer) if self.method == "B4" else answer
        token = digest([self.method, meta["track"], meta["rep"], chain, raw])
        self.history[token] = dict(input=json.loads(raw), action=action)
        return action


def ledger(root):
    requests = [
        load(p) for p in root.glob("call-*.json") if load(p)["status"] != "cancelled_before_send"
    ]
    times = sorted(r["seconds"] for r in requests if "seconds" in r)
    usage = {}
    for key in ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_output_tokens"):
        vals = [r["usage"][key] for r in requests if key in r.get("usage", {})]
        usage[key] = dict(observed=len(vals), sum=sum(vals) if vals else None)
    return dict(
        process_attempts=len(requests),
        done=sum(r["status"] == "done" for r in requests),
        usage=usage,
        median_seconds=median(times) if times else None,
        p95_seconds=times[math.ceil(0.95 * len(times)) - 1] if times else None,
        provider_requests="unknown",
        credits_spent="unknown",
        paid_api_usd=0,
    )


def pilot(queue, meta):
    c = gold(meta["deadline"])
    s = initial(c)
    chain = []
    policy = CodexCliPolicy(queue, meta["method"], meta)
    frames = []
    while not s["terminal"]:
        raw = dump(dict(contract=c, state=s))
        try:
            answer = policy(raw, chain)
        except ValueError:
            s = dict(s, terminal="invalid")
            break
        chain.append(digest([policy.method, meta["track"], meta["rep"], chain, raw]))
        s = execute(c, s, answer, {"X": True, "Y": False})
        frames.append(
            dict(
                t=s["t"],
                cost=s["spent"],
                tool=answer["tool"],
                target=answer["target"],
                reason=answer["reason"],
                evidence=s["evidence"],
                terminal=s["terminal"],
            )
        )
        if queue.send is invoke:
            atomic(
                queue.root / f"pilot-{meta['deadline']}-{meta['method']}.json",
                dict(method=meta["method"], deadline=meta["deadline"], frames=frames),
            )
    return dict(
        observed=s,
        trace=policy.history,
        loss=s["spent"] - 10 if s["terminal"] == "completed" else None,
    )


def schedule(groups):
    for deadline in (10, 9):
        for method in ("B1", "E"):
            yield dict(stage="pilot", method=method, deadline=deadline, rep=0, track="structured")
    for group in groups:
        for method in ("B0", "B1", "B4", "C", "E", "B2", "A", "B", "D"):
            yield dict(stage="dev", parent=group, track="natural", method=method, rep=0)


def optimize(rows):
    stats = summary(rows)
    counts = stats["counts"]
    return (3, "early stopping") if counts.get("early") else (1, "test a shorter horizon")


def prefer(candidate, parent):
    x, y = summary(candidate), summary(parent)
    return (x["failed"], x["loss"], x["fee"]) < (y["failed"], y["loss"], y["fee"]) and all(
        a["safe"] or not b["safe"] for a, b in zip(candidate, parent)
    )


def run_job(q, meta, tasks, depth=2):
    job = digest([meta, depth, q.version])
    path = q.root / (job + ".json.gz")
    if path.exists():
        return load(path)
    if meta["stage"] == "pilot":
        result = pilot(q, meta)
    else:
        result = []
        for task in tasks:
            policy = (
                None
                if meta["method"] == "B0"
                else CodexCliPolicy(
                    q, meta["method"], meta | dict(input_hash=digest(task["contract"])), depth
                )
            )
            result.append(evaluate(task, meta["method"], meta["track"], policy=policy))
    packed(path, result)
    return result


def process(q, groups, notify=lambda *x: None):
    """No call-count cap. Groups and the research stopping rule define the workload."""
    code = code_version()
    for item in schedule(groups):
        if q.stop.exists():
            raise Stop(q.stop.read_text().strip())
        if (q.root / "accepted").exists():
            raise Stop("completed")
        group = groups.get(item.get("parent"), [])
        meta = item | dict(protocol=digest(load("research/freeze.json")), source=code)
        result = run_job(q, meta, group)
        if item["stage"] == "dev" and item["method"] == "E":
            depth, cause = optimize(result)
            alternative = run_job(q, meta, group, depth)
            decision = dict(
                parent=meta,
                depth=depth,
                cause=cause,
                keep=prefer(alternative, result),
                before=summary(result),
                after=summary(alternative),
            )
            atomic(q.root / ("contrast-" + digest(meta) + ".json"), decision)
        notify(item, result)


def main(mode):
    q = Queue()
    if mode == "stop":
        atomic(q.stop, "user_stopped\n")
        print("user_stopped")
        return
    if mode in ("status", "cost"):
        print(
            json.dumps(
                dict(
                    queue=q.stop.read_text().strip() if q.stop.exists() else "idle",
                    ledger=ledger(q.root),
                    project=load("runs/manifest.json"),
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    groups = {}
    for t in generate("dev"):
        groups.setdefault(t["parent"], []).append(t)
    if mode == "preview":
        print("Pilot, then matched development groups. CLI isolation unverified. No blind calls.")
        group = next(iter(groups))
        for item in schedule([group]):
            print(dump(item))
        print(
            "Remaining development groups, validation, frozen, OOD and upstream CLI comparisons require verified isolation."
        )
        return

    def update(item, result):
        stats = ledger(q.root)
        note = (
            str(item)
            + " · "
            + str(summary(result) if isinstance(result, list) else result["observed"]["terminal"])
        )
        checkpoint(
            "CLI exploratory",
            note,
            "继续同协议下一组。",
            calls=stats["process_attempts"],
            status="running",
        )

    try:
        check_lock()
        with q.session(resume=mode == "resume"):
            lock = q.root / "protocol.json"
            snapshot = dict(
                version=q.version,
                source=code_version(),
                bench=digest(load("research/freeze.json")),
            )
            if lock.exists() and load(lock) != snapshot:
                q.halt("environment_blocked")
            atomic(lock, snapshot)
            # With read-only CLI we cannot prove absence of all implicit context.
            # Only a monitored exploratory pilot and its first matched pair are permitted.
            if q.isolation != "verified":
                group = next(iter(groups))
                process(q, {group: groups[group]}, update)
                q.halt("environment_blocked")
            process(q, groups, update)

            def progress(item, n):
                checkpoint(
                    "CLI / " + item["stage"],
                    f"已归档 {item['method']} {item['track']} {n} 题。",
                    "继续同一冻结协议。",
                    calls=ledger(q.root)["process_attempts"],
                    status="running",
                )

            confirm(q, run_job, progress)
            sys.path.insert(0, ".cache/public-python")
            external(q)
            atomic(q.root / "accepted", "all scheduled cells archived")
            checkpoint(
                "CLI / archived",
                "实验清单已经归档。",
                "检查真实模型报告和外部评分。",
                status="review",
                calls=ledger(q.root)["process_attempts"],
            )
    except Stop as e:
        if str(e) in ("already_running", "completed"):
            print(str(e))
            return
        stats = ledger(q.root)
        checkpoint(
            "CLI / " + str(e),
            "实时队列停止，已保存每项回执。" + str(e),
            "仅在费用与隔离条件满足后主动续跑。",
            status=str(e),
            calls=stats["process_attempts"],
        )
        print(str(e), stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["autopilot", "resume", "stop", "status", "cost", "preview"])
    main(p.parse_args().mode)
