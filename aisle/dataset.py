"""Paired design. Membership, source keys and factors stay in the judge."""

from random import Random
from copy import deepcopy
from .domain import field, plan, digest, keys

SEED = 271828
FACTORS = (
    "noise",
    "complement",
    "deadline",
    "latency",
    "price",
    "stock",
    "permit",
    "negation",
    "deadline_gap",
    "budget",
    "urgent",
    "ties",
    "third",
    "recheck",
    "wait",
    "approval",
)
SPLITS = dict(dev=16, validation=8, frozen_test=24, ood=12)


def diff(a, b, prefix=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return sum(
            (diff(a.get(k), b.get(k), prefix + "." + k) for k in sorted(set(a) | set(b))), []
        )
    if type(a) == list and type(b) == list and len(a) == len(b):
        return sum((diff(x, y, prefix + f".{i}") for i, (x, y) in enumerate(zip(a, b))), [])
    return [] if a == b else [prefix[1:]]


def make_pair(r, factor, ood):
    x, y, z = r.sample(["dock", "line", "stock"], 3)
    names = {"dock": "月台可用", "line": "工位放行", "stock": "库存足量"}
    channels = {"dock": "调度", "line": "WCS", "stock": "WMS"}
    fast, slow, extra = r.sample(["R", "J", "U", "H", "T", "D"], 3)
    length = r.randrange(4, 10)
    reserve = length + r.randrange(1, 4)
    gap = r.randrange(8, 17)
    base = r.randrange(0, 4)
    start = r.randrange(4)
    if ood:
        start += 6
    c = dict(
        title="出库波次",
        sku="SKU-" + str(r.randrange(1000, 9999)),
        style=3 if ood else r.randrange(3),
        memo=f"交班建议复核 {r.randrange(10, 99)} 号车位",
        objective="regret",
        start=start,
        deadline=start + reserve + 2,
        budget=20,
        steps=4,
        escalation=40,
        known={},
        windows=[],
        waits=[],
        fields={k: field(names[k], source=channels[k]) for k in r.sample([x, y], 2)},
        plans={
            fast: plan("优先线", length, base, **{x: True, y: True}),
            slow: plan("人工线", reserve, base + gap),
        },
    )

    def extra_field():
        c["fields"][z] = field(names[z], source=channels[z])

    def change(path, value):
        b = deepcopy(c)
        parent = b
        parts = path.split(".")
        for k in parts[:-1]:
            parent = parent[int(k) if k.isdigit() else k]
        if value is None:
            del parent[parts[-1]]
        else:
            parent[parts[-1]] = value
        assert diff(c, b) == [path]
        return c, b, path

    if ood:
        # Hold out new language plus timing combinations. Every OOD case has a late note.
        c["windows"].append(dict(t=start + 2, key=y, kind="note"))
        c["fields"][x]["at_end"] = True
    if factor == "noise":
        extra_field()
        return change("memo", "交班建议复核其他车位，联系人代号松树")
    if factor == "complement":
        return change(f"plans.{fast}.needs.{y}", None)
    if factor == "deadline":
        return change("deadline", c["deadline"] - 1)
    if factor == "latency":
        return change(f"fields.{x}.delay", 2)
    if factor == "price":
        return change(f"fields.{x}.fee", gap)
    if factor in ("stock", "permit"):
        extra_field()
        c["known"] = {y: True, z: True}
        if factor == "permit":
            c["fields"][y].update(label="质检授权", source="QA")
        c["windows"].insert(
            0,
            dict(
                t=start + 1,
                key=z if factor == "stock" else y,
                kind="version" if factor == "stock" else "note",
            ),
        )
        if factor == "stock":
            c["fields"][y].update(label="本批次库存", source="WMS")
            c["fields"][z].update(label="其他批次库存", source="WMS")
            return change("windows.0.key", y)
        return change("windows.0.kind", "version")
    if factor == "negation":
        c["plans"][extra] = plan("授权备线", length + 1, base + 3, **{x: False})
        return change(f"plans.{fast}.needs.{x}", False)
    if factor == "deadline_gap":
        c["deadline"] = start + length - 1
        return change("deadline", start + reserve + 2)
    if factor == "budget":
        del c["plans"][slow]
        return change("budget", 0)
    if factor == "urgent":
        c["plans"][fast]["needs"] = {x: True}
        c["plans"][slow] = plan("备用线", length, base + gap, **{x: False})
        c["deadline"] = start + length + 1
        return change("deadline", start + length)
    if factor == "ties":
        c["plans"][extra] = plan("平行线", length, base, **{x: True, y: True})
        return change(f"plans.{extra}.cost", base + 1)
    if factor == "third":
        extra_field()
        c["plans"][fast]["needs"][z] = True
        return change("deadline", c["deadline"] + 1)
    if factor == "recheck":
        c["fields"][x].update(limit=2, at_end=False)
        c["windows"].insert(0, dict(t=start + 1, key=x, kind="silent"))
        return change(f"fields.{x}.at_end", True)
    if factor == "wait":
        c["known"] = {y: False}
        c["windows"].insert(0, dict(t=start + 1, key=y, kind="explicit"))
        c["waits"] = [1]
        c["fields"][x]["fee"] = gap // 2
        return change("waits", [])
    if factor == "approval":
        c["fields"][y].update(source="主管", label="主管许可")
        return change(f"fields.{y}.approval", True)
    raise ValueError(factor)


def structure(c):
    """Discard cosmetic labels, plan ids, numeric prices, timing constants and surface phrasing."""
    return digest(
        [
            sorted([sorted(p["needs"].items()) for p in c["plans"].values()]),
            sorted(
                (k, f["source"], f.get("approval", False), f.get("at_end", False))
                for k, f in c["fields"].items()
            ),
            c["known"],
            [(w["key"], w["kind"]) for w in c["windows"]],
        ]
    )


def generate(split):
    used = set()
    for prior in SPLITS:
        if prior == split:
            break
        used.update(structure(r["contract"]) for r in generate(prior))
    n = SPLITS[split]
    r = Random(f"{SEED}/{split}")
    factors = list(FACTORS)
    r.shuffle(factors)
    if split == "validation":
        factors = ["third", "urgent", "deadline", "negation", "permit", "price", "stock", "recheck"]
    if split == "ood":
        factors = [
            "third",
            "urgent",
            "deadline",
            "negation",
            "permit",
            "price",
            "stock",
            "recheck",
            "latency",
            "complement",
            "budget",
            "wait",
        ]
    pairs = []
    for i in range(n):
        factor = factors[i % len(factors)]
        a, b, path = make_pair(r, factor, split == "ood")
        # Structural deduplication happens before any evaluation, independent of outcomes.
        mix = Random(f"{SEED}/mix/{split}/{i}")
        for _ in range(200):
            if not ({structure(a), structure(b)} & used):
                break
            copy_a, copy_b = deepcopy(a), deepcopy(b)
            if len(copy_a["plans"]) >= 4:
                raise ValueError("support exhausted")
            key = next(k for k in "PRQW" if k not in a["plans"])
            count = mix.randint(1, len(a["fields"]))
            needs = {k: mix.choice([True, False]) for k in mix.sample(list(a["fields"]), count)}
            alt = plan("替代货位", mix.randint(4, 9), mix.randint(3, 12), **needs)
            copy_a["plans"][key] = alt
            copy_b["plans"][key] = deepcopy(alt)
            if not ({structure(copy_a), structure(copy_b)} & used):
                a, b = copy_a, copy_b
                break
        else:
            raise ValueError("cannot isolate folds")
        assert diff(a, b) == [path]
        parent = digest([split, a, b])[:12]
        for c in (a, b):
            assert len(keys(c)) <= 3
            pairs.append(
                dict(parent=parent, id=digest(c)[:16], factor=factor, change=path, contract=c)
            )
    r.shuffle(pairs)
    return pairs
