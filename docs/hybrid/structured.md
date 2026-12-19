# 结构化输出与 Java 对象映射

模型返回了一份格式工整的 JSON，服务成功把它反序列化成 Java 对象。提交前发现，原本查询的订单明明是 A17，报告里却写成了 D20。

```json
{"orderId":"D20","state":"EMPTY"}
```

这个响应能通过字段类型校验，订单号格式也正确。想拦住它，需要在应用里保留**本次请求的订单号和独立查询得到的证据**。

## 给模型一个窄的输出契约

先把发放结果分成三种课堂报告状态。查询成功但是查空用 `EMPTY`，已发放用 `SENT`，业务查询超时用 `UNKNOWN`。对于无权查看或没有这个订单的情况，直接在业务层停止处理，避免把不可见订单送进生成环节。

```java
enum State { EMPTY, SENT, UNKNOWN }

record Report(String orderId, State state) {
    Report {
        if (orderId == null || !orderId.matches("[A-Z][0-9]{2}") || state == null) {
            throw new IllegalArgumentException("invalid_report");
        }
    }
}
```

这是 Java 21 的 record。紧凑构造器在对象创建时执行校验。写成普通的 `record Report(String orderId, State state) {}` 也能编译，却不会自动拒绝空字段。若项目统一使用 Bean Validation，也可以给 DTO 标注约束，再在转换后显式调用验证器。模型输出没有经过 Controller 的入参校验流程。

## 从模式描述走到业务判断

[Python 里的 Pydantic](../llm/schema)可以由同一个类型定义生成 JSON Schema 并校验结果。本例把工作分给两个角色。

1. `BeanOutputConverter<Report>` 根据类型生成格式说明，转换返回文本。用 `converter.getJsonSchema()` 能在断点中检查字段、枚举和名称。
2. 应用比较请求、证据和结果，拒绝跨订单及状态冲突。生成结果没有权限改变原始证据。

<<< @/../examples/hybrid/ai/src/test/java/lab/ai/StructuredTest.java [StructuredTest.java]

读 `check` 时先找参数。`orderId` 和 `evidence` 来自可信业务侧，`fixture` 是预先写好的模拟模型回答。这里使用真实的 `ChatClient.call().entity(converter)` 完成转换。探针检查模型收到的指令中确实包含 `orderId`。模型适配器不会替你检查业务信息。

```text
输入      A17，查询成功但发放记录为空
输出原文  {"orderId":"A17","state":"EMPTY"}
Java 对象 Report[orderId=A17, state=EMPTY]
```

对这道题，如果业务只需要原样返回两个字段，直接从可信结果创建对象即可。教学里故意让模型重述，方便观察它可能改动的内容。真实报告可以让模型撰写解释，订单号、金额、状态由服务端原样附加。

## 把失败定位到一层

| 输入变化 | 首先检查 | 如何处理 |
|---|---|---|
| JSON 少一个右括号 | 原始响应是否截断 | 记录结束原因，按预算决定是否重新生成 |
| 枚举收到 `"DONE"` | 枚举映射和约定版本 | 拒绝未知值，避免默认映射成成功 |
| 缺失状态或给了 `null` | 对象构造与校验 | 拒绝构造不完整的报告 |
| D20 与 A17 串单 | 请求绑定 | 拒绝这份报告，排查上下文和缓存键 |
| 证据为 UNKNOWN，却返回 EMPTY | 业务一致性 | 保留未知，阻止复核或补发动作 |

把 Schema 放进提示词属于格式引导。供应商提供的原生结构化输出可能支持更强的生成约束，需要查具体模型和字段支持范围。两种做法都没有把数据库里的真实订单绑定到报告上。

::: details 自测 · 为什么 unknown 不能自动等价成 empty？
业务超时意味着证据不足，查空意味着本次成功查询没有记录。两者会触发不同的后续处理。如果都映射成查空，短时服务异常就可能批量制造错误工单。
:::

::: details 面试追问 · 转换异常可以统一重试三次吗？
先区分可恢复的截断和固定的契约冲突。重复投递不兼容的类型会持续失败。订单错配还要检查是否存在跨用户问题，不能把它当成普通格式错误吞掉。
:::

## 自己动手

在 IntelliJ IDEA 运行 `StructuredTest`，核对正常、错单和缺字段三个分支。再添加 T30 的反例，要求 JSON 合法、订单号正确，但状态和证据冲突。让测试断言失败发生在业务核对阶段。

::: details 展开参考解法与验收结果
```java
@Test
void timeoutCannotBecomeEmpty() {
    String json = """
            {"orderId":"T30","state":"EMPTY"}
            """;
    var failure = assertThrows(IllegalStateException.class,
            () -> check("T30", State.UNKNOWN, json));
    assertEquals("evidence_conflict", failure.getMessage());
}
```

把 JSON 的 `EMPTY` 换成 `UNKNOWN` 后，调用应成功返回对象。此时要把“预期异常”的断言换成正常的结果断言。
:::

延伸阅读 · [Spring AI 输出转换器](https://docs.spring.io/spring-ai/reference/api/structured-output-converter.html) · [第四篇的业务校验](../llm/validation)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
