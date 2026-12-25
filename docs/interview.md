# AisleGuard 演示、答辩和简历

[15 分钟速读](learn.md) · [研究报告](../reports/latest.md) · [实例代码](../aisle/stories.py)

以下是讲解项目时可使用的表述。先亲手按步骤运行，面试中说明 Codex 辅助开发与本人核验的范围。

## 中文 90 秒演示

**0–25 秒**　现在有一批货要发车。自动线只要 6 分钟，但得同时确认库存和工位。人工要 8 分钟，多花 10 个成本单位。每次查证花 1 分钟和 1 个单位。我先把时限调成 10 分钟。注意这里的 XY 是演示者看到的世界，点开输入，决策端还不知道答案。

**25–50 秒**　第一步确认库存够，第二步发现工位不可用。还剩整整 8 分钟，人工刚好能完成。现在把截止时间提前 1 分钟。系统直接走人工。因为如果等到第二次核验才知道工位不可用，就只剩 7 分钟。单次查询的信息没变，能采取的行动变了。

**50–75 秒**　再看维修封道。地图显示的是绕开关闭巷道并回到起点的实际路线。点 A11，唯一货位不可达。点单步，原先更短的路线受补货限制，建议转到 A09。决策端没有查无关的联系人。

**75–90 秒**　最后注入质检撤权。失效的证据留在记录里，备用方案也要重新检查。没有合法方案时只能请求改期，系统不会自己批准。这些都是可重放的教学模拟。

## 中文 3 分钟技术答辩

**第一分钟，问题定义。** 我关心一件和传统检索略有不同的事。多读一条证据有机会改变决定，但调查要占用已经很紧的执行窗口。我的状态包括截止时间、剩余调查费、可用步数、证据及其依赖。每条证据保留来源、适用范围、采样时刻、接收时刻与有效条件。查证先取快照，期间发生更新，再交付结果。接收时间更晚，事实仍可能更旧。提交时中立保护层核对硬条件和证据引用，只接受或拒绝。未知值不会被当成否定，也不会被当成许可。

**第二分钟，怎样证明。** 没有可信概率时，先保证每个可能世界合法，再最小化相对各世界起点全知解的最坏额外费用。全知解知道库存，但不能跳过强制审批。相同的可见历史必须共用一次决定。评测器把调查后的结果分组，对不同分支取最坏，对动作取最好。另一个程序真正枚举全部 74 棵最小策略树，还用随机小题交叉核对。运行时规则独立做损失阈值的可行性搜索，不能导入评测器。模型接口一次只允许一个结构化提议，不能访问答案。

**第三分钟，证据与局限。** 自建数据有 60 个母场景，每组一对反事实题。主测试留出 24 组，重采样以母场景为单位。固定两步前瞻，动态版本平均额外后悔 0.250，静态版本 0.958，但动态版本的查询支出更高。两步也会错过三个前提互补的方案。增加搜索深度后与完整规则在这批题上都达到参考界。还有两个外部检查，一项用公开概率文本和原始评分器，另一项用工业工具与审批流程。它们测的是规则系统。账户额外扣费条件没有核实，因此真实模型还没跑。我不能说模型打过了强规划器。下一项有价值的研究是用同一个模型比较语义抽取和主动规划，尤其看非标准交班消息中的否定、撤回和范围。

## English · 60 seconds

AisleGuard asks when a warehouse operator should stop collecting information. Picture a truck leaving in ten minutes. An automated line takes six minutes but needs two confirmations. A manual fallback takes eight. Each check consumes a minute. With ten minutes left, even a negative second answer leaves enough time for the fallback. With nine minutes left, it can be too late.

The workbench lets you change the deadline, close an aisle, or revoke a permit. Each decision links back to the evidence available at that moment. An independent evaluator checks the worst branch across all possible worlds. On our small synthetic benchmark, full deterministic planning matched that reference. The project also includes a structured model interface, but live model comparisons are pending. The current results support a claim about decision timing, not a claim of model superiority.

## English · 2 minutes

An outbound wave has a deadline, a limited inspection budget, and several ways to complete the work. The interesting question is whether one more check can change the decision while there is still time to act.

Consider a fast line that needs both stock and station availability. Checking just one condition may be useless, yet the two together could unlock a much cheaper plan. If the second answer arrives too late, the manual option disappears. This makes both the depth of lookahead and the simulated clock important.

AisleGuard separates three things. The simulator owns the hidden state. A single decision policy receives a serialized public history. An independent evaluator groups worlds that are indistinguishable from that history. The policy must make the same decision in each of those worlds. The evaluator compares total cost against the best legal action with perfect information at the starting time, then measures the gap to the best policy with the same information access.

The local benchmark contains sixty pairs of synthetic scenarios. On twenty-four held-out pairs, two-step planning with a moving clock reduced mean excess regret from about zero point nine six to zero point two five. It also spent more on checks. Full deterministic planning matched the reference. The controlled language track is deliberately narrow, so these results cannot tell us how well the system would understand a real shift handover.

The interface supports evidence inspection, branch replay, and proposed deadline changes that require human approval. Public benchmark adapters use upstream scoring code. Live model comparisons are pending because the account’s billing safeguards could not be established. I would test whether a model adds value in interpreting messy instructions before trusting it to choose the next operational action.

## 24 个递进追问

