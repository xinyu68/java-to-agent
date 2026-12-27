# 子图与复杂工作流

排查 A17 的时候，付款接口超时了。你会让系统提示“尚未付款”，还是暂缓下结论？如果付款节点只返回 `paid: bool`，无论填 True 还是 False 都在编造事实。我们要把只有两种结果的查询改成三条可以单独验收的路径。

## 从旧代码找出错误分支

先看一段有缺陷的旧逻辑。这里的 200 和 404 是**旧接口自定义的模拟业务码**。HTTP 200 表示请求成功，无法单独证明支付成功。

```python [独立运行 · 旧方案]
def decode_old(raw):
    return {"paid": raw == 200}

for code in (200, 404, 1, 2):
    print(code, decode_old(code))
```

```text
200 {'paid': True}
404 {'paid': False}
1 {'paid': False}
2 {'paid': False}
```

现在上游明确约定业务码 1 表示已付，2 表示未付。只改读取节点，原来的 `== 200` 就会把已付款也解释成未付。如果把超时处理成 404，问题更隐蔽，程序正常结束，用户收到的答案却错了。

## 先定父图能看到什么

**子图**是单独编译的一段流程，内部可以有自己的状态、节点和边。这里的子图只负责读取和解码。**适配器**是父图中的普通函数，负责把父图的订单号交给子图，再取回业务结论。最后由父图决定接下来做什么。

| 边界 | 输入 | 输出 | 可以改哪里 |
|---|---|---|---|
| 父图进入 check | `{"order": "A17"}` | `{"id": "A17"}` | 适配器负责改名 |
| 子图 read | id | `{"raw": 1}` | 替换读取接口 |
| 子图 decode | raw | `{"payment": "paid"}` | 替换业务码表 |
| check 返回父图 | id、raw、payment | 仅 payment | 明确挑出允许公开的字段 |
| 父图路由 | payment | route | 决定查发放、停止或转人工 |

Java 里可以把它们分别写成支付客户端、响应 DTO 转换器、业务服务。父服务依赖一个包含 UNKNOWN 的枚举。若上游只是把成功码改成 10，调整码表并重跑契约测试即可。父图依赖 raw 去分支，就失去了这一层隔离。

## 同样都没有得到 paid，为什么有时要报错？

新接口用 `payment` 表示三种结果。Python 中字符串 `"unpaid"` 和 `"unknown"` 都是真值，沿用 `if payment` 会误入已付分支，路由需要明确比较具体枚举。

下面的 `status_of` 把已经收到但暂时不认识的业务码解释为未知。若响应连 `raw` 字段都没有，问题出在接口约定，程序需要暴露这个错误。

```python
def status_of(data):
    return {1: "paid", 2: "unpaid"}.get(data["raw"], "unknown")

assert status_of({"raw": 1}) == "paid"
assert status_of({"raw": 2}) == "unpaid"
assert status_of({"raw": 404}) == "unknown"
```

`data["raw"]` 检查上游有没有履行字段约定。码表的 `.get` 处理有字段但暂时不认识的值。改成 `data.get("raw")` 会让缺字段也悄悄进入 unknown。这里约定原始码是整数，真实客户端还要在入口验证类型。

父子图使用不同的键，所以在 `adapter` 里显式调用子图。若两张图本来就共享需要传递的状态键，可以直接把编译后的子图注册为节点。见 [LangGraph 子图的两种接法](https://docs.langchain.com/oss/python/langgraph/use-subgraphs)。

## 订单从父图交给子图，再怎样回来？

`agent_labs/a14_subgraph.py` 创建本地读取器，不连接支付系统。`build(fetch)` 把读取函数当作参数，因此成功、未付、超时都能走同一份图代码。

<<< @/../examples/agent_labs/a14_subgraph.py [agent_labs/a14_subgraph.py]

```text
{'order': 'A17', 'payment': 'paid', 'route': 'check_delivery'}
{'order': 'A17', 'payment': 'unpaid', 'route': 'stop_unpaid'}
{'order': 'A17', 'payment': 'unknown', 'route': 'manual_check'}
缺少字段 'raw'
```

1. 父图把 `order` 映射成子图的 `id`。第一次查询返回 `raw=1`，子图将它译成 `paid`。
2. 子图内部有 `id`、`raw` 和 `payment`，适配器只取回 `payment`。第三次读取抛出 `TimeoutError`，解码节点没有运行，适配器直接返回未知。
3. 父图保留原来的 `order`，合并 `payment` 后决定去向。`route` 只是动作标记，脚本没有真的发起人工请求。

最后一次输入是缺少 raw 的空字典。错误从 read 传到最外层演示代码，打印后才结束。把适配器写成 `except Exception` 就会吞掉这类接口变更。

::: details 如果接口明天增加业务码 10，会影响到父图吗？

当前版本不认识 10，支付结论为 `unknown`，下一步是 `manual_check`。供应方确认 10 代表成功之后，只需在适配层更新码表，父图依然按 `paid` 分支。下面是当前代码的真实行为。

```python
from agent_labs.a14_subgraph import build

child, parent = build(lambda order: {"raw": 10, "vendor_id": "v1"})
print(child.invoke({"id": "A17"}))
print(parent.invoke({"order": "A17"}))
```

```text
{'id': 'A17', 'raw': 10, 'payment': 'unknown'}
{'order': 'A17', 'payment': 'unknown', 'route': 'manual_check'}
```

`vendor_id` 在读取节点就被舍弃，原始码留在子图里。父图只看到业务结论。`test_subgraph` 和 `test_bad_reader` 分别覆盖正常分流和字段缺失。
:::

## 什么时候保留普通函数

单个格式化步骤直接用函数即可。多步协议要独立测试，或多条业务流程都要复用读取和解码时，再承担子图的适配、追踪与恢复成本。若子图会中断，恢复时调用它的父节点也可能从头执行，前面的写入需要防重。见[中断与子图](https://docs.langchain.com/oss/python/langgraph/interrupts)。

::: details 父图没有 raw，原始数据就彻底消失了吗？
这里只约束了公开返回值。子图的日志、追踪和检查点仍可能保留内部数据，各自的写入入口都要控制记录范围与访问权限。
:::

**工作流编排与记忆管理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)
