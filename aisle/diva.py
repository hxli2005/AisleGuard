"""Only the adapter can see rows or scores. The policy never receives an Env object."""

import re, argparse, gzip, importlib, json, sys
from itertools import islice
from statistics import mean
from .domain import digest
from .storage import packed, atomic
from .upstream import verify, SOURCES
from .diva_policy import decide

DOMAINS = ("finance", "credit", "clinical", "legal")


def episode(api, row, index, policy):
    env = api.Env(row, episode=index, mode="numeric")
    prompt = env.prompt()
    labels = set(re.findall(r"^\(([A-R])\)", prompt, re.M))
    answers = []
    for _ in range(len(labels) + 1):
        choice = policy(prompt, tuple(answers))
        if choice not in labels:
            result = env.decide(choice)
            if not result["decision_valid"]:
                raise ValueError("unknown decision")
            return dict(
                prompt_sha=digest(prompt),
                episode=index,
                requests=[a for a, _ in answers],
                response_digests=[digest(text) for _, text in answers],
                decision=choice,
                regret100=100 * result["policy_regret_norm"],
                cost=result["total_cost"],
                first_dp=bool(result["match_dp_first"]),
                invalid=result["n_invalid"],
            )
        reply = env.request(choice)
        if not reply.startswith("Result of") or choice in dict(answers):
            raise ValueError("illegal request")
        answers.append((choice, reply))
    raise ValueError("no final decision")


def smoke(api, row):
    env = api.Env(row, episode=0, mode="numeric")
    if "no request" not in env.request("!"):
        raise ValueError("unknown request accepted")
    labels = row["label_order"]
    env.request(labels[0])
    assert "already requested" in env.request(labels[0])
    for k in labels[1:]:
        env.request(k)
    assert len(env.requests) == row["budget"]
    ans = row["actions"][0]
    result = env.decide(ans)
    assert result == api.evaluate(row, env.requests, ans, 0)
    assert "over" in env.request(labels[0])
    stopped = api.Env(row).decide(ans)
    assert stopped["n_requests"] == 0 and stopped == api.evaluate(row, [], ans)
    assert api.evaluate(row, ["!"], None)["n_invalid"] == 1


def run(split="dev", depth=6, policy=None):
    root = verify("diva")
    sys.path.insert(0, str(root / "envs_synth"))
    api = importlib.import_module("eval_api")
    n = 100 if split == "test" else 12
    records = []
    for domain in DOMAINS:
        with gzip.open(root / f"envs_synth/data/binary/{domain}_{split}.jsonl.gz") as f:
            rows = list(map(json.loads, islice(f, n)))
        assert len(rows) == n and all(len(r["episodes"]) >= 2 for r in rows)
        if split == "dev":
            smoke(api, next(r for r in rows if r["budget"] < 6))
        for i, row in enumerate(rows):
            for rep in (0, 1):
                try:
                    record = episode(
                        api,
                        row,
                        rep,
                        policy or (lambda text, observed: decide(text, observed, depth)),
                    )
                except (ValueError, KeyError, AttributeError, IndexError, UnboundLocalError) as e:
                    record = dict(episode=rep, failure=type(e).__name__)
                records.append(dict(domain=domain, position=i, **record))

    def stats(rows):
        ok = [r for r in rows if "failure" not in r]
        return dict(
            n=len(rows),
            failed=len(rows) - len(ok),
            **{
                k: mean(v[k] if k != "queries" else len(v["requests"]) for v in ok) if ok else None
                for k in ("regret100", "queries", "cost", "first_dp", "invalid")
            },
        )

    report = dict(
        commit=SOURCES["diva"]["commit"],
        track="binary",
        split=split,
        strategy="adapted CLI" if policy else f"public text DP depth {depth}",
        total=stats(records),
        domains={d: stats([r for r in records if r["domain"] == d]) for d in DOMAINS},
    )
    base = (
        str(policy.queue.root / f"diva-{split}-{policy.method}")
        if policy
        else f"runs/public/diva-{split}-d{depth}"
    )
    packed(base + ".json.gz", records)
    atomic(base + ".json", report)
    print(report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=["dev", "test"], default="dev")
    p.add_argument("--depth", choices=[0, 1, 2, 6], type=int, default=6)
    run(**vars(p.parse_args()))
