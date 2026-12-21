# 子图与复杂工作流

支付系统返回内部编码，排查流程只需要支付事实。如果所有节点都知道底层字段，一次接口升级可能牵连整张图。把一段有独立输入、转换和输出的流程封成子图，可以把变化限制在边界内。

## 先写字段映射

| 父图字段 | 子图字段 | 谁负责转换 |
|---|---|---|
| order | id | 入口适配器 |
| 无 | raw | 子图内部读取 |
| paid | paid | 只返回审核过的字段 |

本例约定 200 和 404 是课堂数据源的两种模拟编码。真实接口的 HTTP 200 只能说明请求成功，还要读业务响应才能确定支付状态。

## 两张图怎样连接

父子状态不同，使用普通函数完成适配。若二者直接共享状态键，也可以把已编译子图注册为节点。

<<< @/../examples/agent_labs/a14_subgraph.py [agent_labs/a14_subgraph.py]

```text
{'order': 'A17', 'paid': True}
```

父图只知道 order 和 paid。`raw` 留在子图，方便独立替换实现。可以单独调用 `payment.invoke({"id":"A17"})` 查看子图结果，与父图对照。

## 什么时候不需要子图

一个格式化函数直接写成普通节点即可。出现可独立测试的多步协议，或几条业务链路需要复用同一段查询时，子图更有价值。代价是要维护字段转换、嵌套执行记录和恢复边界。

如果子图会挂起，恢复时调用子图的父节点也可能重新执行。不要先写数据库再调用一个可能中断的子图，除非写入可以安全重放。

::: details 自测 · 过滤输出后，内部数据就彻底消失了吗？
父图输出不会携带 raw，但日志、追踪或子图检查点仍可能保留它。敏感数据要在各自的存储和日志入口控制。
:::

::: details 面试追问 · 如何替换内部数据源而不改父图？
保留适配器输入输出，围绕父图的公开字段编写契约测试。新增状态无法表达时先更新契约，避免把未知伪装成未支付。
:::

## 给子图增加一个真正的失败出口

假设数据源新增第三种情况，读取超时。原来的布尔字段只表达 True 或 False。若把超时转换为 False，父图就会把“没查到结果”解释成“未付款”。先修改公开契约，再处理预期内的异常。

```python [独立运行 · 测试适配器，不需要子图实例]
def status_of(fetch, order):
    try:
        internal = fetch({"id": order})
    except TimeoutError:
        return {"payment": "unknown"}
    code = internal["raw"]
    # 这两个数只代表约定好的课堂业务编码。
    return {"payment": {1: "paid", 2: "unpaid"}.get(code, "unknown")}

def timeout(payload):
    raise TimeoutError("查询超时")

for fetch in (lambda payload: {"raw": 1}, lambda payload: {"raw": 2}, timeout):
    print(status_of(fetch, "A17"))
```

预期依次为 paid、unpaid、unknown。这里另用 1、2 表示经适配的付款业务码。原脚本里的 404 不能直接套进“未支付”。若上游删除了 raw 字段，测试应暴露 KeyError，提醒维护者接口契约变化。用笼统的异常捕获把所有问题吞成 unknown，会掩盖这类兼容性错误。

**接回图时改三处。** 先改父图公开字段，将 paid 换成 payment。再让适配器只返回新的 payment 枚举值。最后在父图写清三条路由，unknown 进入受限重试或人工复核。用同一批输入分别调用子图、适配器和父图，确认对外结果没有 raw。

## 自己动手

在 PyCharm 中运行 `agent_labs/a14_subgraph.py`。修改内部成功编码为 1，同时调整解码节点。检查父图输出是否改变。

::: details 展开参考解法与验收结果
把 read 的 200 和 decode 的 200 同时改为 1，仍应得到 `paid=True`。只改一处会错误变成 False。再确认父图没有 raw 键。
:::

**工作流编排与记忆管理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [子图](https://docs.langchain.com/oss/python/langgraph/use-subgraphs) · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts)
