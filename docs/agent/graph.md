# LangGraph 核心概念

把图想成一张可执行的流程图。先画出只有一次查询的路径，再加分支。这样遇到错误时，可以分别检查节点实现、连接关系和运行输入。

## 四个元素如何配合

| 元素 | 读法 |
|---|---|
| State | 工作流可以读写哪些字段 |
| Node | 接收状态，计算一次更新 |
| Edge | 一个节点完成后把执行交给谁 |
| START 和 END | 入口和结束标记，不承载查询逻辑 |

`TypedDict` 为字典声明字段与类型。它给静态检查器和图结构提供信息，不能代替入口处 Pydantic 的运行时校验。示例中的 `State` 包含订单号和回答，输入时给回答留空字符串。

## 从定义到一次运行

读代码时观察 `query` 的返回值。它没有返回 `order`，最终还能看到订单号吗？

<<< @/../examples/agent_labs/a10_graph.py [agent_labs/a10_graph.py]

```text
{'order': 'A17', 'answer': '已扣款'}
```

1. `StateGraph(State)` 根据字段描述建立构图对象。
2. `add_node` 注册函数，不会立即查询。传入 `query` 而非 `query()`。
3. 两次 `add_edge` 构成 START → query → END。
4. `compile()` 校验图的连接并返回可执行图。此时尚未输入任何订单。
5. `invoke` 才将输入交给节点。节点返回局部更新，图保留未涉及的字段。

## 为什么有人会得到空答案

节点函数若只修改局部变量，随后返回空字典，图就没有收到 answer 更新。Java 的处理器经常共享一个可变上下文，照搬这一习惯容易混淆。这里遵循“读取输入，返回变更”的约定，后面做并行和恢复更容易定位问题。

::: details 自测 · 重复调用 compile 会主动运行订单查询吗？
不会。编译构建可执行对象。若输入不同的订单，运行同一张编译好的图即可。
:::

::: details 面试追问 · 状态字段越多越方便吗？
每个字段都有保留、合并和脱敏成本。只放后续还要使用的值。连接池、客户端和密钥应由运行环境提供。
:::

## 用两种视角看同一张图

在 `a10_graph.py` 末尾追加下列代码。每次 stream 都会**重新执行一次图**，所以这里特意选了无写操作的查询。真实写任务不要为了换一种日志格式而重复执行。

```python
start = {"order": "A17", "answer": ""}
print(list(graph.stream(start, stream_mode="updates")))
print(list(graph.stream(start, stream_mode="values")))
```

```text [依次为节点增量和各阶段快照]
[{'query': {'answer': '已扣款'}}]
[{'order': 'A17', 'answer': ''}, {'order': 'A17', 'answer': '已扣款'}]
```

只看 updates 时，节点没返回 order，因此这一行里找不到订单号。values 能显示更新前后完整状态。如果任务规模很大，持续记录完整状态会增加存储开销，还可能把原文或用户资料复制进日志。排错时可以用一份合成输入，逐步检查允许公开的字段。

LangGraph 用 super-step 描述一组可以一起运行的节点。先把进入该步的状态交给节点，等更新汇合后再进入下一步。单节点例子中这和顺序函数很像。到了[并行汇合](./parallel)，同一执行步的两次写入就需要明确的[合并规则](./state)。

## 自己动手

在 PyCharm 中运行 `agent_labs/a10_graph.py`。添加 `format_result` 节点，在原回答前拼上订单编号。

::: details 展开参考解法与验收结果
注册节点并将 query → END 改为 query → format_result → END。节点返回 `{"answer": state["order"] + " " + state["answer"]}`，最终应得到 A17 已扣款。
:::

**LangChain 与 LangGraph 入门** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [用 Graph API 构图](https://docs.langchain.com/oss/python/langgraph/use-graph-api) · [Pydantic 模型](https://docs.pydantic.dev/latest/concepts/models/)
