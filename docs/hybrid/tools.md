# Spring AI Tool Calling

“查询 A17 的发放状态”可以得到两份完全不同的模型回复。一份是自然语言“已发放”，另一份是一张待执行的请求单，写着 `query_delivery` 和订单号。前者可能没有证据，后者还需要程序检查并执行。

本章把模型提出请求的那一步固定下来，让你亲眼看到 Spring AI 如何调用 Java 方法，再把结果放回对话。这条链路**不占用端口、不调用模型供应商**。

## 一次工具调用经过哪些边界

```text
用户提问        查询 A17 的发放状态
助手提出请求    id=c1  name=query_delivery  arguments={"order_id":"A17"}
应用执行        Java 方法读取一条合成记录
工具结果        id=c1  {"order_id":"A17","status":"empty"}
```

`c1` 标识本轮的某次调用，便于把结果配回正确的请求。`A17` 标识订单。它们的作用不同，尤其不能拿一次模型生成的调用号代替创建工单的业务幂等键。

## 将一个 Java 方法变成工具

```java
@Tool(name = "query_delivery",
        description = "只读查询发放，empty 表示查空，sent 表示已发放，timeout 表示未知")
public Delivery query(@ToolParam(description = "订单号，如 A17") String order_id) {
    if (order_id == null || !order_id.matches("[A-Z][0-9]{2}")) {
        throw new IllegalArgumentException("invalid_order_id");
    }
    Delivery result = lookup.apply(order_id);
    if (result == null || !order_id.equals(result.order_id()) || result.status() == null
            || !Set.of("empty", "timeout", "sent", "not_found").contains(result.status())) {
        throw new IllegalStateException("invalid_delivery");
    }
    return result;
}
```

`@Tool` 给出模型可见的名字和用途，`@ToolParam` 补充参数说明。参数名会出现在工具契约里，本例有意保持 `order_id` 与 Python 一致。保留编译器的方法参数名信息，核对最终生成的 Schema，不要只看源码。

::: details 查看完整工具，重点看 lookup 前后的检查

<<< @/../examples/hybrid/ai/src/main/java/lab/ai/DeliveryTools.java [DeliveryTools.java]

本章只用接受 `Function` 的构造器。`classroom()` 会连接 Java 业务服务，留到[MCP Server](./mcp-server)再使用。
:::

把读取动作放进构造函数传入的 `lookup`，就能只替换数据来源。测试用 Lambda 返回查空，也能模拟下游返回其他订单。即使参数格式合法，下游也必须根据用户身份校验订单归属。工具参数不允许模型替用户选择身份。

## 让框架真正执行一次

<<< @/../examples/hybrid/ai/src/test/java/lab/ai/ToolTest.java [ToolTest.java]

建议在 IDEA 里从 `read()` 开始调试。

1. `ToolCallbacks.from(tools)` 根据方法签名和注解建立回调。将其放入本次 `ToolCallingChatOptions`，限定可执行的工具集合。
2. `AssistantMessage.ToolCall` 模拟供应商返回的调用请求。`arguments` 是 JSON 文本，尚未变成 Java 参数。
3. `executeToolCalls` 匹配回调并执行。断点放在 `query`，此时 `order_id` 已经是 `"A17"`。
4. 回看 `conversationHistory()` 最后一个工具消息。取首个结果，检查调用 ID 和正文。

```json
{"order_id":"A17","status":"empty"}
```

这次手动执行只走一轮，得到的是工具证据。要让模型继续解释，可以把包含工具结果的历史构造为下一次 Prompt，让支持工具的模型继续生成，并限制轮数和总耗时。某些适配器能在内部执行工具循环，接入前先决定由谁负责，避免对同一请求重复执行。一次可能有多个调用，本例只取第一个，因为模型样本只发出了一条。

## 什么时候应该阻断

| 情况 | 应用动作 |
|---|---|
| `A/17` 或空值 | 在访问下游之前拒绝参数 |
| 查询 A17，返回 P40 | 拒绝使用这份返回值，排查数据串单 |
| 查询 T30，得到 `timeout` | 保留未知状态，不能当作查询成功且没有记录 |
| 模型要求创建工单 | 本轮只注册了查询工具，没有写入权限 |

[第四篇 Python 的工具循环](../llm/loop)用函数表查找实现。这里查找、反序列化与结果封装由框架承担。权限校验、审批条件和业务状态转换仍由应用决定。

::: details 自测 · 工具描述里写了“只读”，是否足以阻止写入？
描述只影响选择和理解。实现应连接只读接口、限制服务身份的权限，只注册所需的工具。通过测试确认非法参数不会访问下游。
:::

::: details 面试追问 · 这组测试证明模型一定会选择正确工具吗？
测试从固定的调用请求开始，验证的是执行和回填。要测选择能力，还要准备该调用、不该调用、缺参数、歧义等真实提问，统计误调与漏调。
:::

## 自己动手

在 IDEA 运行 `ToolTest` 的四项测试。保持订单号正确，令模拟下游返回未约定的状态 `"delayed"`，看它会不会悄悄混进工具消息。

::: details 展开参考解法与验收结果
```java
@Test
void newStatusNeedsReview() {
    var tools = new DeliveryTools(id -> new DeliveryTools.Delivery(id, "delayed"));
    var error = assertThrows(IllegalStateException.class, () -> tools.query("A17"));
    assertEquals("invalid_delivery", error.getMessage());
}
```

先明确新状态的业务含义，再同步 Java 枚举或白名单、工具描述、Python 消费端和评估题，不能只改其中一处。
:::

延伸阅读 · [Spring AI 1.1 Tool Calling](https://docs.spring.io/spring-ai/reference/1.1/api/tools.html)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
