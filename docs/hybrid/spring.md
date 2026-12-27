# Spring AI 架构与第一个应用

把订单号 A17 交给一个 Java 程序，要求它只回复“收到 A17”。连这一步都不稳定时，接下来就很难查清是提示词拼错、模型接口不通，还是网络凭据有问题。

这一章做一次能在断点中跟完的调用。**使用 Spring AI 的消息和响应对象，把访问模型供应商的最后一步换成本地回放。** 第一次导入 Maven 需要下载依赖，测试用不到 API Key，也不用启动 Python。

## 从一次调用看清四个角色

| 角色 | 输入和输出 | 更换供应商时要检查什么 |
|---|---|---|
| `Prompt` | 消息列表与请求选项 | 哪些角色和选项受支持 |
| `ChatModel` | 同步接收 Prompt，交回 ChatResponse | 供应商的地址、认证、模型名、超时 |
| `Generation` | 一条候选结果，含助手消息 | 文本、结束原因、工具请求 |
| `ChatClient` | 在模型上组合模板、Advisor 和返回格式 | 哪些约束来自应用，哪些由模型保证 |

[第四篇的 Python 调用](../llm/first)用一段程序发请求、取结果。Java 接入时也可以先从最短调用开始。下列三行放在 JUnit 的测试方法内。

```java
var response = new ReplayModel().call(new Prompt("A17"));
String text = response.getResult().getOutput().getText();
assertEquals("收到 A17", text);
```

这三行把输入包装起来，再把输出一层层取出来。`new Prompt("A17")` 生成一条用户消息，模型读取它，再创建一条助手消息。`getResult()` 取首个候选，`getOutput()` 取这条候选的消息，最后取文本。本例固定有一个文本候选。接真实模型时要先检查是否返回有效候选，以及模型是否要求调用工具，见[工具调用](./tools)。

## 先看模型适配器

<<< @/../examples/hybrid/ai/src/main/java/lab/ai/ReplayModel.java [ReplayModel.java]

这个类有两个入口。同步方法立即返回完整响应，流式方法把同一句话拆成两段。`reply` 负责组装 Spring AI 所需的外壳。这里故意保留同步、流式两份实现，方便后面做[中途取消实验](./stream)。

```text
输入的用户消息  A17
返回的候选数    1
助手文本        收到 A17
```

若把 A17 改成“帮我判断有没有发货”，它会原样复述。这个结果能证明消息传递正确，对模型理解力、事实准确度和费用都没有证明力。

::: details 可选复现 · IntelliJ IDEA 里的第一个测试

1. 打开配套工程中的 `hybrid/ai/pom.xml`，选择作为项目打开。把 Project SDK、Maven Importer 和 Runner 的 JDK 设为 21，等依赖同步完成。
2. 展开 `src/test/java/lab/ai/ClientTest.java`，点击 `model()` 左侧运行图标，查看绿色断言和控制台里的 `收到 A17`。
3. `prompt.getInstructions()` 里有一条 A17 用户消息。这个测试在 Java 进程中完成，无需 Python 服务。
:::

::: details 依赖从哪里来 · 展开完整 Maven 文件

<<< @/../examples/hybrid/ai/pom.xml [hybrid/ai/pom.xml]

本组实验固定 Spring Boot 3.5.10、Spring AI 1.1.2 和 JDK 21。BOM 统一同组库版本，实际引入哪些模块仍由 dependencies 决定。`spring-ai-client-chat` 提供客户端，向量检索的 Advisor、MCP 服务和 LangChain4j 在后续章节用到。示例按 Spring AI 1.1 的 API 编写。模型 starter 和 H2 仅用于测试，其中的 HTTP 回放只访问回环地址。
:::

## Spring Boot 的自动配置能帮到哪里

引入对应模型的 starter 并提供必要配置后，Spring Boot 可以按条件创建模型 Bean。项目中存在多个模型时，明确注入哪一个，例如按 Bean 名选择，再基于这个实例创建 `ChatClient`。自己创建 `new ReplayModel()` 时没有经过这段自动装配，因此给环境变量加上一个 Key 也不会自动切换到真实模型。

准备替换回放时，先固定输入和可接受的答案范围，再换模型适配器。把密钥放进运行配置，设置调用预算，选用合成数据。依次验证普通消息、结构化输出、工具和流式响应。通过其中一项无法推断其他能力也受支持。

遇到 `invalid target release: 21`，检查实际执行 Maven 的 JDK。遇到 `NoSuchMethodError`，先在 Maven 依赖视图里找不同版本的同名模块，尤其留意手写的版本覆盖。此工程与兼容 Java 8 的业务工程分开导入，避免把 Spring AI 的类放进旧服务。

::: details 看到“收到 A17”可以判定 A17 存在吗？
不能。回放模型只读了消息，连发放接口都未访问。存在性需要有权限的查询结果支持。
:::

::: details 保留这组离线测试，还需要真实模型测试吗？
离线测试覆盖请求构造、响应映射、工具执行和错误分支。供应商兼容性、效果与费用要靠独立的小规模在线评估，记录模型快照和用量，并且默认关闭。
:::

## 容器里有零个、一个和两个模型时

下面三次测试各用一个独立的 Spring 上下文，互不影响。第一组观察“我要不要提供默认实现”，第二组观察“已有多个实现时选谁”。

| 业务配置先声明了什么 | 还会创建默认模型吗 | 客户端拿到谁 |
|---|---|---|
| 没有 ChatModel | 会 | 容器里只有 fallback |
| 一个 custom | 不会 | 容器里只有 custom |
| 显式注册 replay 和 other，单独测选择 | 这次未加载默认配置 | 指定的 replay |

`@ConditionalOnMissingBean(ChatModel.class)` 的含义是，只有容器里还没有这个类型的 Bean，才执行这条默认配置。它不负责从已有模型里选一个。两个模型都存在时，本例把选择写在构造客户端的参数旁。

```java
@Bean
ChatClient selected(@Qualifier("replay") ChatModel model) {
    return ChatClient.create(model);
}
```

输入 D20，`replay` 的前缀是“收到”，`other` 的前缀是“备用”。测试还统计另一个模型有没有被悄悄调用。

```text
收到 D20 / 备用调用 0
```

::: details 完整测试 · 默认实现让位和按名选择

<<< @/../examples/hybrid/ai/src/test/java/lab/ai/ModelChoiceTest.java [ModelChoiceTest.java]
:::

前两次用的是课堂定义的条件配置。第九章[工具调用](./tools)会加载 Spring AI 自带的模型自动配置并验证 HTTP 请求。[Spring Boot 条件配置与测试](https://docs.spring.io/spring-boot/3.5/reference/features/developing-auto-configuration.html)

延伸阅读 · [Spring AI 1.1 ChatClient](https://docs.spring.io/spring-ai/reference/1.1/api/chatclient.html)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
