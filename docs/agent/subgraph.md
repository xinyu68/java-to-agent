# 子图与复杂工作流

排查 A17 的时候，付款接口超时了。你会让系统提示“尚未付款”，还是暂缓下结论？如果付款节点只返回 `paid: bool`，无论填 True 还是 False 都在编造事实。我们要把只有两种结果的查询改成三条可以单独验收的路径。

## 从旧代码找出错误分支

在 PyCharm 中打开 [配套工程](/workshop.zip)中的 `document-workshop`，选择 Python 3.12 项目解释器。新建一个空文件，先写下面的判断。这里的 200 和 404 是**旧练习自定义的模拟码**。HTTP 200 表示请求成功，无法单独证明支付成功。

```python [独立运行 · 旧方案]
def decode_old(raw):
    return {"paid": raw == 200}

for code in (200, 404, 1, 2):
    print(code, decode_old(code))
```

四次输出依次为 True、False、False、False。现在上游明确约定业务码 1 表示已付，2 表示未付。只改读取节点，原来的 `== 200` 就会把已付款也解释成未付。如果把超时处理成 404，问题更隐蔽，程序正常结束，用户收到的答案却错了。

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

## 先手写解码，再接进图

用三步迁移旧方案。先把 `Public.paid` 改成 `payment`，列出允许值。再替换 `read` 和 `decode`。最后把旧的 `if paid` 改成按值分支。Python 中字符串 `"unpaid"` 和 `"unknown"` 都是真值，沿用 `if payment` 会误入已付分支。

先在空文件里写 `status_of(data)`。要求 1、2 以外的业务码都进入 unknown，没有 raw 则暴露字段错误。试着解释为什么这里需要两种失败方式。

::: details 对照你的解码函数
```python
def status_of(data):
    return {1: "paid", 2: "unpaid"}.get(data["raw"], "unknown")

assert status_of({"raw": 1}) == "paid"
assert status_of({"raw": 2}) == "unpaid"
assert status_of({"raw": 404}) == "unknown"
```

`data["raw"]` 检查上游有没有履行字段约定。码表的 `.get` 处理有字段但暂时不认识的值。改成 `data.get("raw")` 会让缺字段也悄悄进入 unknown。这个练习约定原始码是整数，真实客户端还要在入口验证类型。
:::

父子图使用不同的键，所以在 `adapter` 里显式调用子图。若两张图本来就共享需要传递的状态键，可以直接把编译后的子图注册为节点。见 [LangGraph 子图的两种接法](https://docs.langchain.com/oss/python/langgraph/use-subgraphs)。

## 在三处断点追一笔订单

右键运行 `agent_labs/a14_subgraph.py`。它创建本地读取器，不连接支付系统。`build(fetch)` 把读取函数当作参数，因此成功、未付、超时都能走同一份图代码。

<<< @/../examples/agent_labs/a14_subgraph.py [agent_labs/a14_subgraph.py]

```text
{'order': 'A17', 'payment': 'paid', 'route': 'check_delivery'}
{'order': 'A17', 'payment': 'unpaid', 'route': 'stop_unpaid'}
{'order': 'A17', 'payment': 'unknown', 'route': 'manual_check'}
缺少字段 'raw'
```

1. 在 `data = fetch(state["id"])` 停下，单步看 `state` 里只有 id。第一次读回 raw 为 1。
2. 在 `return {"payment": result["payment"]}` 停下，比较 `result` 的三个字段和本次返回的一个字段。第三次读取会跳到 `except TimeoutError`，解码节点没有运行。
3. 在父图的路由函数看 `s["payment"]`。父图保留原来的 order，合并本次更新的 payment，再进入对应节点记录 route。这里的 route 是下一种业务动作的标记，脚本没有真的向人工系统发请求。

最后一次输入是缺少 raw 的空字典。错误从 read 传到最外层演示代码，打印后才结束。把适配器写成 `except Exception` 就会吞掉这类接口变更。

::: details 动手验收 · 能把一个新成功码接进来，同时不让父图暴露内部数据吗？
把读取器改为 `lambda order: {"raw": 10, "vendor_id": "v1"}`。先检查新码进入 manual_check，确认约定后将 10 加入码表。在同一脚本末尾加两条断言，分别检查子图与父图。

```python
child, parent = build(lambda order: {"raw": 10, "vendor_id": "v1"})
assert child.invoke({"id": "A17"})["raw"] == 10
assert parent.invoke({"order": "A17"}) == {
    "order": "A17", "payment": "paid", "route": "check_delivery"
}
```

再运行 `tests/test_agent_practice.py` 的 `test_subgraph` 和 `test_bad_reader`，确认先前的超时、缺字段两条路径仍然有效。
:::

## 什么时候保留普通函数

单个格式化步骤直接用函数即可。多步协议要独立测试，或多条业务流程都要复用读取和解码时，再承担子图的适配、追踪与恢复成本。若子图会中断，恢复时调用它的父节点也可能从头执行，前面的写入需要防重。见[中断与子图](https://docs.langchain.com/oss/python/langgraph/interrupts)。

::: details 面试追问 · 父图没有 raw，原始数据就彻底消失了吗？
这里只约束了公开返回值。子图的日志、追踪和检查点仍可能保留内部数据，各自的写入入口都要控制记录范围与访问权限。
:::

**工作流编排与记忆管理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)
