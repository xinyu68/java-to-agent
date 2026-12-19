# Tools 工具开发

你在 Java 里给服务方法起名 `lookup`，调用方还能从所属接口和包名推断上下文。模型面对的可能是几十个平铺的工具名字。若三个都叫 lookup，它就很难选对发放查询。

## 一份工具描述应该解决哪几个问题

| 描述内容 | 本例约定 | 影响 |
|---|---|---|
| 工具名 | `query_delivery` | 客户端调用时使用的稳定名称 |
| 用途 | 读取一笔订单的发放信息 | 与付款查询区分 |
| 参数 | `order_id`，例如 A17 | 明确编号类型和必填项 |
| 状态含义 | empty 与 timeout 分开 | 防止后续误判 |
| 行为提示 | 只读 | 便于客户端展示工具风险 |

## 从函数定义读出 Schema

`Annotated` 把附加信息绑定到字符串类型，`Field` 提供字段描述和格式约束。正则 `^[A-Z][0-9]{2}$` 表示从开头到结尾恰好一位大写英文字母和两位 ASCII 数字。这里把类型别名写在装饰器前面，函数签名更容易读。

运行前猜一猜，客户端看到的名字是 lookup 还是 query_delivery？

<<< @/../examples/mcp_labs/m06_tools.py [mcp_labs/m06_tools.py]

```text
query_delivery
查询订单的发放结果。empty 表示未查到记录，timeout 表示状态未知。
['order_id']
^[A-Z][0-9]{2}$
True
```

第一行是显式指定的对外名称，重构内部函数时可以保持它不变。第二行来自函数文档字符串。第三行的 required 来自没有默认值的参数。第四行是输入 Schema 中的约束。末行来自只读提示。

## 不要把提示当成权限

`readOnlyHint=True` 描述工具行为，不能阻止实现代码写数据库。服务端依然要采用只读权限，校验当前身份并限制查询范围。外部工具自行提供的提示也应结合服务来源判断可信度。

把工具拆得过细会增加往返次数，合并得太宽又容易暴露多余操作。一个实用标准是调用方是否能够单独解释一次授权。例如“允许读取这张订单的发放结果”比“允许执行任意业务查询”清楚得多。

还有一个细节。`required` 只说明必须包含哪些字段，不能据此推断其他字段都被禁止。[下一章](./schema)会真正传入一个多余字段做验证。

::: details 自测 · 把函数名改成 lookup_v2，调用方还要改吗？
此处装饰器显式指定了名称。只要参数和结果约定也兼容，外部仍通过 query_delivery 调用。若依赖默认函数名注册，改名就可能改变公开接口。
:::

::: details 面试追问 · 工具参数中是否应该暴露 owner？
本例查询当前用户可访问的订单，身份由已认证的上下文提供。若客服有跨用户查询职责，需要另行建模权限范围、审计与业务归属。
:::

## 自己动手

在 PyCharm 中运行 `mcp_labs/m06_tools.py`。将 `name="query_delivery"` 从装饰器中去掉。再恢复它，并把文档字符串改成只写“查询”。

::: details 展开参考解法与验收结果
第一次列表中的名称变为 lookup。第二次公开名称恢复，description 只剩“查询”。对照原输出，检查工具清单是否还能告诉使用者该查什么、何时应停止判断。
:::

**从零开发 MCP Server** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [工具注册](https://py.sdk.modelcontextprotocol.io/servers/tools/) · [工具协议](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) · [Pydantic 字段约束](https://docs.pydantic.dev/latest/concepts/fields/)
