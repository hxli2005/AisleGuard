# AisleGuard · Offline accepted / CLI billing_blocked

36 项自动化测试和 34 项真实浏览器检查通过。可先打开 [三策略回放](reports/replay.html)。冻结集 48 题，静态两步、动态两步、完整规则的平均额外后悔分别为 0.958、0.250、0。额外扣费保障未核实，没有启动受测 Codex。

后续工作为在费用边界核实后执行受监测试跑。正式盲测另需可信工具隔离。

- 最近更新 2026-12-25T18:04:46+00:00
- 运行状态 billing_blocked，项目模型请求 0，额外支出预算 0 USD
- 演示 `make demo`，检查 `make verify`，报告 `make report`
- 仅在账户持有人核实无任何额外抵扣渠道后主动执行 `AISLEGUARD_NO_OVERAGE_CONFIRMED=yes make resume`
- [实验报告](reports/latest.md) · [版本记录](research/decisions.jsonl) · [账本](runs/manifest.json)
