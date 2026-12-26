# 比较边界与方法出处

- [WareMax #48](https://github.com/darg-labs/waremax/issues/48) 已提出改派门槛和增加未来样本数，原作者的[局限说明](https://github.com/darg-labs/waremax/blob/91f61d78fabeaaf0fecad81b3af1d053a691293b/docs/headroom.md#limitations)给出这一猜想。固定四次完整复用 [RolloutPolicy.act](https://github.com/darg-labs/waremax/blob/91f61d78fabeaaf0fecad81b3af1d053a691293b/crates/waremax-gym/python/waremax_gym/rollout.py)，按[评分实现](https://github.com/darg-labs/waremax/blob/91f61d78fabeaaf0fecad81b3af1d053a691293b/crates/waremax-gym/python/waremax_gym/evaluation.py)建场景。上游 #72 已讨论同轮重复指派，#64 公开征集在其他架构上的复现。我们不改 action mask、车队、订单生成或引擎。
- [Dimitrakakis 与 Lagoudakis](https://arxiv.org/abs/0805.2015)研究按状态区分难度、减少 rollout 采样。这里没有训练、状态网格或跨决策累积统计。用独立的配对采样复核单台车，在固定单次预算下观察班末结果。重复查看后按启发式门槛决策，不给单个动作贴置信保证。
- [Rust rollout 实现](https://github.com/darg-labs/waremax/blob/91f61d78fabeaaf0fecad81b3af1d053a691293b/crates/waremax-rl/src/rollout.rs#L264-L309) 对同批候选用共同随机数。第 0 批的基键为 seed × 1000003 + 决策序号。后续每批只请求一组，将批号左移 48 位再与基键异或，避免取到下一决策的样本。按上游的混合函数检查展开后的种子不重用。重采样保留已经排入事件队列的安排，例如下一单到达时刻。
- [上游基线](https://github.com/darg-labs/waremax/blob/91f61d78fabeaaf0fecad81b3af1d053a691293b/docs/baselines.md)含真实未来可见的 oracle，信息权限不相同，不能作为可比部署方法。短程 PPO 和其他已列启发式均值低于固定四次。只和有相同版本、种子、主指标、可见信息且能复查的公开方法比较。引用“领先”均需明确比较集和实际成本。
- [极智嘉的 RMS 介绍](https://www.geekplus.com/resources/news/geekplus_rms_upgrade?hs_amp=true)提供任务分配的业务参照。[极智嘉与马士基韩国合作](https://www.geekplus.com/resources/news/maersk_geekplus_mou)仅用于说明场景。没有企业系统、运营数据、算法复刻、节省金额或企业背书。
- [OpenAI 账户说明](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business)区分套餐、个人余额与自动购买。模型运行条件见[实验协议](model-protocol.md)。

## 公开方法复核

2026-12-26 UTC 03:14 和 04:20 两次查询的[开工记录](upstream-start.json)与[定稿记录](upstream-finish.json)一致，上游默认分支 HEAD 为 91f61d78，最新 [release](https://github.com/darg-labs/waremax/releases/tag/v0.3.0) 为 v0.3.0。API 共返回 80 个 Issue/PR 编号，其中 26 个 PR。#48 没有回复，PR 未见新的实测方法。所列一个公开 fork 的 HEAD 为 abaa4fd，是上游祖先版本。按场景全名、rollout、auction、service level 和 benchmark 检索公开结果，未找到比固定四次更强且符合本协议的已公布方法。查阅范围不覆盖未公开工作，也没有官方排行榜。

本文中的领先只指这次本地复现对上述有可查数据的方法。本仓库提供可复核的实验记录，未投榜，暂无第三方独立复测。上游预计取货时间为直线距离除以最大速度，不是包含交通与工位的承诺时间。
