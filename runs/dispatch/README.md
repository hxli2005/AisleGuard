# 怎么读一条回执

- `pilot.json` 为安装后第一个同点实验和上游单进程测时。`pilot-auction.json.gz`、`pilot-slot26.json.gz` 保留原生事件，`pilot-events.json` 为核验结果。
- `dev/<方法>/<场景>-<班次>.json.gz` 与 `test/…` 分别保存选择、公开评测。每份包含未舍入的班次指标 row、逐决策 trace、启动时间、并行队列规模、上游 SHA。正式回执还包含冻结摘要和所有抽样回执的摘要。详细模拟样本留在本机忽略目录，可重建。
- trace 每行按顺序保存可用车数、显式动作槽位（null 表示委托）、引擎返回的机器人 ID、模拟返回的默认槽位、实际分支数、实测微秒、停止原因。未调用模拟时第 4 项也为 null。槽位仅在当前决策有效。第三项是建议，可能没有真正派出。
- `events.json.gz` 是全部班次用原生 Rust 事件独立重放后的校验。逐行记录订单流摘要、重复任务或订单完成事件数、每个任务只计首次完成后的服务水平。判断同一轮使用原始 DispatchTasks 事件，和 TaskAssign 对齐。
- `replay/examples.json` 含入选决策的当时现场、已做动作、实际模拟回执、两条分支、逐订单变化。每个 keep/change 压缩文件中的 offers 依次是实际轮次、秒、任务、订单、请求的车、委托会选的车。orders 依次是订单号、到达、到期、商品与件数、任务总数、终态已完成计数、终态记录完单时刻。tasks 依次是任务、订单、取货节点、工作站序号、件数。events 是原始接单、任务完成、订单完成事件。
- `model/<班次>-<分组>/` 含现场、两种呈现的动作，以及每次真实 CLI 进程的回执。`points/` 包含独立的数值策略提交和事后枚举。truth 的第 0 项是委托，第 i+1 项是显式选槽位 i，之后一律 auction。模型未提交时按委托回退，不能据此算作模型成功。模型 JSON 中未调用模拟的动作带 samples 字段 0，仿真器只接受严格正数。

在仓库根目录用以下命令读任意一份压缩记录。首个例子只看前三次动作。

```bash
python3.12 -c 'from dispatch.bench import *; print(load(receipt("dev","merge","Peak",2000))["trace"][:3])'
cat runs/dispatch/pilot-events.json
```
