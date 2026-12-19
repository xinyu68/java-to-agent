# 使用 Spring AI 开发 MCP Server

在[第一次联调](./first-call)里，Python 需要知道 Java 的 URL、请求头和响应格式。现在换一个要求。另一个支持 MCP 的客户端也想复用这项查询，希望启动后直接发现工具名与参数。由谁维护这些信息？

我们在已有的业务接口前加一个独立的 Java 服务。它向客户端描述工具，把调用转换为业务请求，再将结果送回。原订单服务继续负责数据权限和业务含义。

```text
Python 客户端         Java MCP 服务              Java 业务服务
发现工具       ───→   8022 /mcp
              ←───   query_delivery(order_id)
调用 A17       ───→   检查参数          ───→    8021 /delivery/A17
              ←───   检查并编码结果     ←───    {"order_id":"A17","status":"empty"}
```

**本章只提供合成身份 Alice 的本机只读服务。** 端口 8022 没有给不同用户签发或校验独立身份，能连上本机端口的进程都可能使用这份课堂权限。不要把它暴露给局域网或公网，更不要把课堂口令替换成真实业务凭据。

## 先选传输方式，再注册工具

在 IntelliJ IDEA 打开 `hybrid/ai/pom.xml`，确认是 JDK 21。工程使用 Spring Boot 3.5.10、Spring AI 1.1.2，版本由 [Maven 文件](./spring)固定。引入的关键依赖如下。

```xml
<dependency>
    <groupId>org.springframework.ai</groupId>
    <artifactId>spring-ai-starter-mcp-server-webmvc</artifactId>
</dependency>
```

这里采用 WebMVC 的同步工具处理方式，通过 Streamable HTTP 接入已有 Python MCP 客户端。配置放在 `src/main/resources/application.properties`。

<<< @/../examples/hybrid/ai/src/main/resources/application.properties [application.properties]

`server.address` 和 `server.port` 决定监听范围。`spring.ai.mcp.server.protocol=STREAMABLE` 指定传输，后面的路径属性指定 HTTP 端点。协议版本要由两端共同支持，不能靠修改 URL 强行兼容。

## 给 Spring 一个工具提供者

[工具调用一章](./tools)里已有一个经过测试的 Java 方法。这里用 `MethodToolCallbackProvider` 把声明为 `@Tool` 的方法转成框架回调，作为 Bean 交给 MCP Server 的自动配置。

```java
@Bean
ToolCallbackProvider deliveryProvider() {
    return MethodToolCallbackProvider.builder()
            .toolObjects(DeliveryTools.classroom()).build();
}
```

这个服务不依赖在线模型。客户端可以直接发起工具调用，Server 只执行业务方法。`AiApplication` 中的另一个端点 `/stream` 是[普通 SSE 实验](./stream)，不能把 MCP 客户端指向它。

::: details 展开整个启动类

<<< @/../examples/hybrid/ai/src/main/java/lab/ai/AiApplication.java [AiApplication.java]
:::

## 沿着工具方法读到业务接口

<<< @/../examples/hybrid/ai/src/main/java/lab/ai/DeliveryTools.java [DeliveryTools.java]

从 `classroom()` 开始读。它创建一个 `RestClient`，固定业务地址和课堂凭据。创建客户端时尚未请求业务接口，拿到有效订单号才发 GET。连接超时设为 1 秒，读取超时设为 2 秒，二者各自约束对应阶段，不能把两者相加当成精确的端到端截止时间。

再看 `query`。输入字段是 `order_id`，应用校验一位大写英文字母加两位数字。框架生成的 Schema 说明必填字符串，正则约束由方法体执行。下游响应必须属于同一订单，状态也要在允许集合中。

| 下游行为 | 工具处理 | 客户端要保留的含义 |
|---|---|---|
| 200，`empty` | 返回原状态 | 成功查空 |
| 200，`sent` | 返回原状态 | 已发放 |
| 200，`timeout` | 返回原状态 | 有一条业务结果，内容是状态未知 |
| 404 | 映射为 `not_found` | 订单不可见或不存在 |
| 无法连接、读取超时、其他 HTTP 失败 | 抛出 `delivery_unavailable` | 本次工具执行失败，不能造出订单事实 |

权限校验仍由 8021 执行。即使工具调用参数中带了其他人的名字，客户端也不能用它切换身份。正式多用户应用要在 MCP 接入处认证调用者，通过受控授权把身份传到业务端，不能沿用这里的固定口令。

## 两个 Java 进程如何验收

1. 在 IDEA 先运行 `hybrid/business` 的 `BusinessApplication.main`，确认业务端口 8021 可用。
2. 再运行 `hybrid/ai` 的 `AiApplication.main`，确认 8022 已监听，启动日志应有 `Registered tools: 1`。端口启动成功只能说明进程在监听。
3. 在 PyCharm 使用配套 Python 3.12 环境运行 `verify_hybrid_mcp.py`。它用 `mode="legacy"` 建立兼容握手，先列出工具，再对四个样本分别核对订单号和状态。前五行关键输出如下。

```text
query_delivery ['order_id']
A17 empty
D20 sent
T30 timeout
B01 not_found
```

若工具名存在但调用失败，先查 8021 的监听、课堂身份和接口路径。若返回参数名是 `arg0`，检查 Java 编译器的参数名保留设置，重新用 Maven 导入并编译。直接在浏览器地址栏输入 `/mcp` 不能完成工具发现，按[下一章的 Python 客户端](./mcp-client)逐层检查握手、契约和结果。

::: details 自测 · 业务 HTTP 返回 200 且状态为 timeout，可以说 MCP 调用超时了吗？
不能。此时工具已经成功拿到一份业务证据，只是证据表明发放状态未知。连接 8021 失败与等待 8022 响应超过客户端截止时间都是另外的故障。
:::

::: details 面试追问 · 为什么选择独立进程？
已有 Java 8 业务服务继续提供稳定 HTTP 契约，新服务独立采用 JDK 21 和 Spring AI。代价是多一跳网络、额外启动与观测工作。如果只有单个固定调用者，直接接 HTTP 也可以更简单。
:::

## 自己动手

保留 8022，暂时只停止自己的 8021 教学服务。重新运行 `verify_hybrid_mcp.py`，判断会先丢失工具列表，还是先在调用阶段失败。实验后恢复 8021，再跑一遍。

::: details 展开参考解法与验收结果
工具注册和发现不依赖业务查询，因此仍然能看到 `query_delivery` 和 `order_id`。第一个 A17 调用就无法获得有效结果，脚本应在调用或校验阶段失败。恢复服务后，四个订单的结果应与表格一致。若连工具名都没有显示，先确认停止的是哪个进程。
:::

延伸阅读 · [Spring AI 1.1 MCP Server Starter](https://docs.spring.io/spring-ai/reference/1.1/api/mcp/mcp-server-boot-starter-docs.html) · [第七篇 Streamable HTTP](../mcp/http)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
