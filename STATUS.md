# AisleGuard · P1.4 / public adapters

DIVA、Faraday CLI 客户端已用离线合约测试，官方规则复跑结果一致。34 项单元与集成测试、30 项真实浏览器检查通过。

后续工作为在独立干净目录重建并验证。

- 最近更新 2026-12-25T17:58:29+00:00
- 运行状态 billing_blocked，项目模型请求 0，额外支出预算 0 USD
- 演示 `make demo`，检查 `make verify`，报告 `make report`
- 仅在账户持有人核实无任何额外抵扣渠道后主动执行 `AISLEGUARD_NO_OVERAGE_CONFIRMED=yes make resume`
- [实验报告](reports/latest.md) · [版本记录](research/decisions.jsonl) · [账本](runs/manifest.json)
