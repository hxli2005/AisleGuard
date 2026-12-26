"""Smoke test, never imported by a controller. Run only on development shift 2000."""

import json
from waremax_gym.evaluation import parse_rollout, run_episode
from waremax_gym import scenario_kwargs
from .adapter import FIXED, SHA, SCENARIOS, HEURISTICS, Trial, environment, score, public, step


def finish(child, slot):
    obs, _, done, _, info = step(child, slot)
    requested = info["prev_choice"]
    while not done:
        obs, _, done, _, info = step(child, None)
    return dict(requested=requested, **score(info))


def fork_check():
    env = environment("Peak")
    obs, _ = env.reset(seed=2000)
    c = public(env, obs)
    trial = Trial(env, 2000, 0)
    subset = sorted(range(len(c["candidates"])), key=lambda i: c["candidates"][i]["est_travel_s"])[:8]
    _, _, default = trial.compare(subset, 4)
    alternative = next(i for i in subset if i != default)
    # Both actions are fixed before any fork advances.
    a = finish(env.fork()[0], None)
    b = finish(env.fork()[0], alternative)
    assert public(env, obs) == c and a == finish(env, None)
    assert a["requested"] != b["requested"]
    return dict(upstream=SHA, scenario=SCENARIOS["Peak"], seed=2000, decision=0,
                before=c, default_slot=default, other_slot=alternative,
                evidence=trial.calls, delegate=a, alternative=b, original_unchanged=True)


if __name__ == "__main__":
    data = fork_check()
    print(json.dumps(data, ensure_ascii=False), flush=True)
    for p in (*HEURISTICS, FIXED):
        print(json.dumps(run_episode(scenario_kwargs(SCENARIOS["Peak"]), p, 2000)), flush=True)
