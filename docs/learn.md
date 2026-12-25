# 从第一次打开到能独立修改

[首页](../README.md) · [源码图解](architecture.md) · [评测规范](benchmark.md) · [面试训练](interview.md)

## 15 分钟速读

**0–3 分钟**　执行 `make demo`。保留 XY=10。X 是库存足够，Y 是工位可用。它们是两件不同的事。点「查看 Agent 输入」，确认世界只在观察者一侧。点一次单步，看 E1 的采样与到达时刻。

**3–6 分钟**　再点两次。t=2 时库存够、工位不可用，人工用 8 分钟，恰在截止时完成，付 12。起点知道真值的人也得付 10，多付的是两次调查。把截止改为 9，观察建议如何改变。选 B3 亲手制造失败。

**6–9 分钟**　选「维修封道」，预览 A10 与 A11，分别看距离和不可达原因。通道是否可用原本未知，查后再改方案。选择「证据失效」，单步后注入撤权。点失效证据，解释为什么知道的东西也会变回不适用。

**9–12 分钟**　另开终端执行 `make replay`。找到成本 42 的分支，解释 42 减 8 等于 34，而整题差距是 34 减 8 等于 26。两次减 8 的含义不同，第一次是这个世界的全知成本，第二次是整道题同等信息的参考值。

**12–15 分钟**　看[实验表](../reports/latest.md)。闭上页面，说出最重要的反证。完整规则规划已经能解这些结构化小题，LLM 的语义贡献必须另外证明。阅读[面试第 1–5 题](interview.md)。

## 实践课 1 · 30 分钟　从订单到发车

**为什么**　订单 order 包含 SKU 和数量，SKU 标识商品规格，货位 bin 标识具体位置。一个 SKU 可分散在多个货位。一个波次 wave 把若干订单组织成可共同执行的拣货任务。拣货 picking 取走库存，补货 replenishment 可能占用巷道。仓储管理系统 WMS 的可用数量还要扣除预留和冻结 hold。装车截止 cutoff 限制整个波次的完成时刻。

**怎么做**　读 [warehouse.teaching、route 与 validate](../aisle/warehouse.py)。把一个货位画成三元组「巷道，格号，可取件数」。按地图走一遍，从底部出发，只允许上下横通道换巷。解释为什么封 A11 会阻断 M9。把 96 距离单位换成 8 分钟，再加 3 分钟拣取和 1 分钟排队。

**动手与验证**　在根目录跑以下独立小实验，不改变冻结资产。

```bash
.venv/bin/python - <<'PY'
from aisle.warehouse import teaching, route
w = teaching()
print(route(w, [2])['distance'])
w['demand']['R4'] = 5
print(route(w))
PY
```

应先看到 96，再看到 None。全部 R4 只有四件。**面试追问**　为什么不能从最近的货位一路贪心？选择散存位置会改变整条返程，局部最近可能导致额外回头路。

## 实践课 2 · 45 分钟　看懂一次 Agent 循环

**为什么**　把真值和可见状态分开，才能问出调查到底带来了什么。

**怎么做**　读 [stories.replay_story](../aisle/stories.py) → [policies.rule](../aisle/policies.py) → [tools.validate](../aisle/tools.py) → [environment.execute](../aisle/environment.py)。手画一个小表，每行写模拟时间、余额、有效证据、候选项和动作。第一次交互传给策略的是字符串，不含世界字典。

**动手与验证**　将观察者改成 11，再改成 10。两次第一步应一致，X 返回后的第二步也应一致，直到 Y 读到不同值才分叉。用「手动选择动作」在未查证时提交自动线，即使真实世界是 11 仍应拒绝。运行 `.venv/bin/python -m unittest tests.test_stories -v`。

**面试追问**　为什么要记录提交前提议？如果保护层永远拒绝危险操作，只报执行后违规会掩盖模型错误。

## 实践课 3 · 60 分钟　手算查询价值

**为什么**　单独查 X 仍无法证明自动线，这就是信息互补性。只考虑一个正面结果会忽略最坏分支。

**怎么做**　读 [gold.replay](../aisle/gold.py)。用 00、01、10、11 四列分别写出人工、查一次、两步策略的成本，再逐列减根全知成本。查一次即停使最坏值从 10 升到 11，两步却可降到 2。9 分钟时用红笔圈出 X 真、Y 假的分支。

**动手与验证**　运行 `.venv/bin/python -m aisle.gold --fee 5`，核对 10 分钟三个并列首动作。再执行 `.venv/bin/python -m aisle.gold --objective cost`，两种时限都应直接走人工。把费用改成 6 也应停止。

