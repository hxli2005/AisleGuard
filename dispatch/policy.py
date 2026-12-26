"""One decision at a time. This module has no environment, seed or judge."""

import json
import sys

METHODS = (
    "margin",
    "review",
    "adaptive",
    "reserve",
    "mask",
    "onsite",
    "review4",
    "patient",
    "veto",
    "reuse",
    "merge",
)
MARGIN = 0.005  # half a percentage point, not a significance test


def decide(method, view, ask):
    if method not in METHODS:
        raise ValueError(method)
    cars = view["candidates"]
    if len(cars) <= 1:
        return None, "single"
    top = sorted(range(len(cars)), key=lambda i: (cars[i]["est_travel_s"], i))[:8]
    if method == "onsite":
        first = cars[top[0]]
        if first["distance_m"] == 0 and first["robot_id"] not in view["reserved"]:
            return None, "already_there"
    if method in ("reserve", "mask", "patient"):
        free = [i for i in top if cars[i]["robot_id"] not in view["reserved"]]
        if not free:
            return None, "no_free_top"
        if method == "reserve":
            return (free[0], "reserve") if free[0] != top[0] else (None, "delegate")
        top = free
    samples = 4 if method == "margin" else 2
    # The v1 busy surcharge alone is 0.5 x 10 seconds. Below that
    # bound auction always selects top[0]. It is stateless, so the
    # delegate branch already evaluates this action on identical draws.
    width = len(top) + 1
    reuse = method in ("reuse", "merge") and cars[top[0]]["est_travel_s"] < 5
    slots = top[1:] if reuse else top
    # When delegation already loses a same-round collision, every
    # other reserved car also leaves the task pending. No extra branch.
    if method == "merge" and reuse and cars[top[0]]["robot_id"] in view["reserved"]:
        slots = [i for i in slots if cars[i]["robot_id"] not in view["reserved"]]
        if not slots:
            return None, "equivalent"
    values, base, suggestion = ask(slots, samples)
    if reuse:
        if suggestion != top[0]:
            raise ValueError("auction bound changed")
        tested = dict(zip(slots, values, strict=True))
        values = [tested.get(i, base) for i in top]
    best = max(range(len(top)), key=lambda j: (values[j], -top[j]))
    car = top[best]
    if samples == 4:
        return (car, "margin") if values[best] - base > MARGIN else (None, "below_margin")
    if values[best] <= base:
        return None, "no_gain"

    # The challenge is locked. Only the fresh paired differences below count.
    budget = view["budget"] - width * samples  # leave saved work unspent
    count = min(4 if method == "review4" else 8, budget // 2)
    delta = []
    for n in range(1, count + 1):
        scores, default, _ = ask([car], 1)
        delta.append(scores[0] - default)
        if (
            method in ("adaptive", "mask", "onsite", "patient", "veto", "reuse", "merge")
            and n in (2, 4)
            and n < count
        ):
            # If two real cars can take the task, require four agreeing pairs.
            if method == "patient" and suggestion in top and n == 2 and min(delta) > MARGIN:
                continue
            if min(delta) > MARGIN:
                return car, "early_win"
            if max(delta) <= MARGIN:
                return None, "early_stop"
        # A strict majority can no longer be reached, even if all remaining
        # pairs win. No possible early unanimous win after a non-positive pair.
        if (
            method in ("veto", "reuse", "merge")
            and n < count
            and 2 * sum(d <= 0 for d in delta) >= count
        ):
            return None, "majority_impossible"
    if sum(delta) > count * MARGIN and sum(d > 0 for d in delta) * 2 > count:
        return car, "confirmed"
    return None, "unconfirmed"


def serve(method):
    # Guards against accidental I/O from this trusted, versioned policy.
    def guard(event, args):
        if event in ("open", "import") or event.startswith(("socket.", "os.", "subprocess.")):
            raise PermissionError(event)

    sys.addaudithook(guard)

    def ask(slots, samples):
        print(json.dumps([slots, samples]), flush=True)
        return json.loads(input())

    for line in sys.stdin:
        slot, reason = decide(method, json.loads(line), ask)
        print(json.dumps([slot, reason]), flush=True)


if __name__ == "__main__":
    serve(sys.argv[1])
