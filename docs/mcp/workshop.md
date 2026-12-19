# 实战 · 企业业务工具服务平台

同一笔 A17，客服在 10:05 查询，系统建议稍后复查。到了 10:20 再查，系统需要转人工复核。现在把订单、支付、发放和规则检索从 Agent 进程中分离，怎样证明这次改造没有改变业务判断？

本章通过真实的本机 HTTP 请求，把第六篇已有的八道题再跑一遍。工具只处理合成样本，脚本按确定的规则选路，无需模型密钥。你可以先读逐题结果，再打开 PyCharm 调试任意一个节点。

## 先选一个入口

| 想验证什么 | 在 PyCharm 右键运行 | 是否需要先启动服务 |
|---|---|---|
| 八题完整验收 | `verify_mcp.py` | 不需要，自建临时服务和工单库 |
| 只替换发放查询 | `mcp_labs/m22_langgraph.py` | 不需要，自动启动 stdio 子进程 |
| 让 Inspector 或 Codex 接入 | `main_mcp.py` | 保持该窗口运行，检查 [Inspector 说明](./inspector) |
| 把工具分给三个服务 | `split_mcp.py` | 不需要，自动打开三个本机端口 |

第一次使用时下载[最新版工程](/workshop.zip)，按[第七篇运行说明](../reference#mcp)安装默认依赖。建议先跑第一行。若只想读懂整个流程，下面这个例子从输入开始讲起。

## 按照一笔订单还原每次读取

固定 10:00 扣款成功，Alice 在 10:20 排查 A17。宿主将身份、业务时间与待查编号保存在任务状态，传给工具的只有订单号。每次查询都要在服务端核实可见范围。

| 动作 | 服务端返回的关键数据 | 下一步依据 |
|---|---|---|
| query_order | 普通 | 订单可见，可以继续 |
| query_payment | paid | 已扣款，还缺发放结果 |
| query_delivery | empty | 成功查空，需要有效条款 |
| search_rules | A1，普通商品允许延迟 15 分钟 | 20 分钟已超期，交给人工 |

模型和工具服务都没有直接创建工单的入口。只有工作流进入 review，且复核节点收到明确同意，原来的写入节点才执行。本章用测试脚本替代人点击同意，便于反复验收。

## 运行主验收

第一层断言按人工标注的预期检查结论、所需证据和合法工具。第二层断言把状态、完整事实和调用顺序同第六篇的脚本基线逐一比较。这组课堂脚本使用相同选路顺序，真实模型评测应按允许的顺序和依赖关系评分。

<<< @/../examples/verify_mcp.py [verify_mcp.py]

```text
alice A17 5 wait 4
alice A17 20 review 4
人工确认后 ticketed
alice D20 5 delivered 3
alice T30 20 unknown 3
alice P40 20 presale 4
alice U50 20 unpaid 2
alice N00 5 not_found 1
bob A17 5 not_found 1
本地与 MCP 终态、证据、动作顺序一致 8/8
```

每行最后一个数字是本题的读取次数。T30 只查了三次，超时后继续检索规则也不能证明商品未发放。P40 虽然也过了 20 分钟，但它走的是预售条款 A2。最后一行 Bob 查询 Alice 的 A17 只走到订单查询，结果与不存在的订单一致。

**8/8 的分母是固定的八道题。** 它能发现这次迁移在这些样本上的差异。它不能证明检索召回率、在线模型能力、并发吞吐量或生产权限体系已经达标。

## 读源码时抓住三个边界

### 服务端负责数据归属

`make_server(owner)` 只在测试启动时绑定课堂身份。每次调用都交给原有的 `execute`。发放、付款和规则读取均先经过可见性检查。`OrderServer` 把严格的 Pydantic Schema 同时用于工具列表和实际输入检查，防止声明与行为不一致。

<<< @/../examples/mcp_workshop/server.py [mcp_workshop/server.py]

同一套实现有两个启动入口。直接右键使用固定的回环地址。由 Python 客户端使用 --stdio 参数启动时走标准输入输出。实际工具由同一个工厂注册，便于做跨传输对照。

<<< @/../examples/main_mcp.py [main_mcp.py]

### 客户端负责把结果转换成业务事实

`discover` 只保留应用已识别的名称，主验收还会检查四项工具是否齐全。`read` 完成调用与返回值核对。`make_observer` 把这些值放回旧图期望的字段。若出现超时、工具异常或订单号不符，保留失败并中止本次执行。

::: details 展开客户端和图的连接代码
<<< @/../examples/mcp_workshop/reader.py [mcp_workshop/reader.py]
:::

### 工作流负责决策与写入

在[第六篇的业务图](../agent/workshop)中，新增的 observer 参数只替换一次读取的实现。人工审批、规则判定和工单防重继续复用原来的程序。检查点里没有连接对象。进程重启后重新连接服务才能进行下一次远程查询。

## 再把四项能力拆成三个服务

有时订单和发放由不同团队维护，知识库也有独立的数据更新周期。可以把工具按照业务归属拆分。这个练习在同一个 Python 进程内启动三个独立的 HTTP 监听端口，演示多端点发现和路由。它没有模拟三台独立机器的故障域。

<<< @/../examples/split_mcp.py [split_mcp.py]

```text
3 个服务 4 个工具
wait A1
```

`AsyncExitStack` 让每个连接在整个任务期间保持有效，退出时按相反顺序关闭。新服务若也声称提供 query_delivery，程序会在注册路由前报告冲突，避免后接入的服务覆盖原先的定义。

## 如何交给第二个调用方验收

保持 `main_mcp.py` 运行。独立客户端连接 `http://127.0.0.1:8765/mcp`，列出工具，检查没有创建工单的能力，再传入 `{"order_id":"A17"}` 查询发放。应看到 `isError=false` 和 `structuredContent.status=empty`。再试 B01，不能看到 Bob 的数据。详细步骤见[Inspector](./inspector)与[Codex 接入](./hosts)。

**运行边界。** 固定入口只模拟 Alice，课堂中任何能连接这个端口的本机进程都能读取允许的合成样本。不要接入真实订单或把监听地址换成公网地址。真实身份授权见[第十八章](./auth)。这套工具服务保留了 Java 服务适配的位置，当前数据来自 Python 合成记录。

::: details 自测 · 为什么两条 A17 在相同时间可能得到不同结论？
先看身份。Alice 可以访问订单，Bob 不可见。其次核对当前业务时间和运行环境。不要用订单号作为唯一的授权或共享缓存依据。
:::

::: details 面试追问 · 如何证明独立服务值得引入？
展示同一套工具被独立客户端和 Agent 使用，再说明代价。网络多了一跳，需要超时、鉴权、追踪、兼容性测试和服务治理。若唯一消费者是同一个进程里的确定性流程，直接调用函数更简单。
:::

## 自己动手

在 PyCharm 运行 `verify_mcp.py`。再追加一个边界样本：在 `agent/bench.py` 的 CASES 中临时加入 `("alice", "A17", 15, "wait", "A1", 4)`。观察 15 与 16 分钟的区别。

::: details 展开参考解法与验收结果
15 分钟仍是 wait。把新增样本的 15 改成 16、期望改成 review，复核通过后变成 ticketed。两次分别运行主脚本都应得到 9/9。练习结束后还原八题，原有回归测试专门检查了八题的数量和读取次数。
:::

**Agent 集成与综合实战** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [官方 Python SDK](https://py.sdk.modelcontextprotocol.io/) · [MCP 授权](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) · [Inspector](https://modelcontextprotocol.io/docs/tools/inspector)
