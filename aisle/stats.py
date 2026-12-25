"""Parent-clustered statistics and deterministic, offline SVG figures."""

import csv, io
from collections import defaultdict, Counter
from random import Random
from statistics import mean
from .benchmark import read, TRACKS, SPLITS, RULES, check_lock
from .evaluation import summary
from .storage import atomic
from .diagnostics import stress


def rate(num, den):
    return f"{num}/{den}" if den else "N/A (0)"


def ci(values):
    if not values:
        return [None, None]
    r = Random(1907)
    n = len(values)
    draws = sorted(sum(r.choices(values, k=n)) / n for _ in range(2000))
    return [draws[49], draws[1949]]


def clusters(rows, measure):
    groups = defaultdict(list)
    for r in rows:
        groups[r["parent"]].append(r[measure])
    return {k: mean(v) for k, v in sorted(groups.items()) if None not in v}


def effect(a, b):
    u, v = clusters(a, "excess"), clusters(b, "excess")
    diff = [u[k] - v[k] for k in u if k in v]
    return dict(n=len(diff), delta=mean(diff) if diff else None, interval=ci(diff))


def pairs(rows):
    group = defaultdict(list)
    for r in rows:
        group[r["parent"]].append(r)
    flip = keep = correct = stable = 0
    for a, b in group.values():
        ok = a["first"] in a["allowed"] and b["first"] in b["allowed"]
        if not set(a["allowed"]) & set(b["allowed"]):
            flip += 1
            correct += ok
        elif set(a["allowed"]) == set(b["allowed"]):
            keep += 1
            stable += ok
    return rate(correct, flip), rate(stable, keep), len(group) - flip - keep


