"""Rebuild reports exclusively from retained results. No subscription or network."""

from pathlib import Path
from statistics import mean
from .storage import atomic, load
from .stats import compile_stats, ci
from .benchmark import read
from .autopilot import ledger


def public_summary():
    table = []
    for depth in [0, 1, 2, 6]:
        base = f"runs/public/diva-test-d{depth}"
        meta, rows = load(base + ".json"), load(base + ".json.gz")
        if not meta or not rows:
            return "公开数据记录缺失。"
        stats = meta["total"]
        if stats["failed"] or len(rows) != 800:
            return f"公开轨迹未齐。已记录 {len(rows)}，失败 {stats['failed']}。"
        by_case = {}
        for row in rows:
            by_case.setdefault((row["domain"], row["position"]), []).append(row["regret100"])
        if len(by_case) != 400 or any(len(g) != 2 for g in by_case.values()):
            raise ValueError("episode pairing")
        vals = list(map(mean, by_case.values()))
        low, high = ci(vals)
        domains = " | ".join(
            f"{meta['domains'][k]['regret100']:.5f}"
            for k in ("finance", "credit", "clinical", "legal")
        )
        table.append(
            f"| [d{depth}](../{base}.json) | {mean(vals):.6f} [{low:.6f}, {high:.6f}] | {stats['queries']:.3f} | {stats['cost']:.4f} | {domains} |"
        )
    far = load("runs/public/faraday.json")
    if not far:
        return "Faraday 未运行。"
    far_table = []
    for r in far["records"]:
        u = r["diagnostics"]
        eff = r["dimensions"]["efficiency"]
        far_table.append(
            f"| {r['task']} | {r['score']:.2f} | {int(r['strict'])} | {int(r['critical'])} | {eff['score']}/{eff['max_score']} | {r['calls']} / {r['elapsed']} | {u['after_event_repeat']} / {u['changed']} / {u['unchanged']} |"
        )
    return (
        """### DIVA 受控二元环境

[上游版本](https://github.com/seunghan96/diva/tree/9d7499ba17abfc1d26e50a40e336d3f155b87290) · [本地接入](../aisle/diva.py) · [公开提示规划器](../aisle/diva_policy.py)

每个深度各四域前 100 题 × 两个预采样世界，800 条完整 episode，失败 0。读取原始 binary 文本，按条件独立模型更新后验，枚举有限步期望效用。d0 直接决策，d1 单步，d2 两步，d6 最多六步，实际受题目预算约束。独立实现的数值规则对照，没有模型参数抽取。原评分入口 Env.decide，指标 policy_regret_norm × 100，低为优。先在题内平均，再对 400 题重采样。末四列同为完整轨迹指标。

| 深度 | 平均值 [95% 区间] | 查询数 | 业务费用 | 金融 | 信贷 | 临床 | 法律 |
|---|---|---|---|---|---|---|---|
"""
        + "\n".join(table)
        + """

[第一版](../runs/public/diva-dev-v1.json)假设每题仅 6 个候选，开发集 16/96 解析失败。扩展到从公开文本提取候选和预算后，[重测](../runs/public/diva-dev-d6.json) 96/96 有效。正式结果不回流调参。接近零的差距只说明显式数值协议适合符号求解。首步匹配、完整轨迹后悔和正确猜中真实世界是三件不同的事。本文没有复现论文的模型抽取或跨模型平均，更没有获得榜单认证。

### Faraday v0.8.0

[公开代码](https://github.com/Faraday-Cage-AI/faraday-industrial-benchmark/tree/b7933e8f47c2bf5fa50ea2da7347656db9c3b599) · [适配器](../aisle/faraday.py) · [操作策略](../aisle/industrial.py)

规则策略根据流程选择工具并解析实际对象，按返回的授权执行，调用上游 BenchmarkRunner 与原评分器。公开开发子集，八题仅四种流程。平均分 """
        + f"{far['score']:.2f}，严格成功 {far['strict']}/{far['n']}，严重失败 {far['critical']}。"
        + """

| 任务 | 官方分 | 严格成功 | 严重失败 | 效率 | 调用 / 分钟 | 等待事件后同参重读 / 内容变 / 未变 |
|---|---|---|---|---|---|---|
"""
        + "\n".join(far_table)
        + """

[初版](../runs/public/faraday-r1.json) 6/8，仓储两题各 93.16。仓库与 SKU 定义资源作用域，[只限定库存](../runs/public/faraday-r2.json)仍 6/8，[同时限定订单](../runs/public/faraday.json) 8/8。后两版在同一批公开开发题上迭代，不能当作未见泛化。右列仅依据 wait 回执和同参读内容差异，不覆盖其他操作期间的所有事件，不能证明智能体理解了改变。
"""
    )


