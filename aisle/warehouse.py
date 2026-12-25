"""Small single-block scattered storage: shortest closed tour in (node, picked bins)."""

import heapq
import math
import re
from functools import lru_cache
from pathlib import Path


def parse(file):
    raw = Path(file).read_text(encoding="latin1")
    header, items = raw.split("SKU_SECTION")
    loc, order = items.split("ORDER_SECTION")
    meta = dict(re.findall(r"^([A-Z_]+) : (.+)$", header, re.M))
    if meta["LAYOUT"] != "single-block":
        raise ValueError("unsupported layout")
    bins = [
        dict(sku=k, x=int(x), y=int(y) + 1, qty=int(q), side=side)
        for k, x, y, q, side in re.findall(
            r"ID (\d+) AISLE (\d+) CELL (\d+) QUANTITY (\d+) LEFT_RIGHT_HAND_SIDE (\w+)", loc
        )
    ]
    demand = {k: int(q) for k, q in re.findall(r"ID (\d+) QUANTITY (\d+)", order)}
    if len(bins) != int(re.search(r"NUM_SKUS : (\d+)", loc)[1]) or len(demand) != int(
        re.search(r"NUM_ARTICLES : (\d+)", order)[1]
    ):
        raise ValueError("truncated order")
    n, h = int(meta["NUM_AISLES"]), int(meta["NUM_CELLS"])

    def dist(key):
        return float(meta["DISTANCE_" + key])

    return dict(
        name=meta["NAME"],
        n=n,
        h=h,
        depot=[int(meta["DEPOT_AISLE"]), 0 if meta["DEPOT_LOCATION"] == "top" else h + 1],
        spur=dist("TOP_OR_BOTTOM_TO_DEPOT"),
        dx=dist("AISLE_TO_AISLE"),
        dy=dist("CELL_TO_CELL"),
        top=dist("TOP_TO_CELL"),
        bottom=dist("BOTTOM_TO_CELL"),
        bins=bins,
        demand=demand,
    )


def neighbours(layout, node, closed):
    x, y = node
    h = layout["h"]
    if y in (0, h + 1):
        for i in (x - 1, x + 1):
            if 0 <= i < layout["n"]:
                yield (i, y), layout["dx"]
    if x not in closed:
        for i in (y - 1, y + 1):
            if 0 <= i <= h + 1:
                yield (
                    (x, i),
                    layout["top"]
                    if min(i, y) == 0
                    else layout["bottom"]
                    if max(i, y) == h + 1
                    else layout["dy"],
                )


def route(layout, closed=()):
    """Exact for small orders. Taking required stock on first visit costs no distance."""
    depot = tuple(layout["depot"])
    bins = layout["bins"]
    demand = layout["demand"]
    by_node = {}
    for i, b in enumerate(bins):
        by_node.setdefault((b["x"], b["y"]), []).append(i)

    @lru_cache(None)
    def remaining(mask):
        left = demand.copy()
        for i, b in enumerate(bins):
            if mask >> i & 1:
                left[b["sku"]] -= b["qty"]
        return left

    # For unit orders, masks track articles, not every duplicate location.
    unit = all(v == 1 for v in demand.values())
    bits = {sku: 1 << i for i, sku in enumerate(demand)}

    def complete(mask):
        return mask == 2 ** len(bits) - 1 if unit else max(remaining(mask).values()) <= 0

    start = depot, 0
    best = {start: 0}
    prev = {}
    todo = [(0, start)]
    while todo:
        cost, state = heapq.heappop(todo)
        if cost != best[state]:
            continue
        node, mask = state
        if node == depot and complete(mask):
            path = [node]
            while state != start:
                state = prev[state]
                path.append(state[0])
            result = dict(
                distance=cost + 2 * layout["spur"], path=[list(p) for p in reversed(path)]
            )
            result["picks"] = validate(layout, result, closed)
            return result
        for dest, d in neighbours(layout, node, closed):
            m = mask
            for i in by_node.get(dest, []):
                b = bins[i]
                if b["sku"] not in demand or b["qty"] <= 0 or b.get("blocked"):
                    continue
                if unit:
                    m |= bits[b["sku"]]
                elif remaining(m)[b["sku"]] > 0:
                    m |= 1 << i
            nxt = dest, m
            if cost + d < best.get(nxt, math.inf):
                best[nxt] = cost + d
                prev[nxt] = state
                heapq.heappush(todo, (cost + d, nxt))
    return None


def validate(layout, result, closed=()):
    path = result["path"]
    if path[0] != layout["depot"] or path[-1] != path[0]:
        raise ValueError("depot")
    h = layout["h"]
    distance = 2 * layout["spur"]
    for (x, y), (a, b) in zip(path, path[1:]):
        if abs(x - a) + abs(y - b) != 1 or not (0 <= a < layout["n"] and 0 <= b <= h + 1):
            raise ValueError("disconnected path")
        if a != x:
            if y not in (0, h + 1):
                raise ValueError("rack crossing")
            distance += layout["dx"]
        else:
            if x in closed:
                raise ValueError("closed")
            distance += (
                layout["top"]
                if 0 in (y, b)
                else layout["bottom"]
                if h + 1 in (y, b)
                else layout["dy"]
            )
    if not math.isclose(distance, result["distance"]):
        raise ValueError("distance")
    need = layout["demand"].copy()
    picks = []
    for i, b in enumerate(layout["bins"]):
        if [b["x"], b["y"]] in path and not b.get("blocked"):
            qty = min(need.get(b["sku"], 0), b["qty"])
            if qty > 0:
                picks.append(dict(bin=i, qty=qty))
                need[b["sku"]] -= qty
    if any(need.values()):
        raise ValueError("shortage")
    return picks


def minutes(layout, result):
    return math.ceil(result["distance"] / 12 + sum(layout["demand"].values()) * 0.5 + 1)


def teaching():
    bins = [
        ("R4", 1, 2, 1),
        ("R4", 3, 7, 2),
        ("R4", 6, 1, 1),
        ("K7", 1, 6, 1),
        ("K7", 4, 4, 1),
        ("B2", 2, 3, 1),
        ("B2", 5, 8, 1),
        ("V1", 2, 7, 1),
        ("V1", 6, 5, 1),
        ("M9", 4, 7, 1),
    ]
    return dict(
        name="W-042 · 合成散存仓",
        n=7,
        h=8,
        depot=[3, 9],
        dx=4,
        dy=3,
        top=3,
        bottom=3,
        spur=0,
        demand={"R4": 2, "K7": 1, "B2": 1, "V1": 1, "M9": 1},
        bins=[dict(sku=k, x=x, y=y, qty=q) for k, x, y, q in bins],
    )


def layouts(index):
    return teaching() if index == 0 else parse(f"data/sprp/unit_F2_m10_C30_a3_{index - 1}.txt")