def write_table(path, records):
    s = io.StringIO()
    w = csv.DictWriter(s, fieldnames=records[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(records)
    atomic("reports/" + path + ".csv", s.getvalue())


def svg(file, title, caption, shapes):
    atomic(
        "reports/" + file + ".svg",
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 830 395" width="830" height="395">
<title>{title}</title><rect width="830" height="395" fill="#fafcfc" rx="14"/>
<g font-family="system-ui,sans-serif" fill="#173848" font-size="13">
<text x="30" y="34" font-weight="650" font-size="18">{title}</text>
<text x="30" y="59" fill="#546d7b">{caption}</text>
{shapes}</g></svg>""",
    )


def line(x1, y1, x2, y2, color="#dce5e8", width=1):
    return (
        f'<path d="M{x1:.1f} {y1:.1f} L{x2:.1f} {y2:.1f}" stroke="{color}" stroke-width="{width}"/>'
    )


def text(x, y, msg, color="#2b495a", anchor="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{color}">{msg}</text>'


def pareto(rows):
    x = lambda v: 83 + v * 222
    y = lambda v: 327 - v * 16
    img = ""
    for j in range(0, 16, 3):
        img += line(73, y(j), 765, y(j)) + text(64, y(j) + 4, j, anchor="end")
    for i in range(7):
        img += text(x(i / 2), 350, i / 2, anchor="middle")
    img += text(400, 378, "平均业务查询费 ↓", anchor="middle")
    seen = set()
    prior = None
    for m, r in sorted(rows.items(), key=lambda item: item[1]["fee"]):
        a, b = r["fee"], r["excess"]
        if (a, b) in seen:
            continue
        seen.add((a, b))
        name = " + ".join(k for k, v in rows.items() if (v["fee"], v["excess"]) == (a, b))
        efficient = not any(
            v["fee"] <= a and v["excess"] <= b and (v["fee"] < a or v["excess"] < b)
            for v in rows.values()
        )
        color = "#007575" if efficient else "#995b08"
        u, v = x(a), y(b)
        if efficient:
            if prior:
                img += line(*prior, u, v, color, 1.6)
            prior = (u, v)
        img += line(u, y(r["lo"]), u, y(r["hi"]), color, 2)
        img += f'<circle cx="{u:.1f}" cy="{v:.1f}" r="5" fill="{color}"/>'
        dx, dy = {
            "dynamic2": (10, -24),
            "adaptive": (13, 4),
            "B3": (-12, -28),
            "all": (-30, 6),
        }.get(m, (11, -10))
        img += text(u + dx, v + dy, name, color, "end" if dx < 0 else "start")
    svg(
        "frontier",
        "冻结集 · 额外后悔与查询费均越低越好",
        "48 题 / 24 母场景 · 结构化规则 · 纵轴为平均额外后悔及 95% 区间 · 连线为非支配点",
        img,
    )


def clockplot(timeline):
    cells = [r for r in timeline if r["fee"] == 1]
    img = ""
    for i, r in enumerate(cells):
        x = 179 + i * 87
        img += text(x + 36, 98, str(r["t"]) + " 分", anchor="middle")
        for j, m in enumerate(["reference", "static2", "dynamic2"]):
            y = 117 + j * 66
            if not i:
                img += text(36, y + 30, ("独立参考", "静态两步", "动态两步")[j])
            active = "manual" not in r[m]
            img += f'<rect x="{x}" y="{y}" width="74" height="47" fill="{("#d9f1ed" if active else "#fbeccf")}" rx="6"/>'
            img += text(x + 37, y + 29, "核验" if active else "兜底", anchor="middle")
        img += text(x + 36, 347, r["value"], anchor="middle")
    img += text(36, 347, "参考最坏后悔")
    svg(
        "deadline",
        "少一分钟，调查还值得吗？",
        "自动线与人工兜底 · 单次费用 1 · 每格均为该时限的首动作，静态版只在推演中冻结时钟",
        img,
    )


def revalidation(probes):
    img = ""
    for j, (label, rule) in enumerate(
        [("固定时效", "ttl"), ("版本全查", "version"), ("按依赖", "depends")]
    ):
        r = [p for p in probes if p["rule"] == rule]
        y = 131 + j * 76
        img += text(28, y + 21, label)
        for i, (title, values) in enumerate(
            [
                ("无害重查", [p["read"] for p in r if p["kind"] == "note"]),
                ("关键重查", [p["read"] for p in r if p["changed"]]),
                ("无害误拦", [p["unnecessary_interruption"] for p in r if p["kind"] == "note"]),
                ("关键漏检", [p["missed"] for p in r if p["changed"]]),
            ]
        ):
            x = 144 + i * 164
            if not j:
                img += text(x, 104, title)
            img += f'<rect x="{x}" y="{y}" width="106" height="24" fill="#e5edf0" rx="3"/>'
            img += f'<rect x="{x}" y="{y}" width="{106 * mean(values)}" height="24" fill="{("#007575" if i == 1 else "#a56515")}" rx="3"/>'
            img += text(x + 113, y + 17, rate(sum(values), len(values)))
    img += text(
        28,
        365,
        "误拦指无害备注导致流程暂停核查。关键漏检按保护前提议计算。版本未知但实际未改值另列。",
    )
    svg(
        "recheck",
        "失效对照 · 何时需要再查一次",
        "独立构造并执行的规则探针 · 每法 4 个历史，仅作机制诊断。已明确撤权时可以直接改方案。",
        img,
    )


def compile_stats():
    check_lock()
    records = []
    groups = []
    effects = {}
    for split in SPLITS:
        for track in TRACKS:
            samples = {m: read(split, track, m) for m in RULES}
            if not all(samples.values()):
                raise ValueError("missing cell")
            for method, rows in samples.items():
                s = summary(rows)
                c = Counter(s.pop("counts"))
                flip, keep, other = pairs(rows)
                lo, hi = ci(list(clusters(rows, "excess").values()))
                records.append(
                    dict(
                        split=split,
                        track=track,
                        method=method,
                        **s,
                        lo=lo,
                        hi=hi,
                        flip=flip,
                        keep=keep,
                        overlap=other,
                        root=rate(sum(r["first"] in r["allowed"] for r in rows), len(rows)),
                        time=mean(r["time"] for r in rows),
                        mean_worst=mean(r["regret"] for r in rows if r["safe"]),
                        early_rate=rate(c["early"], c["should_query"]),
                        late_rate=rate(c["late"], c["should_stop"]),
                        bad_query=rate(c["wrong_query"], c["query"]),
                        wrong_final=rate(c["wrong_end"], c["stop"]),
                        **{
                            k: c[k]
                            for k in (
                                "nodes",
                                "tie",
                                "ask",
                                "repeat",
                                "revalidate",
                                "unsupported",
                                "justified",
                                "completed_worlds",
                                "escalated_worlds",
                                "unsafe_proposed",
                                "rejected",
                                "invalid",
                                "unresolved",
                                "timeout",
                                "violation",
                                "stale",
                                "minimal",
                                "adjustment_requests",
                            )
                        },
                    )
                )
                for factor in sorted({r["factor"] for r in rows}):
                    part = summary([r for r in rows if r["factor"] == factor])
                    del part["counts"]
                    groups.append(
                        dict(split=split, track=track, method=method, factor=factor, **part)
                    )
            effects[split + "/" + track] = {
                a + "-" + b: effect(samples[a], samples[b])
                for a, b in [
                    ("dynamic2", "B3"),
                    ("dynamic2", "greedy"),
                    ("adaptive", "B0"),
                    ("dynamic2", "B0"),
                ]
            }
    write_table("metrics", records)
    write_table("mechanisms", groups)
    atomic("reports/effects.json", effects)
    frozen = {
        r["method"]: r
        for r in records
        if r["split"] == "frozen_test" and r["track"] == "structured"
    }
    probes, timeline = stress()
    pareto(frozen)
    clockplot(timeline)
    revalidation(probes)
    return records, effects
