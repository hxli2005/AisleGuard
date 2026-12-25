# 第三方来源与复核

上游文件清单位于 [upstream.json](../research/upstream.json)。只锁定实际使用或检查的文件，含 Git blob 标识与文件 SHA-256。三个仓库的 HEAD 在本次核验时均指向下列提交。代码与数据不向第三方服务上传。官方入口指上游实现，成绩均为本地复测。

## 公开复测步骤

在项目根目录执行以下命令。核心工作台、冻结验证与已存结果重建都不需要这一步。下载需要 curl、uv 和网络，GitHub 匿名访问可能遇到限流。所有大文件留在被忽略的 .cache。

```bash
make upstream
make sprp
make faraday
make diva
make report
```

锁定 NumPy 2.2.6，仅供 DIVA 原评分器。使用 uv 本地目标目录安装。Faraday 该版本没有必需的第三方 Python 依赖。程序先校验内容再导入，校验异常会停止，不能直接把新版本摘要填进旧协议。未改写第三方评分器。需要单独取数可运行 `.venv/bin/python -m aisle.upstream SPRP-SS`，或将末项换成 diva、faraday-industrial-benchmark。

## SPRP-SS

[Heßler 与 Irnich 的实例库](https://github.com/katrinhessler/SPRP-SS/tree/aeeca71bda27f48b9707407f738ea2d3fc5ec04c) · [格式](https://github.com/katrinhessler/SPRP-SS/blob/aeeca71bda27f48b9707407f738ea2d3fc5ec04c/format_description.pdf) · [单区块结果](https://github.com/katrinhessler/SPRP-SS/blob/aeeca71bda27f48b9707407f738ea2d3fc5ec04c/results/results_SPRP-SS.csv)

MIT，随两份未改动的输入保留[许可与作者声明](../data/sprp/LICENSE)。单区块 unit_F2_m10_C30_a3，种子 0 与 1。文件按 Latin-1 读取，巷道、单元格从 0 编号，单元格从顶部向下。图中横通道额外占两行。原始巷道 0 映射为界面 A07。把重复 SKU 视为可选散存位，左右侧不额外增加距离。仓库出发点到横通道的连接往返各算一次。本次选例连接长度为 0。按需求、巷道数、单元格数、品种数、分散参数、种子和位置数唯一匹配上游表。两种原表求解结果和本地距离都一致。上游没有要求把距离解读为分钟。维修限制与工时均属本项目扩展，不能沿用原始最优差距。

## DIVA

[论文 v2](https://arxiv.org/abs/2610.32181v2) · [受控环境](https://github.com/seunghan96/diva/tree/9d7499ba17abfc1d26e50a40e336d3f155b87290/envs_synth) · [评分入口](https://github.com/seunghan96/diva/blob/9d7499ba17abfc1d26e50a40e336d3f155b87290/envs_synth/eval_api.py) · [原聚合代码](https://github.com/seunghan96/diva/blob/9d7499ba17abfc1d26e50a40e336d3f155b87290/scripts/agg_episodes.py)

核对了论文表 4、6、63 与原聚合脚本。表 4 汇总 20 个模型的完整轨迹，表 6 的受控 DIVA-DP 完整轨迹均值为 1.58，附录表 63 是单个模型行，例如 gpt-oss 20B 的 DIVA-DP 为 0.38。模型集、决策来源不同，这些数不与本文的纯数值规划排名比较。原版 DIVA 让语言模型估计参数，此处规则从公开数字文本自行解析，只借用数值信息获取问题和原评测协议。

选用 binary 下 finance、credit、clinical、legal 的 *_test.jsonl.gz，各取行号 0–99，只用内置的 episode 0 和 1。文件实际含更多预采样结果。numeric 模式在 binary 返回原 text，ms 才区分两个提示版本。开发冒烟每域 *_dev 前 12 题，独立检查未知请求、重复读取、上限、终局、无效回答和直接调用 evaluate 的一致性。正式只通过 prompt、request、decide 交互。非法或解析失败按原分母另列。采用官方完整轨迹 policy_regret_norm × 100，按效用范围归一，领域等权。没有添加本地时钟。本文没有直接复现原始模型推理栈。临床等主题均是合成决策数学题，结果不能用于实际决策。

该提交根目录未见明确的开放许可。仅在本机按公开研究入口复核，未把上游源码、原文提示或原始数据放入 Git。仅保存自写适配器、去内容摘要、动作序列、观测哈希和衍生统计。若要公开或复用数据，先向作者确认许可。

## Faraday

[官方仓库快照](https://github.com/Faraday-Cage-AI/faraday-industrial-benchmark/tree/b7933e8f47c2bf5fa50ea2da7347656db9c3b599) · [工具与时钟](https://github.com/Faraday-Cage-AI/faraday-industrial-benchmark/blob/b7933e8f47c2bf5fa50ea2da7347656db9c3b599/src/faraday_industrial_benchmark/world.py) · [数据条款](https://github.com/Faraday-Cage-AI/faraday-industrial-benchmark/blob/b7933e8f47c2bf5fa50ea2da7347656db9c3b599/DATA_LICENSE)

Python 项目版本 0.8.0，代码 Apache-2.0，Faraday Industrial Benchmark contributors 自有任务及合成记录为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，第三方快照与派生材料按各自声明。仓库只保留自己写的适配器与本地衍生指标，没有再分发上游实现和记录。该版共 249 项公开开发题，按 family 筛出 warehouse_wave、inventory_mismatch、rush_order 和 transportation_disruption 各 2 项。与早期 74 题协议、整套公开成绩分开。

上游工具先执行 handler 取得快照，再推进时钟并标注返回分钟。读取通常加 1 分钟，写入加 2 分钟，wait 自行推进，finish 不追加。审批请求还会在时钟推进后重新交付审批状态。策略只收公开需求、允许的计划标签和去除评分信息的业务回执。等待后以真实读取确认车辆、报价或独立盘点，审批通过才按原载荷执行。旁路统计不改变原分。四类业务规则使用任务流程信息，未使用订单 ID、事件分钟或题号映射。

## 工具与发布

本地浏览器测试调用 Playwright CLI 0.1.27 和本机 Chrome。CLI 与 Playwright 为 [Apache-2.0](https://github.com/microsoft/playwright-cli)，[NumPy](https://github.com/numpy/numpy/blob/v2.2.6/LICENSE.txt) 为 BSD 系列许可并含第三方组件。可选依赖均不打包。研究期间只在本机用 PDF 文本和页面渲染核对公式及表格。任何外部公开、发榜、客户展示或再分发前，还需自行核对许可、任务书个人信息、未公开实验和去标识化范围。没有设置整个项目的发行授权。
