"""Deterministic, offline reconstruction. Never invokes WareMax or a language model."""

import csv
from statistics import mean, median

from .bench import BASELINES, DEV, ROOT, TEST, atomic, load, pct, receipt, sha
from .cohort import analyze
from .records import REPORT, SCENARIOS, crosscheck, paired, read, scores, summary, table
from .study import FULL, LOCK, SCREEN, cost_proof, development, select, verify_lock


def interval(r):
    return f"{r['diff']:+.2f} [{r['lower']:+.2f}, {r['upper']:+.2f}]"


def conclusion(result):
    if result["lower"] > 0:
        return "配对区间下界大于零，有明确领先证据"
    if result["diff"] > 0:
        return "样本均值更高，优势尚不确定"
    return "未超过对照均值"


def build():
    primary = verify_lock()
    with (REPORT / "due-orders.csv").open(encoding="utf-8") as f:
        due = analyze(list(csv.DictReader(f)), primary)
    table(REPORT / "due-effects.csv", due)
    freeze = load(LOCK)
    dev = list(development())
    table(REPORT / "savings.csv", cost_proof())
    if select(dev) != freeze["rank"]:
        raise ValueError("selection drift")
    controls = list(crosscheck("test"))
    discrepancies = [r for r in controls if r["discrepancies"]]
    events = load(ROOT / "events.json.gz")
    audit = {(r["split"], r["method"], r["scene"], r["seed"]): r for r in events}
    raw, matched, groups, comparisons = [], [], [], []
    for split, methods in (("dev", (*FULL, *SCREEN)), ("test", (*BASELINES, primary))):
        for scene in SCENARIOS:
            by_method, sensitivity = {}, {}
            for m in methods:
                seeds = TEST if split == "test" else (DEV[:2] if m in SCREEN else DEV)
                cells = read(split, m, scene, seeds)
                checks = []
                for cell in cells:
                    row = cell["row"]
                    if split == "test" and (
                        cell["seal"] != freeze["digest"] or cell["start"] < freeze["utc"]
                    ):
                        raise ValueError("unfrozen test")
                    check = audit[split, m, scene, row["seed"]]
                    path = receipt(split, m, scene, row["seed"])
                    if check["receipt"] != sha(path.read_bytes()):
                        raise ValueError("receipt changed")
                    if (
                        check["assigned"] + check["deferred"] + check["dropped"] != row["decisions"]
                        or check["stream"] != audit[split, "auction", scene, row["seed"]]["stream"]
                    ):
                        raise ValueError("events drift")
                    raw.append(
                        dict(
                            row,
                            split=split,
                            source=str(path),
                            jobs=cell["jobs"],
                            start=cell["start"],
                            **{
                                k: v
                                for k, v in check.items()
                                if k not in ("split", "scene", "method", "seed")
                            },
                        )
                    )
                    checks.append(check)
                if split == "dev":
                    continue
                by_method[m] = scores(cells)
                sensitivity[m] = {c["seed"]: c["unique_service"] for c in checks}
                detail = summary(cells)
                for key in (
                    "dropped",
                    "dropped_overrides",
                    "assigned",
                    "deferred",
                    "same_clock_rounds",
                    "boundary_errors",
                    "repeat_completion_events",
                    "repeat_task_events",
                    "unique_on",
                    "unique_denominator",
                ):
                    detail[key] = sum(c[key] for c in checks)
                detail["unique_level_pct"] = 100 * mean(sensitivity[m].values())
                sim = [t[5] for c in cells for t in c["trace"] if t[4]]
                detail.update(
                    sim_p50_ms=pct(sim, 50) / 1e3 if sim else None,
                    sim_p95_ms=pct(sim, 95) / 1e3 if sim else None,
                )
                groups.append(detail)
            if split != "test":
                continue
            for m in BASELINES:
                result = paired(by_method[primary], by_method[m])
                extra = paired(sensitivity[primary], sensitivity[m])
                diffs = [100 * (by_method[primary][s] - by_method[m][s]) for s in TEST]
                comparisons.append(
                    dict(
                        scene=scene,
                        primary=primary,
                        reference=m,
                        **result,
                        median=median(diffs),
                        min_excluding_one=(sum(diffs) - max(diffs)) / (len(TEST) - 1),
                        unique_diff=extra["diff"],
                        unique_lower=extra["lower"],
                        unique_upper=extra["upper"],
                    )
                )
            for s in TEST:
                pair = {"scene": scene, "seed": s, "primary": primary, "service": by_method[primary][s]}
                for m in BASELINES:
                    pair[m] = by_method[m][s]
                    pair["diff_" + m + "_pp"] = 100 * (pair["service"] - pair[m])
                pair["unique_diff_fixed4_pp"] = 100 * (
                    sensitivity[primary][s] - sensitivity["fixed4"][s]
                )
                matched.append(pair)
    if len(audit) != len(events) or len(raw) != len(events):
        raise ValueError("unexpected audit rows")

    for name, records in (
        ("episodes", raw),
        ("control-check", controls),
        ("development", dev),
        ("dev-control-check", list(crosscheck("dev"))),
        ("summary", groups),
        ("pairs", matched),
        ("effects", comparisons),
    ):
        table(REPORT / (name + ".csv"), records)
    g = {(r["scene"], r["method"]): r for r in groups}
    p = {(r["scene"], r["reference"]): r for r in comparisons}
    peak, tight = p["Peak", "fixed4"], p["Tight", "fixed4"]
    current = g["Peak", primary]
    line = tight["diff"] >= -1
    answer = conclusion(peak) if not discrepancies else "有上游行差异，先检查复现明细"
    lines = [
        "# AisleGuard · 高峰派单实测",
        "",
        f"冻结版本 `{primary}`，摘要 `{freeze['digest'][:12]}`。WareMax v0.3.0，公开 1000–1029，每场景 30 个等权班次。",
        f"主测 Peak 均值 **{current['level_pct']:.4f}%**。相对固定四次 **{interval(peak)} 个百分点**，{answer}。",
        f"挑战值 60% {'达到' if current['level_pct'] >= 60 else '未达到'}。Tight 的 1 个百分点平均防退化线{'通过' if line else '未通过'}，没有进行统计非劣性检验。",
        f"两场景相对 auction 的配对区间{'均' if all(p[sc, 'auction']['lower'] > 0 for sc in SCENARIOS) else '并非均'}高于零。测试种子公开，结果限于这两个模拟环境。",
        "",
        "## 每班订单均值",
        "",
        "|场景|方案|服务水平 %|按时|计分分母|完成总数|晚完|逾期未完|未到期未完|单/小时|P95 延误秒|",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in groups:
        values = "|".join(
            f"{r[k]:.2f}"
            for k in (
                "on_time",
                "denominator",
                "orders_completed",
                "orders_late",
                "orders_open_overdue",
                "not_due",
                "throughput_per_hour",
                "p95_lateness_s",
            )
        )
        lines.append(f"|{r['scene']}|{r['method']}|{r['level_pct']:.4f}|{values}|")
    lines += [
        "",
        "按时数除以（完成总数 + 逾期未完），逐班计算后等权平均。P95 延误是各班已完成订单 P95 的平均值。另列按唯一任务重建的敏感性分析。",
        "",
        "## 逐班配对差",
        "",
        "|场景|新策略减对照|均值 [双侧 95% t 区间]，百分点|胜 / 平 / 负|唯一任务口径差 [95% 区间]|",
        "|---|---|---:|---:|---:|",
    ]
    for r in comparisons:
        lines.append(
            f"|{r['scene']}|{r['reference']}|{interval(r)}|{r['wins']} / {r['ties']} / {r['losses']}|"
            f"{r['unique_diff']:+.2f} [{r['unique_lower']:+.2f}, {r['unique_upper']:+.2f}]|"
        )
    lines += [
        "",
        "主比较只有 Peak 对固定四次。其余为回归或辅助分析，不对多重比较作额外保证。单个派单的停止门槛不对应置信检验。",
        "",
        "## 实际开销",
        "",
        "|场景|方案|决策/班|改派 %|分支/班|30 班总分支|秒/班|每决策 P50 / P95 毫秒|",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in groups:
        lines.append(
            f"|{r['scene']}|{r['method']}|{r['decisions']:.1f}|{r['override_pct']:.2f}|{r['branches']:.1f}|"
            f"{r['total_branches']:,}|{r['wall_s']:.2f}|{r['p50_ms']:.3f} / {r['p95_ms']:.3f}|"
        )
    lines += [
        "",
        "上限相同，实际总量取决于决策次数和停止时点。每决策耗时汇合所有决策，含状态读写、进程通信和一步引擎时间。整班还含 reset 和记录开销。并行共享本机，优先比较分支数，不能把墙钟时间算成仓库分钟。改派指提交显式候选动作，分母为全部决策。",
        "",
        "## 事件核验",
        "",
        "|场景|方案|真实接单|委托等待|同轮失效|其中显式指派|重复任务完成事件|重复订单完成事件|唯一任务服务水平 %|",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in groups:
        lines.append(
            f"|{r['scene']}|{r['method']}|{r['assigned']}|{r['deferred']}|{r['dropped']}|{r['dropped_overrides']}|"
            f"{r['repeat_task_events']}|{r['repeat_completion_events']}|{r['unique_level_pct']:.4f}|"
        )
    lines += [
        "",
        "事件计数为 30 班合计。相同种子的原生订单记录按 ID、到达、到期、商品、数量与任务数核对。按每个任务首次完成、订单最后一项完成重建唯一任务口径。官方主指标保持原样。",
        "",
        f"对齐 [上游对照](control-check.csv) 共 {len(controls)} 行，除耗时外差异 {len(discrepancies)} 行。原 CSV 的连续指标最多输出六位小数，表内保留显示残差和从整数计数复算的精确差。",
        "",
        "[原始回执](../../runs/dispatch) · [逐班数据](episodes.csv) · [30 对差值](pairs.csv) · [汇总](summary.csv) · [区间](effects.csv) · [全部开发对照](development.csv) · [冻结清单](../../research/dispatch/freeze.json) · [限制和来源](../../research/dispatch/related.md)",
    ]
    lines += [
        "",
        "## 固定分母复核（事后敏感性分析）",
        "",
        "只取到第 720 秒已到期的订单，按任务首次完成去重。每个班次四种策略的订单编号集合完全相同。未到期订单即使提前完成也不加入分子或分母。此项不参与选策略，也不改变主比较。",
        "",
    ]
    for r in due:
        if r["reference"] == "fixed4":
            lines.append(
                f"- {r['scene']} 对固定四次为 {r['primary_pct']:.2f}% 对 {r['other_pct']:.2f}%，差 {interval(r)} 个百分点。"
            )
    lines += [
        "",
        "[分母和按时订单 ID](due-orders.csv) · [固定分母区间](due-effects.csv)",
        "",
        "## 失败与成本分布",
        "",
    ]
    for sc in SCENARIOS:
        a = {
            r["seed"]: r
            for r in raw
            if r["split"] == "test" and r["scene"] == sc and r["method"] == primary
        }
        b = {
            r["seed"]: r
            for r in raw
            if r["split"] == "test" and r["scene"] == sc and r["method"] == "fixed4"
        }
        losses = [s for s in TEST if a[s]["service_level"] < b[s]["service_level"]]
        costly = [s for s in TEST if a[s]["branches"] > b[s]["branches"]]

        def names(ids):
            return "、".join(map(str, ids)) or "无"

        med = [median(r["wall_s"] for r in group.values()) for group in (a, b)]
        extra = f"用更多模拟分支的班次为 {names(costly)}。" if costly else "没有一个班次用更多模拟分支。"
        lines.append(
            f"- {sc} 低于固定四次的班次为 {names(losses)}。{extra}整班耗时中位数为 {med[0]:.2f} 秒对 {med[1]:.2f} 秒。"
        )
    lines += [
        "",
        (
            "固定上限只适用于两种前瞻策略。Peak 的固定四次有大量仅剩一台候选的决策，全部决策的 P50 很低。只看发生模拟的决策，固定四次 P50/P95 为 "
            f"{g['Peak', 'fixed4']['sim_p50_ms']:.2f}/{g['Peak', 'fixed4']['sim_p95_ms']:.2f} 毫秒，AisleGuard 为 {current['sim_p50_ms']:.2f}/{current['sim_p95_ms']:.2f} 毫秒。"
            "Tight 每班平均吞吐略低于固定四次，单看服务水平会漏掉这个代价。"
        ),
        "",
        "在 10 个开发班次上，固定门槛、独立复核、按需复核的 Peak 均值依次为 63.24%、76.98%、80.83%。正式评测只锁定一个版本，只能归因于整套规则。不能从这些结果单独断言早停贡献了多少正式收益，也没有测试固定整班总预算。",
    ]
    atomic(REPORT / "results.md", "\n".join(lines) + "\n")
    print(lines[3], len(raw), "verified rows")
