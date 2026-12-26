# 从回执重建，再用原引擎复跑

## 无需登录的三种用法

1. 直接打开 [demo.html](../../reports/dispatch/demo.html)。单文件内含图像、三次改派、正式成绩和模型回执，无联网请求。打开在本机的文件副本即可。
2. 仓库根目录运行 `make demo`，打开实际打印的回环地址。默认尝试端口 8765，占用时自动选空闲端口。也可以指定 `make demo PORT=8766`。本机工作台的「原理实验」保留上一轮四个交互案例。独立 HTML 内也有四个短回放。
3. 只装 Python 3.11 或 3.12 和 make 即可运行 `make dispatch-offline`。先走原 AG-1 的 `make verify`，再查冻结源码、上游整数字段、预算、单点分支、模型输入与答案摘要，复算表格和离线网页并核对字节。不会安装 Rust、访问外网或调用模型。

## 真正重新模拟

在 macOS 或 Linux 的仓库根目录，需要 Git、curl、shasum、uv、make 和原生 C 编译器。推荐 Python 3.12，实验锁中的 NumPy 与 SciPy 需要 3.12。机器、工具链与摘要见[环境文件](../../research/dispatch/environment.json)。首次安装会从 GitHub、Rust 官方站点和包仓库下载依赖。Rust 1.100.1 安装在项目缓存内，不改变系统 shell 配置。

| 命令 | 工作及恢复方式 |
|---|---|
| `make dispatch-install` | 校验指定 WareMax 提交、Cargo.lock、官方基线 CSV。用 uv 与 maturin 构建原始 gym 包，另编译只读事件核验器。 |
| `make dispatch-dev JOBS=4` | 对 2000、2001，两负荷、auction、固定四次、merge 共 12 行重新模拟，输出在独立副本目录，原成绩不动。见[空缓存重建记录](../../reports/dispatch/clean-install.txt)。 |
| `make dispatch-grid JOBS=4` | 重建开发阶段全部 272 行，包括 8/16 次、失败和淘汰组。先用两班，再补入围者。 |
| `make dispatch-freeze` | 已冻结时只验证。原始执行先跑开发矩阵，在没有公开成绩的工作树中写入[唯一版本](../../research/dispatch/freeze.json)。 |
| `make dispatch-test JOBS=5` | 正式整套两场景 × 30 班 × 4 策略。已归档的单元只读校验。中断时重复同一条命令，仅补缺失。 |
| `make dispatch-reproduce JOBS=5` | 复核者从冻结实现独立运行公开测试，在 `.cache/dispatch/replica` 中对照原结果。忽略计时，其他指标、动作与抽样摘要均比较。不是向正式数据追加班次。 |
| `make dispatch-events` | 将已有动作交给未修改的原生 runner，逐项匹配实际 TaskAssign 和订单流。覆盖 512 个班次单元。 |
| `make dispatch-replay JOBS=2` | 对主策略全部开发改派做事后原快照分叉，验证正例、负例和原始任务明细。 |
| `make dispatch-points JOBS=2` | 核验补充实验的数值策略与模型提交，使用已封存的事后分支。不会询问模型。 |
| `make dispatch-cohort` | 从原始动作重新核对截至第 720 秒到期的同一批订单，仅作事后检查。 |
| `make dispatch-bundle` | 构建并解压核验本地评审包，不发布，不含实际模型执行器。 |
| `make dispatch-report` | 从回执重建主表、配对区间、补充统计及离线网页。只用本地 Python。 |
| `make dispatch-check` | 额外跑原生重放、Gym 逐动作重放、固定分母检查，与上游统计及 SciPy 交叉验证。若本机有完整样本日志，逐决策重验策略。 |
| `make dispatch-browser` | 使用固定版本 Playwright CLI 实测本机和断网文件。需要 Chrome、Node/npm，首次可能联网安装测试工具。 |

**如何知道复跑没有改分。** 正式结果放在 `runs/dispatch/test`，副本放在 `.cache/dispatch/replica`。两者独立。重复执行副本命令会断点续算。要再次从零开始，使用干净副本。不要删除正式回执、替换失分班次或更改冻结策略后沿用同一组测试。若有基础设施错误，先查 `runs/dispatch/failures`，保留错误记录。正式主表遇到缺行即停止生成。

**为什么能离线重算。** [逐班数据](../../reports/dispatch/episodes.csv)保留未舍入分数，原始[班次回执](../../runs/dispatch)更保留每个动作、实际计算分支数和耗时。原生事件复核记录绑定回执摘要。只用这些即可按种子对齐和计算配对区间。重新模拟需要安装上游。不同架构的浮点计算可能不同。发现差异应报告具体班次和字段。

**图形资源。** 三维视图由 [Blender 脚本](../../scripts/warehouse_scene.py)按每次观测的真实节点生成。货架、工作站和车体造型为示意，车辆同点时分开展示，未推断运动轨迹。WebP、相机投影和 Lucide 图标均已归档，运行不需要建模软件。可选重建需 Blender 5.2.1 和 cwebp，运行 `./scripts/warehouse_assets.sh` 后再执行 `make dispatch-report`。

## 模型调用严格单列

[完整协议](../../research/dispatch/model-protocol.md)与[实测结果](../../reports/dispatch/model.md)。展示和验收默认都不调用模型。旧 `aisle/budget.py`、旧 AG-1 账本和原停止条件保持不变。

只有账户持有人已核实**当前实际 CLI 账户关闭自动购买、不发生新扣款**，并接受消耗套餐及现有余额，才在新副本中手动选择以下命令。不要从浏览器上另一个账户推断。

```bash
make dispatch-model MODEL_OPT_IN=--existing-only
```

此命令单独在 `.cache/dispatch/replica-subjects` 中建一份受测队列，使用已通过 ChatGPT 登录的 Codex CLI，无 API key 入口。认证、账户指纹和可用状态逐次检查，窗口达到 95%、身份或 CLI 改变、异常费用信号、未决发送或用户停机都会停止。若需要阻止后续请求，在该队列已启动后执行 `touch .cache/dispatch/replica-subjects/private/STOP`。遇到已发送但状态未知的请求，不自动重试。新模型生成有随机性，只能承诺已有回执可审计。
