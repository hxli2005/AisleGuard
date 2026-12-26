# AG-1 · 原理实验与上一轮研究

> 本页保留上一轮记录，模型与费用状态仅指 AG-1。运行 `make demo` 后选择「原理实验」。本轮见 [WareMax 派单](README.md)。


**基于证据的仓储运营决策智能体**　出库前多查一分钟，可能让最后一条可靠路径来不及执行。

[一分钟回放截图](output/playwright/replay.png) · [下载离线回放](https://github.com/hxli2005/AisleGuard/raw/refs/heads/main/reports/replay.html) · [15 分钟速读](docs/learn.md) · [实验报告](reports/latest.md) · [运行状态](STATUS.md) · [English](docs/english.md)

```bash
git clone https://github.com/hxli2005/AisleGuard.git
cd AisleGuard
make demo
```

需 Python 3.11 或 3.12 和 make。已有本地副本时，在仓库根目录运行 `make demo` 即可。首次自动创建局部环境，无需下载包或登录。在浏览器中打开终端打印的地址，默认是 `http://127.0.0.1:8765/index.html`。也可以直接下载 [replay.html](reports/replay.html)，用浏览器打开单文件回放。没有 make 时，使用 `python3.12 -m aisle.server`。只监听回环地址，按 Ctrl+C 结束。端口占用时用 `make demo PORT=8766`。

**用一分钟看懂停止决策。** 保留默认世界 XY=10，点三次「单步」。先确认库存，再发现工位不可用，刚好留出 8 分钟走人工。把时限从 10 拖到 9，第一步变成直接走人工。此时选 B3 再走两步，看看错误地冻结调查时钟会丢掉什么。改变设置会新建运行，原分支可在「运行设置」找回。

![实测工作台 · 合成散存仓，维修封道路线由图搜索得到](output/playwright/route.png)

## 能审计哪些决定

| 演示 | 操作 | 现场核对 |
|---|---|---|
| [查证时机](output/playwright/gold.png) | 改时限、费用、世界或优化目标 | 最坏后悔 2 与 10 的翻转，复盘全部四个世界 |
| 维修封道 | 点 A10 与 A11，再看补货回执 | 行走距离、不可达货位、替代路线。可选两个真实 SPRP-SS 算例 |
| [证据失效](output/playwright/compact.png) | 单步后依次注入备注、占用、撤权 | 主货位、备用批次、隔离批次。点证据可见采样时刻与来源 |
| 异常上报 | 查看完成窗口，确认建议并导出 Markdown | 截止 4 分钟时请求延后 3 分钟，仍需主管批准 |

工作台运行可复现的单策略规则。选择「查看 Agent 输入」对照观察者真值。回放使用内存中的回执，导入 JSON 时在本机重建并核对。实时模型只通过独立 CLI，网页没有可触发推理的端点。「运行设置」可只读观察终端试跑，当前没有真实模型回执。

## 实验给出的回答

**Knowing When to Stop: Cost-Aware Information Acquisition for AI Agents in Dynamic Environments**

[自建 AG-1](docs/benchmark.md) 共 60 个母场景、120 道反事实题，结构化和受控自然语言各呈现一次。冻结测试 24 组 48 题，每题展开全部支持世界。静态两步平均额外后悔 0.958，动态两步 0.250，配对差 −0.708，95% 母场景重采样区间 [−1.458, −0.083]。平均业务查询费也从 1.146 增到 1.323。完整规则规划器 B0 达到参考界。仅由这些实验，无法证明 LLM 带来增益。

| 来源 | 已验证 | 使用边界 |
|---|---|---|
| [冻结轨迹](runs/AG-1) | 8 个规则 × 两轨 × 120 题，1,920 条可复盘记录 | 同题不同呈现与世界不能增加独立样本数 |
| [DIVA](runs/public/diva-test-d6.json) | 四个规划深度各 800 条正式公开轨迹，原评分器 | 公开数值文本解析与贝叶斯规划，没有模型抽取 |
| [Faraday](runs/public/faraday.json) | v0.8.0 四类八题，公开迭代 6/8 → 6/8 → 8/8 严格成功 | 同一公开开发子集，不能外推到 249 项或实际运营 |
| [SPRP-SS](runs/public/sprp.json) | 两个原始单区块案例路线 32、52，与上游结果一致 | 计量为距离，封道、时间和费用为合成扩展 |
| [Codex CLI](aisle/autopilot.py) | 结构化动作、费用停机、中断恢复和协议测试 | 项目真实模型调用 0 次。账户超额保护未核实，正式盲测隔离也未获证明 |

![冻结集的查询费用与平均额外后悔](reports/frontier.svg)

## 一个决策循环

```mermaid
flowchart LR
  W[隐藏世界与事件] --> T[受限工具和原子提交]
  T -->|局部回执| S[公开时钟与证据]
  S -->|序列化| A[单个决策策略]
  A -->|一次只提一个动作| T
  T --> L[轨迹]
  L --> U[本地复盘与导出]
  W --> J[独立参考与判分]
  L --> J
  J --> R[研究报告]
```

[从需求走读源码](docs/architecture.md) · [手算、评分与防泄漏](docs/benchmark.md) · [公开资料与授权](docs/sources.md) · [面试和双语简历](docs/interview.md)

## 复现

| 命令 | 作用 |
|---|---|
| `make setup`、`make gold`、`make test` | 创建项目环境、穷举 74 树、快速测试 |
| `make verify` | 测试、冻结校验、逐世界重放、9,216 条分支复算、公开结果与文档链接检查 |
| `make bench-offline` | 依据清单补齐缺失的规则评测单元，已有完整记录只校验重放 |
| `make report`、`make replay` | 从记录重建 [报告](reports/latest.md) 与三幅图，重放一次真实策略失败及修复 |
| `make verify-archive` | 对本地 Git HEAD 建立临时干净副本，验证离线启动与报告哈希，保存[完整验收记录](reports/acceptance.txt) |
| `make browser` | Chrome 实测三种布局，需 Node 与首次 npm 联网。结果见 [browser.json](reports/browser.json) |
| `make upstream` 后 `make sprp faraday diva` | 可选。安装局部 NumPy 并核验锁定上游，再用原评分器运行，需网络、uv、curl |
| `make status`、`make cost`、`make preview` | 无推理检查账本及候选顺序 |
| `make preflight` | 官方登录和只读额度检查，无推理 |
| `make autopilot`、`make stop`、`make resume` | 单独的订阅实验，停止标记跨进程保留。先读[费用与隔离](docs/architecture.md#费用与隔离) |

原始本地日志沿用发布前的提交号。公开历史已移除个人任务书与订阅用量记录，评测代码和样本保持一致。可查看 [AG-1 冻结提交](https://github.com/hxli2005/AisleGuard/commit/71014eb752f579a9e237751aa5a054357efa1892) 与[发布快照](https://github.com/hxli2005/AisleGuard/commit/0cd88f97c8356165c61b344532672ab696bbcc97)。

项目是教学与研究模拟，未接入任何企业内部系统，无生产数据、真实成本节省或企业背书。没有为项目代选公开发行许可证。