| 问题 | 回答与核对位置 |
|---|---|
| 1. 为什么需要 LLM？ | 在现有结构化小题中没有证明需要。它可能帮助理解业务歧义、提取依赖和提出澄清问题。比较 B4 与 E 才能区分角色。[模型分组](../aisle/agent.py) |
| 2. 为什么不直接用动态规划？ | 模型小且完整时应该优先用确定性规划。开放场景的难点是把业务消息正确建模和控制组合规模。[规则规划器](../aisle/planning.py) |
| 3. 怎么证明没有偷答案？ | 只交付公开序列化数据，运行时禁止导入环境与参考器，检查每步输入和同历史共享。仍是本地自建评测。[测试](../tests/test_protocol.py) |
| 4. 全部查完不好吗？ | 时钟真实前进。冻结集 all 有 106/329 个严格应停节点继续调查。看[指标表](../reports/metrics.csv)。 |
| 5. 目标为何翻转？ | 最坏总成本看最贵分支，直接人工 10 比两步 12 低。后悔还会扣掉每个世界本就避不开的成本。[金标准](benchmark.md) |
| 6. 何为互补？ | 知道 X 真仍不足以启动自动线，两项都真才改变可执行集合。看 10 分钟首步与只查一步。 |
| 7. 9 分钟是否绝不能查？ | 金标准收费 1 时直接停最优。若调查免费、只查一次再人工，则与直接人工并列。[对照](../runs/diagnostics.json) |
| 8. 最差分支如何定位？ | 逐世界重放，取总成本减各自起点全知成本的最大值。命令 make replay 重建成本 42 的分支。 |
| 9. 74 从哪里来？ | 无变量时两个叶子，一个变量有 2+2² 个选择，两个变量有 2+2×6² 棵树。[枚举](../aisle/gold.py) |
| 10. 同一世界要输出同一动作吗？ | 约束的是同一可见历史。世界不同但观察相同，也不能各抽一次模型答案。[评测循环](../aisle/evaluation.py) |
| 11. 先验概率怎么选？ | 本地不设概率，比较最坏分支。DIVA 数值轨明示概率，使用贝叶斯后验和期望效用。[数值规划](../aisle/diva_policy.py) |
| 12. 为什么不在每步重算全知参考？ | 会把错过的低成本机会从历史抹去。全知根成本固定，局部求解只更新可区分世界集合。 |
| 13. 过期与冲突怎样处置？ | 版本窗口或 TTL 使旧证据失效，原始值保留。质检范围只认正式 QA，更正必须同一作用域。来源冲突有独立规则测试，主集不含任意邮件解析。[解析](../aisle/language.py) |
| 14. 同版本改备注和撤许可一样吗？ | 有字段差异时备注不影响硬前提，撤权阻断依赖方案。只知道版本变化时不能断言无害。[事件](../aisle/environment.py) |
| 15. 模拟能否免费探测库存？ | 只能用被引用的事实和显式假设，两种隐藏世界同输入得到同样模拟结果。[合约测试](../tests/test_stories.py) |
| 16. 怎么避免永远上报？ | 计上报成本，单报完成、上报、无依据上报与审批。即使无硬违规也可能订单覆盖不足。 |
| 17. 为何提议加 3 分钟？ | 默认截止 4 分钟，备用线用 7 分钟，+1 不够，+3 可行，+5 过大。自动线尚缺审批。 |
| 18. 路径如何验证？ | 路线必须从仓门出发并返回，逐边检查横通道和关闭巷道，按货位去重累计数量。[路线](../aisle/warehouse.py) |
| 19. 如何避免滥用自建题？ | 固定生成器、配对、划分、主对照和评分，隔离测试反馈，再用公开场景检查。仍不能消除设计者偏差。[协议](../research/protocol.md) |
| 20. 区间怎么计算？ | 先求每对的平均差，再有放回抽取 24 个母场景，重复 2,000 次。把世界当独立样本会夸大精度。[统计](../aisle/stats.py) |
| 21. 没打过基线学到什么？ | 如果 B0 达界，优先考虑简洁的确定性系统。研究问题转向模型能否低成本恢复正确业务语义。 |
| 22. Faraday 满分证明了什么？ | 仅证明第三版规则在反复观察的八个公开开发任务上满足原评分。首版仓储题只有 93.16。[三版结果](../reports/latest.md) |
| 23. 怎样保护订阅和隐私？ | 账单边界不明即阻断，清理子进程环境，用只读官方额度接口，保存状态与可见用量，丢弃内部事件流。[执行器](../aisle/runner.py) |
| 24. 哪一步最容易误解？ | 端点时钟。t=6 采集，t=7 收到，事件在 t=7 发生时旧快照仍可为真，却不能作为当前授权。[回归](../tests/test_engine.py) |

## 简历可选表述

按本人实际参与范围使用，保留 Codex 辅助说明。以下都没有写入模型得分、客户节省或上线经历。

**中文 · 工程**　AisleGuard（Codex 辅助开发）｜本地仓储决策模拟工作台，支持散存拣货路径计算、库存与许可变更、提交前证据校验、分支回放及双语交班导出。

**中文 · 研究**　AisleGuard（Codex 辅助研究原型）｜自建 60 组反事实仓储场景，比较静态与动态信息获取策略，使用独立穷举、有限时域递推和母场景配对重采样验证停止决策。

**English · Engineering**　AisleGuard, a Codex-assisted warehouse simulation workbench with scattered-storage routing, evidence-aware commit checks, event replay and bilingual handovers.

**English · Research**　AisleGuard, a Codex-assisted study of information acquisition across 60 paired synthetic scenarios, with exhaustive policy checks, a finite-horizon reference solver and paired bootstrap analysis.

**无数字研究版**　基于合成仓储场景的 Codex 辅助研究原型，探索查询时延与证据过期如何改变安全停止条件，提供独立参考求解与可复盘的规则对照。

**English, no metrics**　Codex-assisted research prototype examining how inspection latency and stale evidence change stopping decisions, using synthetic warehouse cases and independently scored rule baselines.
