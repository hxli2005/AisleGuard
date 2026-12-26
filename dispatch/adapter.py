"""WareMax boundary. Only this side of the controller knows the episode seed."""

import math

SCENARIOS = {"Peak": "MixedFleetTightPeak", "Tight": "MixedFleetTight"}
SHA = "91f61d78fabeaaf0fecad81b3af1d053a691293b"
FIXED = "rollout:auction:4:300:8"
HEURISTICS = ("nearest_robot", "auction")


def environment(scene, snapshots=True, v1=True):
    from waremax_gym import WaremaxAllocEnv, scenario_kwargs

    return WaremaxAllocEnv(
        **scenario_kwargs(SCENARIOS[scene]),
        reward_mode="routed",
        observation_version=int(v1),
        snapshots=snapshots,
    )


def public(env, obs):
    c = env.decision_context()
    cars = c["candidates"]
    if list(obs["action_mask"].nonzero()[0]) != list(range(len(cars))):
        raise ValueError("context / action mask mismatch")
    for i, car in enumerate(cars):
        car["slot"] = i
        car["speed_mps"] = round(float(obs["robots"][i, 8]) * 3, 5)
        car["dx_m"], car["dy_m"] = [round(float(z) * 50, 4) for z in obs["robots"][i, 5:7]]
        if not math.isclose(math.hypot(car["dx_m"], car["dy_m"]), car["distance_m"], abs_tol=0.0002):
            raise ValueError("clipped offsets")
    return c


def score(info):
    """Keep full precision and reconstruct both sides of the registered KPI."""
    fields = (
        "orders_completed",
        "orders_late",
        "orders_open",
        "orders_open_overdue",
        "service_level",
        "p95_lateness_s",
        "avg_cycle_time_s",
        "throughput_per_hour",
        "on_time_rate",
        "sim_time_s",
    )
    row = {k: info[k] for k in fields}
    on = info["orders_completed"] - info["orders_late"]
    denominator = info["orders_completed"] + info["orders_open_overdue"]
    if info["errored"] or info["service_level"] != (on / denominator if denominator else 0.0):
        raise ValueError("terminal KPI mismatch")
    return dict(
        row,
        on_time=on,
        denominator=denominator,
        not_due=info["orders_open"] - info["orders_open_overdue"],
    )


def step(env, slot):
    if slot is None:
        result = env.step_heuristic("auction")
    else:
        if type(slot) is not int or not 0 <= slot < 64 or not env.action_masks()[slot]:
            raise ValueError("invalid slot")
        result = env.step(slot)
    if result[3] or result[4]["errored"] or result[4]["invalid_action"]:
        raise RuntimeError("invalid simulation")
    return result


def cap(n):
    return 4 * (min(8, n) + 1) if n > 1 else 0


def stream(seed, k, batch=0):
    # Rust uses mix(sample_seed XOR mix(j)) for the j-th future. Do not
    # increment the upstream key by one: that belongs to the next decision.
    if not 0 <= k < 1_000_003 or not 0 <= batch < 32768:
        raise ValueError("stream bounds")
    return ((seed * 1_000_003 + k) & (2**63 - 1)) ^ (batch << 48)


class Trial:
    """Guard a single decision, including the steps of upstream RolloutPolicy.act."""

    def __init__(self, env, seed, k, limit=None):
        self.env = env
        self.key = stream(seed, k)
        self.n = int(env.action_masks().sum())
        self.limit = cap(self.n) if limit is None else limit
        self.calls = []
        self.spent = 0
        self.slot = None
        self.base = None

    def decision_context(self):
        return self.env.decision_context()

    def rollout(self, *, base, horizon_s, samples, sample_seed, candidates):
        slots = list(range(self.n)) if candidates is None else list(candidates)
        cost = (len(slots) + 1) * samples
        if (
            base != "auction"
            or horizon_s != 300
            or type(samples) is not int
            or samples < 1
            or not slots
            or any(type(i) is not int or not 0 <= i < self.n for i in slots)
            or len(set(slots)) != len(slots)
            or self.spent + cost > self.limit
            or sample_seed != self.key ^ (len(self.calls) << 48)
        ):
            raise ValueError("illegal rollout")
        values, value, action = self.env.rollout(
            base=base, horizon_s=horizon_s, samples=samples, sample_seed=sample_seed, candidates=slots
        )
        if self.calls and self.base != action:
            raise ValueError("unstable recommendation")
        self.base = action
        self.spent += cost
        self.calls.append(
            {
                "slots": slots,
                "samples": samples,
                "stream": sample_seed,
                "scores": [float(values[i]) for i in slots],
                "default": value,
            }
        )
        return values, value, action

    def compare(self, slots, samples):
        self.rollout(
            base="auction",
            horizon_s=300,
            samples=samples,
            sample_seed=self.key ^ (len(self.calls) << 48),
            candidates=slots,
        )
        batch = self.calls[-1]
        return batch["scores"], batch["default"], self.base

    def step_heuristic(self, name):
        if name not in HEURISTICS:
            raise ValueError(name)
        return self.env.step_heuristic(name)

    def step(self, slot):
        self.slot = slot
        return step(self.env, slot)
