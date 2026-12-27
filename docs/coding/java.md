# AI 辅助 Java 后端开发

现在接手 Java 业务入口。AI 给出的第一版方案打算把用户提供的查询字符串直接拼到 Python 服务的地址上。这样很快就能看到结果，却留下了问题。用户传两个 `limit` 怎么办？临时加上 `owner=bob` 能否穿透到下游？如果把 FastAPI 的 422 一律转成 500，前端还能分辨是参数错误还是服务不可用吗？

本章让 Agent 只写 Java 这一侧。为了复习存量服务的接入方式，使用 JDK 8 与 Spring Boot 2.7.18 教学项目。这个版本用于还原旧系统约束，新系统选型另行核对维护周期。

## 先给出可观察的 Java 行为

```http
GET /tasks?limit=1 HTTP/1.1
Host: 127.0.0.1:8031
X-Demo-Key: demo-a
```

期望 Java 发给 8030 的请求方法、查询值和教学身份一致。正常响应的核心内容如下。

```json
{
  "items": [
    {"task_id":"00000000000000000000000000000003","created":200.0,"status":"SUCCEEDED"}
  ],
  "next_cursor":"00000000000000000000000000000003"
}
```

下一次客户端把 `next_cursor` 放入 `cursor`。首次没传游标时，Java 也要省略这个键。发送 `cursor=` 会被当成用户显式传了空字符串，按规格返回 422。

## 给 Agent 的实现任务

```text [开发指令 · Java 入口]
限定在 coding/history/java 中，使用现有 JDK 8 和 Spring MVC。
用请求对象声明分页参数约束。检查重复与未知参数，拒绝非课堂身份。
仅把认可的字段转发至配置好的 Python 服务。不要转发任意请求头。
保留上游对非法游标的客户端错误。上游不可达时返回明确的失败结果。
先用可控的上游替身验证出站 URI、身份和状态，不修改 Python。
```

审查时先看 AI 改了哪些文件。如果出现 `record`、`List.of`、`jakarta.validation` 或要求升级整个应用的依赖，要回到当前工程的 Java 与 Spring 版本确认兼容性。这里采用 Java 8 类与 `javax.validation`。

## 为什么 limit 留在字符串层校验

`03` 与 `3` 在转换为整数后通常是同一个值。但产品规格要求只接受没有前导零的正整数。若先解析再做 `@Min` 与 `@Max`，就丢掉了这一差别。用字符串表达 HTTP 边界约束，再交给 Python 转换成真正的数据库行数。

<<< @/../examples/coding/history/java/src/main/java/lab/history/HistoryQuery.java

`[1-9]` 接受 1–9，`[1-4][0-9]` 接受 10–49，最后单列 50。`@Pattern` 允许 null，正适合省略 cursor 的场景。`limit` 则有明确的默认值并要求非空。这个写法是为本题格式约束选择的。如果业务允许前导零，可以改用数值类型和范围注解，并同步修改两端测试。

## 接口入口检查什么

<<< @/../examples/coding/history/java/src/main/java/lab/history/HistoryController.java

按一次失败请求阅读上面的代码。

1. `@ModelAttribute` 和 `@Valid` 完成绑定与 Bean Validation。紧随的 `BindingResult` 保存参数错误，便于映射成约定的 422。
2. 检查请求头的数量和值。`demo-a` 和 `demo-b` 是本地合成身份，真实系统需要可信的用户认证。
3. `setAllowedFields` 收窄可以绑定的字段。它并不会自动把所有未知参数变成业务错误，所以还要检查原始参数表，拒绝未知键与重复键。
4. 用 `UriComponentsBuilder` 根据已经校验的字段构造目标 URI。上游主机来自配置。只传本次查询需要的身份头。
5. 上游 4xx 保留状态码，本例不转发错误原文。网络故障或上游 5xx 统一转为 502。成功路径假设受控的 FastAPI 服务遵守 200 与 JSON 契约。

