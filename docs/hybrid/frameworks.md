# LangChain4j 与 Spring AI 如何选择

团队已有一组 Java 接口，想加一个“确认收到订单”的助手。有人倾向在业务代码里逐步拼出提示词，有人希望只调用 `receipt.acknowledge("A17")`。先实现同一个任务，再根据维护成本选择。

### 本章的比较条件

两边都用 JDK 21，输入 A17，用户消息统一渲染成“订单 A17”，适配器都只做复述。配套工程固定 Spring AI 1.1.2 与 LangChain4j 1.8.0。两个框架的类名都有 `ChatModel`，接口和消息类型不同，本例用全限定名区分同名注解。

## 路线一，Spring AI 的客户端

```java
String second = ChatClient.create(new ReplayModel()).prompt()
        .user(u -> u.text("订单 {id}").param("id", "A17"))
        .call().content();
```

模板、参数和取值方式写在调用点。需要追加[会话记忆](./memory)或[检索增强](./rag)时，在创建客户端时添加 Advisor。也可以用普通的 Java Service 包住这段逻辑，只对 Controller 暴露方法。

## 路线二，LangChain4j 的 AI Services

```java
interface Receipt {
    @dev.langchain4j.service.UserMessage("订单 {{id}}")
    String acknowledge(@V("id") String id);
}
```

```java
var service = AiServices.create(Receipt.class, replay);
String first = service.acknowledge("A17");
```

`AiServices` 根据接口声明创建代理，调用时按 `@V` 绑定同名参数，再把消息交给选定的 `ChatModel`。JDK 动态代理或 MyBatis Mapper 的使用经验在这里有帮助。方法返回 `String` 只规定 Java 接收形式，模型仍可能生成错误内容。

观察两个框架的模板括号。Spring AI 这里写 `{id}`，AI Services 注解写 `{{id}}`。直接复制模板后若输出里还带变量名，在模型入口核对最后一条用户消息。

## 同一组输入能不能通过两条路线

<<< @/../examples/hybrid/ai/src/test/java/lab/ai/FrameworkTest.java [FrameworkTest.java]

在 IDEA 运行 `sameRequest`。LangChain4j 一侧的 `doChat` 从最后一条用户消息提取文本，另一侧复用[回放模型](./spring)。检查两次调用的断言和控制台。

```text
收到 订单 A17 / 收到 订单 A17
```

再运行 `toolRoundTrip`，观察一次包含工具的交互。这个实验在固定提问后直接注入一条模拟调用，便于验证代理如何调度 Java 方法。

| 断点 | 要看的对象 | 期望 |
|---|---|---|
| 第一次 `doChat` | `request.toolSpecifications()` | 含 `query_delivery` |
| `DeliveryAdapter.query_delivery` | 工具入参 | `A17` |
| 第二次 `doChat` | 最后的 `ToolExecutionResultMessage` | 调用号 `c1`，结果 `empty` |
| `service.acknowledge` 返回后 | Java 字符串 | `empty` |

[Spring AI 的例子](./tools)显式调用管理器处理一次工具请求。这里把带 LangChain4j `@Tool` 的适配对象交给 AI Services，由代理继续模型循环，最多允许两轮连续工具调用。两个例子共用 `DeliveryTools.query` 的校验逻辑。前者返回完整记录，后者仅抽取状态用于对照。对外 API 要统一 DTO 和错误语义，不能把两种返回值直接互换。

## 选择时如何做一次小实验

| 现有约束 | 优先试验 | 验收方式 |
|---|---|---|
| Spring Boot 应用，想复用 Bean 与统一拦截链 | Spring AI | 加入检索与追踪后，检查业务层是否仍简洁 |
| 业务团队习惯以接口维护多个助手 | LangChain4j AI Services | 检查提示词、参数到输出的映射是否容易断言 |
| 模型供应商有特定扩展字段 | 两边都做一次兼容验证 | 对比请求、流式响应、工具参数、用量和失败行为 |
| 已有 Python 多步图、检查点与回放题 | 保留 Python 编排，Java 管业务 | 先验证旧题，再核对跨服务耗时和故障恢复 |

如果团队考虑 Spring AI Alibaba，可先把它视作单独的候选集成方案。选定目标模型后复用上表的输入和测试，核对发布说明里所需的 Spring AI 及 Boot 版本。此实验没有引入它的依赖，也没有测试任何在线模型，因此不能从两次回放得出模型效果或性能排名。

::: details 自测 · 为什么只替换 import 后代码仍可能编译失败？
两个 `ChatModel` 方法签名不同。Spring AI 用 `call(Prompt)`，本例 LangChain4j 适配器实现 `doChat(ChatRequest)`。工具注解、模板、消息与转换器也属于各自的类型体系。
:::

::: details 面试追问 · 如何避免项目里同时维护两份工具逻辑？
把订单授权与查询放在框架无关的业务组件里。各自适配层负责声明工具、做类型转换和封装结果。选型完成后保留需要的依赖，对共用业务契约跑同一组反例。
:::

## 自己动手

在 IDEA 的 `sameRequest` 中把两处 A17 都改成 D20，再故意漏改其中一处。判断哪个断言能够区分“两个实现一致”和“两个实现都满足要求”。

::: details 展开参考解法与验收结果
将两条断言写成下面这样。

```java
assertEquals("收到 订单 D20", first);
assertEquals(first, second);
```

只改第一条路线并同步期望值时，第二个断言失败。两边都错成 A17 时，第一个断言失败。框架对照既要有相互比较，也要有独立的标准答案。
:::

延伸阅读 · [LangChain4j AI Services](https://docs.langchain4j.dev/tutorials/ai-services/) · [LangChain4j 工具调用](https://docs.langchain4j.dev/tutorials/tools/) · [Spring AI ChatClient](https://docs.spring.io/spring-ai/reference/1.1/api/chatclient.html)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
