# 使用 LangGraph 构建多智能体系统

回到 10:20。A17 和 T30 的扣款都已核实。A17 的发放查询成功但结果为空，T30 的发放查询超时。如果把“找规则”设为必经步骤，两单都可能被写成“等了 20 分钟还没有收到”。这个说法对 T30 没有证据支持。

本章把上一模块的角色放入一张图，先解决一个具体问题。**怎样让不该执行的节点根本收不到任务？**

## 画边以前，先定字段的写入者

| 节点 | 读什么 | 能写什么 | 不允许做什么 |
|---|---|---|---|
| 调查员 investigate | order | delivery | 推断宽限期 |
| 规则专员 specialist | 已满足查空条件的任务 | rule | 回填发放结果 |
| 评审员 reviewer | delivery、可选的 rule | result | 创建工单 |

这一版只接收两笔已知普通订单。为看清跳转，把工具响应放进字典，把规则专员的结果固定为 A1。三个节点目前都是确定性函数。是否调用模型、允许模型选择什么动作，是另外的设计决定。[监督者与子智能体](./supervisor)可以看到模型接口和子任务委派，[综合实战](./workshop)会换成真实 MCP 工具。

## 条件边怎样改变执行路径

`StateGraph(Task)` 声明图中可以传递哪些字段。节点返回局部更新，运行时把新值写回状态。`route` 在调查员完成后读取更新过的状态，返回下一节点名。它负责选路，不负责更新业务字段。

<<< @/../examples/multi_labs/u17_graph.py [multi_labs/u17_graph.py]

```text
A17 {'investigate': {'delivery': 'empty'}}
A17 {'specialist': {'rule': 'A1'}}
A17 {'reviewer': {'result': 'review'}}
T30 {'investigate': {'delivery': 'timeout'}}
T30 {'reviewer': {'result': 'unknown'}}
```

### 为什么最后一行没有 order 和 delivery

这里显式选择 `stream_mode="updates"` 和 `version="v1"`，便于直接看到每个节点返回的增量。T30 最后一行只表示评审员写入了 result。要取完整终态，可以单独调用 `build().invoke({"order": "T30"})`。这会执行一次新的调查，调试真实工具时别把第二次调用当作免费读取。

### 为什么评审员还要检查 delivery

假设开发者改动条件边，把超时也交给了规则专员。评审员如果只检查 rule 是否为 A1，就会误报。现在即使收到了多余的 A1，仍然要求 delivery 等于 empty。测试应同时检查最终状态和调用轨迹，才能发现这笔多余读取。

## 从 Java 的调用栈换到图的执行记录

在 Java 服务里，你可能用 `if` 调用不同的 Service。这里把分支提取成可单测的函数，把可观察的业务步骤设成节点。只有两个稳定分支时，普通函数也足够清楚。要把不同角色换成独立子图、暂停某个任务或保留检查点时，显式的边和状态才更有用。

目前 TypedDict 只是类型提示。所有节点理论上能看到整份 Task，因此上表是设计约定。下一章会用字段投影和运行时校验落实它。

::: details 自测 · 将 T30 也交给规则专员，最终结果一定改变吗？
不会。当前 reviewer 同时检查 delivery 和 rule，所以结果仍为 unknown。但会新增一次不该发生的规则查询。按状态验收会漏掉这类问题。
:::

::: details 面试追问 · 可以让模型返回任意节点名吗？
先根据已知事实和权限生成候选动作，再校验模型选择。不要用模型生成的字符串动态导入函数。对已知的强约束直接写条件边，省下一次推理和一次失败机会。
:::

## 两条分支写同一字段时，先决定谁有解释权

假设取证分支认为“发放查询超时”，规则分支却给出“已超过 15 分钟”。把两个分支的结果写进同一个 result 字段，最后拿到哪一个都不可靠。更容易验证的做法是让分支分别写 delivery、rule，最后只由 reviewer 给结论。

```python [放在本章脚本末尾，复用 reviewer]
assert reviewer({"delivery": "timeout", "rule": "A1"}) == {"result": "unknown"}
assert reviewer({"delivery": "empty", "rule": "A1"}) == {"result": "review"}
assert reviewer({"delivery": "empty"}) == {"result": "unknown"}
```

第一条故意注入一个正常路由不会产生的状态。它模拟旧检查点留下规则、刚刚重查发放却遇到超时的情形。增加条件边可以减少无效调用，最终判定仍要核对事实。这个例子只处理已经确认支付的普通单，不能把同一段 reviewer 套到预售订单。

::: details 多个分支确实要贡献同一类数据时怎么办？
把每个分支产出的证据包放进列表，用 reducer 合并，汇总节点检查任务号、来源、版本和冲突。不要给业务结论安装一个“最后写入覆盖前值”的 reducer。下一步可以对照[动态并行](./parallel)里 rows 和 report 的不同写法。
:::

## 自己动手

在 PyCharm 运行 `multi_labs/u17_graph.py`。加入 D20，发放结果为 sent。要求它直接到评审员并得到 delivered，不能经过规则专员。保留原来的两条用例。

::: details 展开参考解法与验收结果
在 investigate 的字典中加入 `"D20": "sent"`，将主程序的订单元组改为 `("A17", "T30", "D20")`。在 reviewer 的第一行判断中加入以下分支，其余逻辑不动。

```python
if state["delivery"] == "sent":
    return {"result": "delivered"}
```

route 只对 empty 才选 specialist，所以不用新增边。预期 D20 只打印 investigate 和 reviewer 两行。若只改字典，旧逻辑会把 sent 安全地留在 unknown，此时要补齐业务判定。
:::

**LangGraph 多智能体工程实践** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangGraph 图与消息](https://docs.langchain.com/oss/python/langgraph/graph-api) · [流式输出格式](https://docs.langchain.com/oss/python/langgraph/streaming) · [子图与复杂工作流](../agent/subgraph)
