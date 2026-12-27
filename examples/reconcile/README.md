# ReconcileAI · 双流水排查工作台

只使用虚构订单。系统限定同一教学日、同币种、预期一对一交易。复核意见不修改交易。工作台仅供本机单用户使用，固定课堂身份不能承担真实登录与权限控制。

## 跑起来

在 PyCharm 打开本目录的上一级，选择 Python 3.12 并通过 requirements.txt 安装依赖。下载包带 Vue 本地运行时。直接使用仓库源码时先在仓库根目录用 Node.js 安装锁定依赖，执行构建脚本生成同一份资源。

| 运行入口 | 效果 |
|---|---|
| `checkpoints_reconcile.py` | 将 STOP_AFTER 设为 1 至 8，在临时目录逐段重放里程碑，默认全部运行 |
| `verify_reconcile.py` | 临时库验证、MCP、六题检索和 20 道开发题，离线且无真实模型费用 |
| `verify_reconcile_routes.py` | 两组各 6 道路径题，分开记录输入、策略版本、动作、引用和失败原因 |
| `reconcile/boundaries.py` | 独立的跨日可见性与同一快照的部分退款示例，不写入业务表 |
| `main_reconcile.py` | 打开 [本机工作台](http://127.0.0.1:8022/)，[接口文档](http://127.0.0.1:8022/docs)，数据库位于工程根目录的 data 下 |
| `verify_reconcile_stack.py` | 工作台开启 Java 后验证真实双进程查询、复核和报告，向课堂库写入演示任务 |

复现顺序见[第十二篇](https://xinyu68.github.io/java-to-agent/capstone/intro.html)。先看 10:05 的 REC-017，再看 10:12。同一时刻选择超时应返回 unknown。REC-018 差额 1000 分，REC-019 差额为零但有两笔扣减。导入本目录 sample.csv 两次，应先新增 4 行，再跳过 4 行。

## 三种模式

在同日工作台，`/api/batch?at=10:20&review_only=true` 按是否需要复核筛选，再分页。订单调查以 `task_id` 贯穿进度、报告和复核，`trace_id` 与 `diagnostics` 用来核对 Java 回执。发起新调查会生成新编号。旧报告可能没有这些诊断字段。

路径题额外使用 `agent.ask`。不提供订单时可以只查指定规则或请求补充信息。订单回放已对齐时，固定流程会补查 R08，动态分支仅在业务记录晚到时补查。课堂数据两组各六道，纯规则方案各 5/6，缺少晚到解释，其余各 6/6。详见[本次交付记录](./delivery.md)与[反例](./assignments.md)。

Java 的 `/v2/business/{order}` 只供独立日期快照对照，要求首行带 `v2:` 版本前缀、日期和 UTC 整秒。工作台和 MCP 继续使用原同日协议。`tests/test_reconcile_java.py` 在临时目录准备两种快照并验证不混读。

- 轻量版使用 Python 与 SQLite，离线生成报告。`agent` 可以选查询顺序，`workflow` 固定顺序，`rules` 不走规则文档检索。当前三者都遵守同一确定性核对结果。
- 开发版用 IDEA 打开 `java/pom.xml`，设 JDK 8，工作目录选 java 项目根，运行 `lab.LedgerService`。在 PyCharm 的 main_reconcile 运行配置设置 `RECON_JAVA_URL=http://127.0.0.1:8023`，可选 `RECON_MCP=1` 经本机回环 MCP 查询。重启 Python 后由它生成一份只读教学快照。该版本是进程边界练习，没有独立的上游数据库。
- 容器版用 Docker Compose 启动本目录 `compose.yaml`，先停止前面的本机服务避免端口冲突。工作台端口 8022，容器内 Java 服务只读数据卷，pgvector 做向量相似度计算。选中 workbench 容器运行 `python verify_reconcile_stack.py`。数据库与口令仅供隔离实验，不把这些配置复用到生产。

真实模型仅在为本机工作台显式配置 `RECON_LIVE=1`、`RECON_MODEL` 和 `RECON_API_KEY` 后尝试调用，可选 `RECON_BASE_URL` 指向支持本项目结构化输出的服务。不要写进源码。可能产生费用且会发送问题和合成证据。评测面板始终离线，实际模型实验另用 evaluate.run("smoke", live=True)，注意费用和端点能力。

## 单独复核一份离线对照

在 PyCharm 运行上级目录的 `verify_reconcile_cases.py`。它只用临时库，输出 `review-v2` JSON。`intake` 是选单与改口，`investigation` 是回执和版本，`approval` 调用独立订单示例，`feedback` 回放三笔筛选反例。`routes` 分别给两组六题加上同等条件的固定流程 `timed`。原固定流程每组 12 个逻辑动作，带时间判断的固定流程和离线 Agent 都是 11。每组两侧读取数都是 6。`live` 与 `cost` 的空值表示没有实模与费用测量。

`reconcile/intake.py` 接收已确认的编号。工作台仍按单笔调查，未增加自然语言猜单或交易写入。

## 练习与限制

把 [独立练习](assignments.md) 复制到自己的练习区。保留输入、预期、一次失败和回归结果。看到 holdout 的答案并据此调参后要补新题。[交付检查表](delivery.md) 用于记录环境和证据。

单进程教学系统有意串行保护写入。请勿接入真实用户数据，不要将服务开放到公网。数据库、图检查点与只读快照是不同文件。调试时使用新目录，不要只删除其中一个文件来模拟重置。