**面试追问**　免费信息为什么还会失去价值？若完全即时且可忽略，理性最优不会变差。免费但耗时会挤掉执行窗口，模型误用信息则是另一种损失。

## 实践课 4 · 45 分钟　从 74 棵树到递推

**为什么**　只有一条成功路径说明不了策略质量。枚举能证明小例子，记忆化递推能扩展到有限动态题。

**怎么做**　打开 [reference.py](../aisle/reference.py)。先看 branch 将不同世界按相同可见结果分组。再看 _solve 对一个调查取各返回分支的最大值，最后比较所有调查和终局。对照 [planning.choose](../aisle/planning.py)，画出给定损失上限的可行性搜索。

**动手与验证**　运行下面的费用扫描。不要直接修改已锁定的 domain.py。

```bash
.venv/bin/python - <<'PY'
from aisle.domain import gold
from aisle.reference import Reference, enumerate_small
for fee in (0, 1, 4, 5, 6):
    c = gold(10, fee)
    result = Reference(c).root()
    value, actions, count = enumerate_small(c)
    assert (value, actions, count) == (result['value'], result['actions'], 74)
    print(fee, value, actions)
PY
```

最优值依次为 0、2、8、10、10。**面试追问**　为什么不能把过去费用放进查询边又放进终局？同一费用会重复扣。只在实际经过的边上计一次。

## 实践课 5 · 60 分钟　增加事件并写回归

**为什么**　收到最新消息不代表获得最新事实。证据价值与采样时间、权限、适用范围有关。

**怎么做**　读 [environment.observe](../aisle/environment.py) 与 [test_engine.py](../tests/test_engine.py)。加入一个独立教学测试，模拟跨过盘点窗口的静默库存重置。用完可保留测试，避免改变 AG-1 评测代码。

**动手与验证**　新建 `tests/test_my_event.py`，写入下例。

```python
from unittest import TestCase
from aisle.domain import gold, latest
from aisle.environment import initial, apply

class MyEvent(TestCase):
    def test_crossing(self):
        c = gold(16)
        c.update(start=6, windows=[dict(key='X', t=7, kind='silent')])
        w = {'X': True, 'Y': True, 'X@7': False}
        s = apply(c, initial(c), 'X', w)
        self.assertEqual(s['notices'], [])
        self.assertTrue(s['evidence'][0]['value'])
        self.assertNotIn('X', latest(s))
```

执行 `make test`。然后把采样方式设为 `c['fields']['X']['at_end'] = True`，重新运行，旧断言应该失败。改为断言收到 False、as_of 等于 7、latest 中的 X 为 False。**面试追问**　既无通知又何以失效？公开合约声明了潜在更新窗口，知道旧证明不再可靠并不意味着看见新的值。

## 实践课 6 · 30 分钟　读图和失败记录

**为什么**　平均质量、覆盖率、安全和费用不能互相替代。24 个母场景不能写成 238 个独立样本。

**怎么做**　打开[指标表](../reports/metrics.csv)，只看 frozen_test 与 structured。比较 B3 与 dynamic2 的晚停分母。它们实际访问了不同历史，所以再检查相同根节点的配对正确率。对照 [stats.effect](../aisle/stats.py) 确认按母场景重采样。

**动手与验证**　运行 `make report`，点首页「研究图表」。指出哪一组规则更省查询但质量更差，以及哪两种方法在同一个点上。完整规划与按依赖加深在这批题上同点，不能推论普遍等价。

**面试追问**　能否把 DIVA 的数和自建后悔放在同一纵轴？前者是归一化期望效用损失，后者是最坏世界费用差，单位与风险偏好都不同。

## 实践课 7 · 30 分钟　把项目讲给两种听众

**为什么**　主管关心能否准时、安全地承诺。技术面试官关心决策边界和反证。

**怎么做**　打开[讲稿](interview.md)。先不讲算法，只演示 9 分钟和撤权。第二遍再讲信息集、根基线与强对照。最后用英文解释为什么当前仍需人工批准。

**动手与验证**　把默认 XY=10 换成 01，从头录一段 90 秒陈述。第一步查 X 直接得到否，不需要 Y。让同学问你最差分支在哪里，能否不用 LLM，哪些结果无法外推。若需要看代码才能回答，回到第三和第六课。

**面试追问**　个人做了什么？如实说明哪些工作由 Codex 辅助，哪些验证、修改和推导由本人完成。先独立通过第五课，再谈亲手实现过的扩展。
