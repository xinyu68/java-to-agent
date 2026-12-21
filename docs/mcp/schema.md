<script setup>
import McpLab from '../.vitepress/theme/McpLab.vue'
</script>

# 参数校验与结构化返回

传入 `{"order_id":"A17","owner":"bob"}`。如果接口忽略了多余的 owner，原查询可能仍会返回结果。即便业务没有采用这个值，调用者也无法知道自己拼错了请求。这里选择严格契约，让不属于协议的字段在业务函数执行前就被拒绝。

## 先分开四份数据

| 数据 | 由谁给出 | 用处 |
|---|---|---|
| `inputSchema` | 服务端 | 说明可以传什么 |
| `arguments` | 客户端 | 本次实际参数 |
| `outputSchema` | 服务端 | 说明成功结果的结构 |
| `structuredContent` | 工具执行结果 | 程序读取的实际值 |

协议报文中使用驼峰名，SDK 的 Python 对象用 `input_schema`、`output_schema` 和 `structured_content`。可以将它们对应到 Java 入参 DTO、响应 DTO 和一次具体的服务调用。

## 为什么用同一个 Query 做两次工作

用官方 SDK 2.4.0 直接把普通单参数函数注册成工具时，实测多余字段可能被忽略。为使本例的顶层参数严格匹配，`Query` 同时负责生成对外描述和校验真正传入的字典。这样客户端看到的约束与服务端执行的约束一致。

`Delivery` 用 `Literal` 限定合法状态。不可见的订单会走工具错误分支，不能冒充一种成功的发放结果。

<<< @/../examples/mcp_labs/m07_schema.py [mcp_labs/m07_schema.py]

```text
False
['empty', 'timeout', 'sent']
False {'order_id': 'A17', 'status': 'empty'}
True None
True None
```

第一行 False 表示输入结构不允许额外属性。第二行是输出中 status 的枚举值。后面三行的首列是 `is_error`。A17 返回正常对象，小写 a17 与多带 owner 的两次请求都在验证阶段失败，因此没有结构化业务结果。

## 沿着一次请求读代码

1. 调用 `list_tools` 时，从父类拿到工具描述，将目标工具的输入声明换成 `Query.model_json_schema()`。
2. 发起 `call_tool` 时，先执行 `Query.model_validate`。`strict=True` 控制类型转换，`extra="forbid"` 拒绝额外字段。
3. 校验通过后将数据转回普通字典，再交给父类执行已注册的函数。校验失败时只暴露必要的修正提示。
4. 成功分支由 `Delivery` 构造响应。调用方读实际字段，不需要从“发放为空”这样的自然语言中猜状态。

这是让顶层字段保持 `order_id` 的一种教学实现。若改成函数接收 `query: Query`，通常也能得到模型校验，但参数就会多包一层 `{"query":{"order_id":"A17"}}`，老调用方要同步修改。

## 验证一份真实的参数对象

只在下面编辑 `arguments` 的内容。分别尝试省略字段、使用小写字母、加入 owner，以及使用格式正确但未获授权的 B01。最后一种输入能通过格式检查，能否查询还要由业务权限决定。

<McpLab mode="schema" />

::: details 自测 · 只在工具描述里写 additionalProperties=false 足够吗？
接口描述给客户端提供约束信息。可以绕过界面直接发送请求的调用方仍然存在，因此服务端要实际校验参数。
:::

::: details 面试追问 · 向 status 枚举增加一个取值是否兼容？
旧客户端可能只接受原来的三种值。先检查客户端遇到未知状态时的行为，再决定灰度发布或升级契约。不能把未知值悄悄映射为空记录。
:::

## 上游改一个枚举，为什么老客户端会坏

假设工具还是 `query_delivery`，但新版本增加了 `delayed`。旧服务返回 `sent`、`empty` 或 `timeout`。输入格式一个字都没变，旧版消费者的穷举判断仍可能走入默认分支。

| 契约变化 | 谁可能受影响 | 发布前的对照 |
|---|---|---|
| 新增必填输入 `region` | 只会发送 order_id 的旧客户端 | 用旧请求实际调用，计划兼容期或单独命名新工具 |
| 新增返回状态 delayed | 只认识三种值的调用方 | 把新值喂给旧解析器，确认进入未知或拒绝分支 |
| 新增返回字段 | 设置了 extra=forbid 的严格消费者 | 用完整回包做反序列化测试 |
| 修改描述但保持字段不变 | 根据描述选工具的模型 | 复跑相近工具选择题，单测字段不够 |

在 PyCharm 打开 `tests/test_mcp.py` 的 `test_rejected_observation`。两组模拟结果分别是订单编号不符和状态未知。它们都不能进入图状态，也不能创建工单。这样能区分“SDK 收到了合法对象”和“业务可以依赖这个观察”。

## 自己动手

在 PyCharm 中运行 `mcp_labs/m07_schema.py`。给循环增加 `{"order_id":"B01"}` 和 `{"order_id":"D20"}`。在 `query_delivery` 函数第一行打断点，观察哪些调用能进入函数。

::: details 展开参考解法与验收结果
a17 与多余 owner 在进入函数前被拒绝。B01 格式合法，可以进入函数，但不在可见样本里，返回工具错误。D20 返回 sent。三种失败都可能显示 True None，断点能帮助区分失败位置。
:::

**从零开发 MCP Server** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [结构化输出](https://py.sdk.modelcontextprotocol.io/servers/structured-output/) · [Pydantic 字段约束](https://docs.pydantic.dev/latest/concepts/fields/) · [工具协议](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