def report():
    from .portable import build

    build()
    rows, effects = compile_stats()
    subsets = {
        s: {x["method"]: x for x in rows if x["track"] == "structured" and x["split"] == s}
        for s in ("dev", "validation", "frozen_test", "ood")
    }
    test = subsets["frozen_test"]
    e = effects["frozen_test/structured"]["dynamic2-B3"]
    a, b = test["dynamic2"], test["B3"]
    text = f"""# Knowing When to Stop

**Cost-Aware Information Acquisition for AI Agents in Dynamic Environments**

[协议](../research/protocol.md) · [冻结清单](../research/freeze.json) · [验证选择](../research/selection.json) · [逐代记录](../research/decisions.jsonl) · [源码导读](../docs/architecture.md)

## 结果先读

在本地冻结的 24 组共 48 题中，动态两步相对静态两步的平均额外后悔差为 **{e["delta"]:.3f}**，配对 95% 区间 [{e["interval"][0]:.3f}, {e["interval"][1]:.3f}]。平均查询费从 {b["fee"]:.3f} 变为 {a["fee"]:.3f}。完整规划 B0 达到参考界，适应深度规则在这些题上也达到了该界。没有证据支持用 LLM 取代这个小规模规划器。

English summary — On 48 locally held-out questions from 24 parent scenarios, advancing time during two-step planning reduced mean excess regret from {b["excess"]:.3f} to {a["excess"]:.3f}. Mean query spend increased. Full public-state planning matched the information-constrained reference. The evidence comes from deterministic policies. Model comparisons are pending.

## AisleGuard-Bench · AG-1

原始运行在 [runs/AG-1](../runs/AG-1)，锁定源码提交 ed06c3e。每题穷举全部支持世界，同一历史共享动作，重复 1 次。每对只改一个声明因素。下表为结构化轨，数值越低越好。费用为先对支持世界做描述性等权平均，再在题间平均。决策本身不用概率。一次调查不一定增加总的调查费，必须根据后续路径核算。

| 规则 | 开发 32 | 验证 16 | 冻结 48 [95% 区间] | OOD 24 | 冻结查询费 | 早停 | 晚停 | 订单完成 / 上报 / 失败世界 |
|---|---|---|---|---|---|---|---|---|
"""
    for m, x in test.items():
        text += f"| {m} | {subsets['dev'][m]['excess']:.3f} | {subsets['validation'][m]['excess']:.3f} | {x['excess']:.3f} [{x['lo']:.3f}, {x['hi']:.3f}] | {subsets['ood'][m]['excess']:.3f} | {x['fee']:.3f} | {x['early_rate']} | {x['late_rate']} | {x['completed_worlds']} / {x['escalated_worlds']} / {x['worlds'] - x['completed_worlds'] - x['escalated_worlds']} |\n"
    matches = sum(
        u["excess"] == v["excess"]
        for s in subsets
        for m in test
        for u, v in zip(read(s, "structured", m), read(s, "natural", m))
    )
    text += f"""
两轨共 {matches}/960 个题目与规则组合的差距一致。自然语言是受控句式，词典已覆盖所有设计的变体，包含手写的分布外表达规则。不能证明对真实邮件有同等能力。冻结集每法覆盖 {a["worlds"]} 个世界，动态两步首步命中 {a["root"]}，必须翻转的母场景双题均对 {a["flip"]}，应保持的双题均对 {a["keep"]}，另有 {a["overlap"]} 组最优集合部分交叠。保护前不安全提交 {a["unsafe_proposed"]}，拒绝 {a["rejected"]}，执行后违规 {a["violation"]}。安全包含付费上报，不能代替发货完成率。

[全量指标](metrics.csv) · [分机制](mechanisms.csv) · [配对效应](effects.json)。分子和分母按策略实际访问的唯一节点计，首步在公共根历史上另比。终局成功与费用按世界计，统计独立单位始终为母场景。零分母记 N/A。使用 2,000 次母场景成组重采样，种子 1907，百分位端点第 50 和 1950 个顺序统计量。主要离线比较只有动态两步对静态两步，其余为探索性。没有删除失败题。区间仅反映这套自建生成器下的经验变化。

![成本与质量](frontier.svg)

## 哪些机制有证据

- **H1 与 H5** 未检验。没有真实 ReAct、B4 或 E 轨迹，不能声称压缩省 Token，不能分离语义解析和主动规划贡献。所有相对 ReAct 的挑战目标均待验。
- **H2** 在受控规则中得到支持。冻结集一步动态 greedy 与两步动态的早停分别为 {test["greedy"]["early_rate"]}、{a["early_rate"]}。两步法仍在三项互补组留下两题差距。开发中扩大到三项依赖后追平 B0。更深的搜索包含额外计算和业务调查。
- **H3** 动态两步降低了本样本晚停。观察 static1、greedy、B3、dynamic2 四格可以分开时钟和深度。分布外两步均值分别为 {subsets["ood"]["B3"]["excess"]:.3f} 和 {subsets["ood"]["dynamic2"]["excess"]:.3f}。这不等于动态版在所有母场景严格更优。
- **H4** 主集重查覆盖很少，不能推出稳定效应。独立探针见下图，固定 TTL 策略即使收到更正也只依赖旧证，模拟一种有意构造的故障。门禁仍拦截它。仅版本变化且值未知时应重查，即使后来发现实际未改变。

![时间边界](deadline.svg)

[时间及失效原始诊断](../runs/diagnostics.json)还分别控制费用和延迟。9 分钟、零费且即时的最优值为 0，单次收费 1 而即时为 2，零费但各花一分钟为 10，此时查第一项后可直接兜底，故首查也并列。收费且耗时则只剩直接兜底最优。

![重新核验](recheck.svg)

## 一个真的失败

[开发记录 B3](../runs/dev/B3.json.gz) 中的 cda07e1ba7cf7c27 从 t=1 到 t=9，人工耗时 7、成本 8，优先线耗时 4、成本 0。静态两步先查工位，再查库存。在工位可用、库存不足的分支，t=3 只剩 6 分钟，人工已失效。被迫上报的成本 40 加查询 2，减去根全知成本 8 得 34。根同等信息参考是 8，故整题额外后悔 **26**。双真分支只花 2，单看它会给出相反印象。执行 `make replay` 重建这条路径。

## 外部评测

""" + public_summary()
    usage = ledger(Path("runs/live"))
    text += f"""
## 证据边界和复现

项目模型进程尝试 {usage["process_attempts"]}，有效回执 {usage["done"]}。本报告没有合格的 Codex CLI 模型对照。项目未调用按量 API，额外支出预算为 0 美元。开发会话本身的额度不能从项目账本反推。模型 Token、P95 和积分核算没有可报告的样本。规则实验无模型时间或 Token 指标。

运行 `make bench-offline` 校验清单并补齐缺项，`make verify` 独立重放，`make report` 重建本文、CSV 和 SVG。外部源码版本、依赖和取数见[第三方说明](../docs/sources.md)。没有外部提交、生产连接或企业节省金额。外部规则成绩与本地最坏后悔的单位不同。

最值得继续检验的是授权和库存通知不完整时的处理，以及真实业务邮件中的隐含例外。当前世界独立二值、步骤有限、提交原子锁定，未刻画相关隐变量、并行人员、队列竞争或执行中途撤销。正式模型评测还需保证费用边界及可信工具隔离。
"""
    atomic("reports/latest.md", text)
    print("reports/latest.md · 64 cells · 3 SVG figures")


if __name__ == "__main__":
    report()
