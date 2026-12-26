# AisleGuard · 本地验收

2026-12-26 UTC，本轮基于公开提交 c4b8078 整理，未向第三方投榜或发 PR。旧 AG-1 见 [AG-1.md](AG-1.md)。

| 项目 | 状态 | 证据 |
|---|---|---|
| 原项目 | 基线 36 项自动测试通过，冻结记录 1,920 条、分支 9,216 条复核通过 | [开工前记录](reports/dispatch/before.txt) |
| 开发与冻结 | 272 行，决策逻辑 `merge`，[公开冻结提交](https://github.com/hxli2005/AisleGuard/commit/44529f3d7ef96b514cec2ae21dc141be8402d866) | [开发矩阵](reports/dispatch/development.csv) · [锁](research/dispatch/freeze.json) |
| 公开评测 | 240/240 班，180/180 对照一致，Peak 74.9590%，Tight 90.0088% | [逐班结果](reports/dispatch/episodes.csv) · [配对区间](reports/dispatch/effects.csv) |
| 补充模型 | 38 个点，167 次调用，72 个有效决定、4 个校验拒绝。无明确正贡献 | [独立实验](reports/dispatch/model.md) |
| 演示 | 本地与断网各 51 项浏览器检查通过，旧界面另 34 项 | [演示](reports/dispatch/demo.html) · [浏览器验收](reports/dispatch/browser.json) |
| 独立复现 | 空缓存安装后，12 个开发班次的动作与非时间指标全部匹配 | [重建记录](reports/dispatch/clean-install.txt) |

开机演示只用 `make demo`。本地核验 `make dispatch-offline`。核验器不调用模型。没有待续正式班次或未决发送。已知局限包括单一布局、公开测试种子、模拟器重复完成事件和模型读取上限提示不清。新一轮如要改派单规则，应另定未参与本轮分析的测试集。

[最终验收输出](reports/acceptance-dispatch.txt)记录了全部 51 项测试、540,729 次公开动作重放和 57,558 次主策略证据复核。验收日志中的提交号与评审包摘要对应发布前本地副本。公开版保留相同的冻结源码、原始评测数据和数值结果。
