# Java to Agent 配套工程

网站正文有示例、输出和失败说明，可以先读。需要运行时，在 PyCharm 打开含本文件和 `requirements.txt` 的 `document-workshop` 目录，选 Python 3.12 解释器。按 IDE 的依赖提示安装根目录的 `requirements.txt`。初次安装需要能获取依赖或已有缓存。运行下面示例时，右键相应的完整 Python 文件，选择运行。

[在线目录](https://xinyu68.github.io/java-to-agent/catalog.html) · [问题速查](https://xinyu68.github.io/java-to-agent/reference.html) · [PyCharm 设置](https://xinyu68.github.io/java-to-agent/basics/pycharm.html)

## 按问题找一个能独立运行的例子

下面的入口用于合成数据或本机回放，无需真实模型密钥。涉及独立进程的脚本要运行整个文件。不要把函数片段逐行粘进控制台。

| 正在查什么 | 在 PyCharm 中打开 | 观察结果 |
|---|---|---|
| 为什么下次提问还带着旧回执 | [`try_context_packet.py`](./try_context_packet.py) | 比较消息筛选、预算和提示版本 |
| 文档换版后引用错了行 | [`try_table_release.py`](./try_table_release.py) | 核对表格、脚注、索引和回滚 |
| 任务通过率和工具选择率为什么不同 | [`try_agent_audit.py`](./try_agent_audit.py) | 按轨迹区分提议、拦截和执行 |
| 撤回的偏好还会不会被发送 | [`try_memory_view.py`](./try_memory_view.py) | 看撤回之后的新消息 |
| 换单后旧审批迟到了 | [`try_order_switch.py`](./try_order_switch.py) | 两个进程核对当前目标和受理表 |
| 目录翻页时工具被撤回 | [`try_catalog_pages.py`](./try_catalog_pages.py) | 比较迟到的旧回包和刷新结果 |
| 文档里夹着写入指令 | [`try_tool_boundary.py`](./try_tool_boundary.py) | 区分内容、提议、权限和读取次数 |
| 并行分支中断后谁会重跑 | [`try_multi_restart.py`](./try_multi_restart.py) | 支付、发放和报告分开计数 |
| 请求量不变，费用为什么可能增加 | [`try_gateway_trace.py`](./try_gateway_trace.py) | 展开跨层重试与缺失回执 |
| 为什么批量评测拖慢了在线问答 | [`verify_platform.py`](./verify_platform.py) | 对照队列、账单和模型切回 |
| 一个位置参数怎样使查询变成空页 | [`try_contract_review.py`](./try_contract_review.py) | 比较旧调用、兼容签名和中断恢复 |
| 给固定流程相同条件后还差多少 | [`verify_reconcile_cases.py`](./verify_reconcile_cases.py) | 读取同一组路径的报告和挑战样本 |
| 退款订单怎么算，何时不出报告 | [`verify_data_agent.py`](./verify_data_agent.py) | 临时经营数据与受限查询 |
| 暂时没有模型，怎样检查流式协议 | [`verify_inference.py`](./verify_inference.py) | 只做本机协议回放，模型用量为空 |

## 更大的工程从哪里开始

- 文档后端和模型问答分别看 [verify_service.py](./verify_service.py) 与 [verify_llm.py](./verify_llm.py)。涉及额外服务的配置在网站问题速查里单独说明。
- 对账工作台可先运行 [checkpoints_reconcile.py](./checkpoints_reconcile.py)，再按 [ReconcileAI 说明](./reconcile/README.md)选择本地、Java 或容器路径。工作台会保存教学记录，想重新体验时使用独立解压目录。
- Java 业务服务和 Spring AI 的 JDK 要求不同。先看[混合架构说明](https://xinyu68.github.io/java-to-agent/reference.html#hybrid)，相应校验脚本需要先启动本机教学服务。
- 只读问数的默认路径使用 SQLite。Windows x64 的 PostgreSQL 实验另装 [production/requirements.txt](./production/requirements.txt) 中的依赖，运行 [verify_data_pg.py](./verify_data_pg.py)。pandas 复算单独安装 pandas，运行 [try_data_frame.py](./try_data_frame.py)。
- 想在 CPU 上真正加载公开模型时，按[推理实验说明](./inference_lab/README.md)准备文件和依赖。默认回放与真实推理是两个入口。压缩包不含模型权重。

解压新版本时保留已有练习和教学库，不必覆盖原项目。所有示例按课堂用途设计，使用合成数据，不需要填写生产系统的地址或密钥。