::: details 查看启动类与出站超时设置
<<< @/../examples/coding/history/java/src/main/java/lab/history/HistoryApplication.java

客户端配置连接和读取等待时间。本章没有添加自动重试或独立的全链路期限。若上游调用阻塞，应先核对两个服务的可达性和实际耗时，再考虑调整超时。
:::

这个入口有意保持很薄，成功响应的字段收窄由 FastAPI 和 SQL 投影负责。若 Java 对接的是可能失控的上游，或者 Java 自己维护独立的对外响应协议，应增加响应结构校验，不能把字节转发当作数据脱敏。

## 哪个请求真正离开了控制器

`HistoryTest` 用 MockMvc 把请求送到控制器，再由模拟上游接收 Java 发出去的 HTTP 请求。它能检查出站地址、参数和请求头，测试期间不需要 Python 服务。

| 测试方法 | 检查点 |
|---|---|
| `defaultsAndOwnership` | 省略 limit 时向上游发 2，Bob 仍是 Bob |
| `cursorAndBusinessRejection` | 合法格式的游标通过，保留上游返回的 422 |
| `invalidRequestsStopHere` | 缺失或重复身份、未知字段、重复或错误参数被入口拦住 |

::: details 展开可复用的 MockMvc 与上游替身测试
<<< @/../examples/coding/history/java/src/test/java/lab/history/HistoryTest.java
:::

若测试显示没有向预期 URI 发请求，先检查校验是否已经拦截，再看实际 URI 和预期值。若出现 `UnsupportedClassVersionError`，检查编译所用的 JDK 与运行配置里的 JRE 是否匹配。

::: details 两个同值的 limit=2 需要接受吗？
本次契约也拒绝。不同框架对重复键可能选第一个、最后一个或合并为列表。入口和下游都检查数量，让调用者收到可解释的拒绝。
:::

::: details 为什么 Java 校验后 Python 还要独立验证？
Python 可能有多个调用者，而且数据权限最终落在它的查询条件里。Java 提前拒绝输入，Python 保证直接调用时仍然有相同的业务边界。两端约定由同一组联调样本持续检查。
:::

## 绑定白名单还在，为什么测试报错

请求是 `GET /tasks?owner=bob`，头里带 Alice 的课堂身份。规定是直接返回 422，上游调用次数应为 0。

在临时副本里只移除“参数名必须为 `limit` 或 `cursor`”这部分判断。重复参数检查和 `setAllowedFields` 仍保留。`invalidRequestsStopHere` 立即报错，模拟上游看见了本来不该发出的请求。

```text [JUnit 错误摘要]
No further requests expected: HTTP GET http://localhost:8030/tasks?limit=2
```

为什么请求里反而没有 `owner`？因为绑定器确实忽略了它。DTO 随后只剩默认值 `limit=2`，代码把请求当成正常查询转发了。这个结果能证明错误放行，不能据此断言返回过 Bob 的数据。恢复原始参数名检查后，三项 Java 测试都通过。另有一组配对请求使用同一个 `limit=2` 和 Alice 的身份。加 `owner=bob` 得 422、没有出站请求，去掉它后以 `demo-a` 转发。

::: details 可选 · 在 IDEA 查看这一组测试
`coding/history/java/pom.xml` 是独立的 Maven 项目。项目 SDK 与 Maven Runner 使用 JDK 8。依赖导入完成后，`src/test/java/lab/history/HistoryTest.java` 类名旁的运行按钮会执行以上三项。默认代码已包含原始参数检查。
:::

**AI 辅助日常业务开发** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Spring MVC 数据绑定](https://docs.spring.io/spring-framework/docs/5.3.39/javadoc-api/org/springframework/web/bind/WebDataBinder.html) · [URI 构造器](https://docs.spring.io/spring-framework/docs/5.3.39/javadoc-api/org/springframework/web/util/UriComponentsBuilder.html) · [RestTemplate](https://docs.spring.io/spring-framework/docs/5.3.39/javadoc-api/org/springframework/web/client/RestTemplate.html)
