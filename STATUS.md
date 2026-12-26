# AisleGuard · Offline accepted / CLI billing_blocked

36 项自动化测试和 34 项真实浏览器检查通过。可先打开 [三策略回放](reports/replay.html)。冻结集 48 题，静态两步、动态两步、完整规则的平均额外后悔分别为 0.958、0.250、0。额外扣费保障未核实，没有启动受测 Codex。

下一步是在费用条件核实后做受监测试跑。正式盲测另需可信工具隔离。

[干净归档验收](reports/acceptance.txt) · [公开代码快照](https://github.com/hxli2005/AisleGuard/commit/0cd88f97c8356165c61b344532672ab696bbcc97) · [浏览器证据](reports/browser.json) · [15 分钟速读](docs/learn.md) · [面试和简历](docs/interview.md)

研究结果保留了被淘汰的静态前瞻、三前提失败、两版公开解析器和三版工业流程策略。没有部署、投榜或真实业务操作。可选 InventoryBench 未启动。

- 最近更新 2026-12-25T18:04:46+00:00
- 运行状态 billing_blocked，项目模型请求 0，额外支出预算 0 USD
- 演示 `make demo`，检查 `make verify`，报告 `make report`
- 仅在账户持有人核实无任何额外抵扣渠道后主动执行 `AISLEGUARD_NO_OVERAGE_CONFIRMED=yes make resume`
- [实验报告](reports/latest.md) · [版本记录](research/decisions.jsonl) · [账本](runs/manifest.json)
