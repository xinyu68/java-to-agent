<script setup>
import MultiLab from '../.vitepress/theme/MultiLab.vue'
</script>

# Supervisor 与 SubAgent 模式

P40 和 T30 都被用户描述为“扣款后没有到账”。在第一次查询之前，主智能体不知道哪笔需要找规则专员。它可以先委派交易调查，根据返回的事实，再决定是否开启第二次委派。

## 看完回信后谁来决定下一步

Supervisor 是负责协调和答复的主智能体。SubAgent 是接受一项任务、在自己的消息上下文中工作、把结果交回去的子智能体。主智能体可以把一次委派当作一个工具调用。从它的角度看，调用交易专员和调用普通查询函数一样，都需要等待一个结果。

在下面的实验中选同一笔 P40，分别查看三种模式。留意交易专员完成核实后，消息究竟流向哪里。

<MultiLab mode="modes" />

- Router 在入口选定流程。流程内部可以按预设规则继续查条款。
- Supervisor 接收交易观察，再决定是否委派给规则专员。用户只需要和主智能体对话。
- Handoff 修改当前接待角色，用户下一轮可以直接与接手的专员对话。

## 手工跟一遍 P40

假设本轮只读 Alice 有权查看的订单。样本都在 10:00 扣款，10:20 排查。当前有效条款 A1 适用于普通商品，A2 适用于预售商品。

| 发出方 | 接收方 | 传给对方什么 |
|---|---|---|
| 主智能体 | trade 工具 | 发起一次委派，订单范围已绑定 |
| 交易子智能体 | read_trade | 向课堂数据源核实当前订单 |
| trade 工具 | 主智能体 | 预售、已付款、发放查空 |
| 主智能体 | policy 工具 | 请求检查适用条款 |
| 规则子智能体 | read_rule | 使用宿主绑定的商品类型 |
| policy 工具 | 主智能体 | A2，采用预售规则 |
| 主智能体 | 用户 | 核对约定发货日，代码用 presale 表示 |

## 用 LangChain 真正运行父子调用

先从下方代码的 `investigate` 看起。`create_agent` 创建的主智能体只能调用 trade 和 policy。它们各自调用 `delegate`，每次都新建一个只持有单个读取工具的子智能体，独立运行一次工具循环。主智能体只能拿到最后一条摘要，子智能体收不到完整父会话。

`Offline` 替代模型服务，按最后一条消息决定发起工具调用或生成答复。`bind_tools` 返回自身，动作名称已由脚本给定。框架仍然负责执行 Python 工具、生成对应的工具消息、再把结果交回模拟器。整个文件可以独立运行，不需要密钥。

<<< @/../examples/multi_labs/u15_supervisor.py [multi_labs/u15_supervisor.py]

```text
P40 [('trade', '预售 paid empty'), ('policy', 'A2')] presale
A17 [('trade', '普通 paid empty'), ('policy', 'A1')] review
T30 [('trade', '普通 paid timeout')] unknown
```

输出只列主会话收到的工具消息。P40 总共经过三次主模型替身调用和四次子模型替身调用，分别是主智能体派交易、派规则、给答复，以及两个子智能体各选工具一次、归纳一次。T30 只经过两次主模型替身调用和两次子模型替身调用。查询超时后，不再为这笔订单额外读取条款。

## 把替身换成模型前还缺什么

这里直接检查整段字符串，便于在断点观察分支。实际系统应沿用[第七篇的结果校验](../mcp/schema)，要求每次回答带订单编号、受限状态和证据来源。不要让模型自行填入可信身份，工具网关还应独立检查调用前提。为整次调查限制委派次数、嵌套深度和总时间，避免每个子任务重新领取整份预算。

这个实验可以验证工具连接和分支逻辑。它没有衡量语言模型能否准确理解问题。单凭这三条简单记录，固定工作流也能完成任务。保留固定方案，后面再比较多智能体增加的成本是否值得。

::: details 自测 · 为什么主会话打印不出 read_trade？
read_trade 运行在交易子智能体的会话里。主智能体收到的是外层 trade 的结果。需要排查内部读取时，可以在 delegate 返回前查看子会话的消息。
:::

::: details 面试追问 · 如何降低子智能体把无关信息带回父会话的风险？
限定子任务可用的工具、提供最少必要上下文，返回前用程序提取并校验允许的字段。即便是合法工具返回的文字也只能作为数据，不能借此提升权限或修改调度规则。
:::

## 子任务要带着剩余预算出发

以 P40 的 7 次模型替身调用为基准，假定一次任务只允许 6 次模型调用，并且要给主智能体最后一次答复预留 1 次。第一次主决策和交易子任务共消耗 3 次；第二次主决策又消耗 1 次。此时余额为 2，不能再派一个需要 2 次调用的完整规则子任务。

```python [可单独运行]
def may_delegate(remaining, child_limit, reserve=1):
    return remaining >= child_limit + reserve

print(may_delegate(6 - 4, 2))
print(may_delegate(7 - 4, 2))
```

输出依次为 False 和 True。余额不足时，主角色保留“已付款、发放查空”并注明规则未核实，不能据此要求补发。若同时启动多个子任务，先在同一个预算账本扣减预留量，收尾时再归还未用部分。如果两个子任务分别读余额再开始，很可能重复支用最后两次机会。

::: details 追问 · 谁来约束最慢的子智能体？
主任务保存绝对截止时间。子调用用剩余时限与自己的上限取小值，退出时交代已完成步骤和未完成证据。把每个 HTTP 超时都设成 30 秒，无法保证三层委派加起来仍在 30 秒内。
:::

## 自己动手

在 PyCharm 运行 `multi_labs/u15_supervisor.py`。在 `delegate` 返回前打印请求的工具名和消息类型，先预测 P40 与 T30 各有多少次委派。

::: details 展开参考解法与验收结果
在 `return result["messages"][-1].content` 上一行增加下面的语句，保持相同缩进。

```py
print(reader.name, [item.type for item in result["messages"]])
```

P40 依次打印 read_trade、read_rule，T30 只打印 read_trade。每个子会话的消息类型依次为 human、ai、tool、ai。对照主会话的工具名，可以看出哪些细节在返回前被省略。
:::

**多智能体协作模式** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangChain 子智能体模式](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents) · [Agent 和工具循环](https://docs.langchain.com/oss/python/langchain/agents) · [聊天模型接口](https://docs.langchain.com/oss/python/langchain/models)
