# AisleGuard · 高峰期机器人派单

**一次改派让眼前这单早了 2 秒，却让整班少了 3 单按时完成。** 从这笔真实模拟订单开始，先选车，再看系统如何判断，最后揭晓原快照的两种结局。

[下载单文件演示](https://github.com/hxli2005/AisleGuard/raw/refs/heads/main/reports/dispatch/demo.html) · [查看截图](output/playwright/dispatch.png) · [一页图解](output/pdf/AisleGuard-one-page.pdf) · [15 分钟学习](docs/dispatch/learn.md) · [实测报告](reports/dispatch/results.md) · [模型独立实验](reports/dispatch/model.md) · [English](docs/dispatch/abstract.md)

```bash
git clone https://github.com/hxli2005/AisleGuard.git
cd AisleGuard
make demo
```

已有本地副本时只需运行 `make demo`。打开终端打印的本地地址。只用 Python 3.11/3.12 和 make，不需要 Rust、模型登录或网络。端口占用时自动换一个。「原理实验」保留上一轮的四个交互案例。下载本仓库中的 HTML 后也可直接离线打开。

![可切换三维示意和原始节点的仓内复盘](output/playwright/dispatch.png)

## 它究竟改变什么

仓库给出默认派单建议。AisleGuard 只决定当前拣货任务交给哪台车。订单生成、路径、工作站、优先级、交通与计分均由 [WareMax v0.3.0](https://github.com/darg-labs/waremax/tree/91f61d78fabeaaf0fecad81b3af1d053a691293b) 负责。

1. **筛选。** 按预计取货时间看前 8 台车，保留默认委托。用两组重采样的未来挑出一台有希望的车。
2. **独立复核。** 换新样本，只比较这台车和默认建议。每组内两边接到相同的订单。
3. **停止。** 两对差值都高于 0.5 个百分点就改派，都未过线就保留。结果有分歧才继续，最多 8 对。预算不足或到上限时按均值和严格多数收尾。

[策略入口](dispatch/policy.py#L22) · [预算和抽样](dispatch/adapter.py) · [逐班评测](dispatch/bench.py#L53) · [事后回放](dispatch/replay.py)

## 同一决策上限下，高峰服务水平提高 21.26 个百分点

冻结前只用 2000–2009 选策略，公开测试为 1000–1029。每班先算按时完成数 ÷（已完成数 + 逾期未完成数），再等权平均。表中最后一列为对固定四次的双侧配对 95% t 区间。

| 模拟场景 | 最近车 | 默认 auction | 上游固定四次 | AisleGuard | 差值与区间，百分点 |
|---|---:|---:|---:|---:|---:|
| 高峰 Peak | 36.84% | 49.67% | 53.69% | **74.96%** | +21.26 [16.22, 26.31] |
| 较低负荷 Tight | 69.78% | 75.49% | 84.80% | **90.01%** | +5.21 [3.55, 6.87] |

- Peak 对固定四次 29 胜 1 负，班次 1003 落后 4.09 个百分点。模拟分支从 559,532 降至 431,784，总量少 22.83%，有 5 班用了更多分支。两者单点上限相同，整班实际开销不同。本机每班平均 42.38 秒，固定四次 105.33 秒，默认规则 0.25 秒。
- 按原生事件去重、再限定四种策略只比较同一批已到期的订单，高峰差仍为 +22.05 个百分点。此项为事后复核。Tight 的平均吞吐比固定四次少 3.17 单/小时。
- **整班成绩不依赖大模型。** 受测模型另做了 167 次真实 CLI 调用，38 个点按 20 班汇总。相对默认的完整历史版为 -0.93、证据摘要版为 -0.96 个百分点，区间都跨零。4 次超限读取未提交，保留原始回执。
- 截至 2026-12-26，这是在指定版本与信息边界下，超过[上游公开可复现基线](https://github.com/darg-labs/waremax/blob/91f61d78fabeaaf0fecad81b3af1d053a691293b/docs/baselines.md)的本机结果。没有官方排名、第三方盲测或真实仓库数据。预设写 15×15，实测内联构图为 5×5。商业背景和研究出处见[比较边界](research/dispatch/related.md)。

[30 对分数](reports/dispatch/pairs.csv) · [180 条对照核验](reports/dispatch/control-check.csv) · [正式回执](runs/dispatch/test) · [272 条开发回执](runs/dispatch/dev) · [冻结文件](research/dispatch/freeze.json) · [1,071 次单点回放](reports/dispatch/forks.csv)

## 复现

| 目的 | 命令 |
|---|---|
| 离线核对，包含旧项目 | `make dispatch-offline` |
| 安装上游并小跑 | `make dispatch-install` 后 `make dispatch-dev` |
| 核对冻结与正式单元，断点补缺 | `make dispatch-freeze dispatch-test` |
| 在独立目录重新模拟公开班次 | `make dispatch-reproduce JOBS=5` |
| 重建统计表、配对区间和离线页 | `make dispatch-report` |
| 核查原生事件、动作与抽样证据 | `make dispatch-check` |
| 验收桌面、手机与断网文件 | `make dispatch-browser` |

[完整操作与费用边界](docs/dispatch/reproduce.md) · [开发日志及淘汰方案](research/dispatch/development.md) · [60 秒讲稿与面试追问](docs/dispatch/interview.md) · [未发送的 #48 回复](docs/dispatch/issue-48-draft.md) · [运行状态](STATUS.md)

## 评审副本

`make dispatch-bundle` 生成本地 `output/review/AisleGuard-WareMax.zip`。它只含复核所需代码、逐班数据、模型动作回执、离线演示和教学材料。生成后自动解压并重算。没有凭据、实时模型执行器或外部发布步骤。完整仓库保留原服务与可选的新实验入口。

## 原理实验

[上轮 AG-1 项目说明](AG-1.md)保留查证时机、维修封道、证据失效和异常上报。原冻结文件、规则、原始成绩与默认预算保护独立保留。[原三策略回放](reports/replay.html)可以单独打开。
