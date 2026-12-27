# ChatClient 与提示词管理

客服输入 A17，系统给模型的任务是“只复述订单号”。如果测试只比较最终答案，删除系统指令后，复述型的回放模型仍会输出正确答案。怎样验证指令真的传到了模型？

这次在模型入口加一个断言，**同时验收发出的消息与收到的结果**。

## 看懂从模板到文本的过程

下面是 `ClientTest.template` 的核心代码。`probe` 扮演调试探针，在代理给[回放模型](./spring)之前检查系统消息。`ChatModel` 可以用 Lambda 实现同步调用，流式入口需要另行实现。

```java
ChatModel probe = prompt -> {
    assertEquals("只复述订单号", prompt.getSystemMessage().getText());
    return new ReplayModel().call(prompt);
};
var client = ChatClient.builder(probe).defaultSystem("只复述订单号").build();
String text = client.prompt()
        .user(u -> u.text("订单 {id}").param("id", "A17"))
        .call().content();
assertEquals("收到 订单 A17", text);
```

| 调用 | 做了什么 | 这一刻模型看到什么 |
|---|---|---|
| `builder(probe)` | 选定模型 | 还未发请求 |
| `defaultSystem` | 为后续请求设置默认指令 | 还未发请求 |
| `prompt().user(...)` | 建立本次请求，保存模板和参数 | 还未发请求 |
| `call().content()` | 执行同步调用并提取正文 | 两条带角色的消息 |

```text
SYSTEM     只复述订单号
USER       订单 A17
ASSISTANT  收到 订单 A17
```

`call()` 先返回可选择输出方式的对象。这个示例里由 `content()` 触发取值。如果需要结束原因或用量，改用 `chatResponse()` 再读取响应。避免在同一次业务请求中连续执行两种取值操作，以免多次调用供应商。

## 为什么分开角色与模板参数

对照一下 Python 里最接近的[消息列表](../llm/prompt)。

```python
order_id = "A17"
messages = [
    {"role": "system", "content": "只复述订单号"},
    {"role": "user", "content": f"订单 {order_id}"},
]
```

系统指令由服务端维护，订单号是业务参数。用 `param` 填值可以让静态模板和动态输入分别测试，便于审查模板版本。模板不会自动完成输入校验，更不能阻止模型遵从恶意指令。订单号仍要在业务边界按白名单校验，访问授权在服务端完成。

如果用户直接输入包含 JSON 花括号的原文，不要把它拼成新的模板。只维护固定的 `"用户提供的材料：{material}"`，把原文作为参数值。需要结构化响应时，优先使用[输出转换器](./structured)，减少自己维护 JSON 样例和转义的工作。

## 看看请求在哪里被拦下来

<HybridLab mode="chain" />

模拟里有两条路径。放行时请求到达模型，提前拦截时模型调用为零，即使界面上也显示一段回复。这里的模拟拦截器用于展示调用顺序，前面的小测试没有额外配置这条业务拦截规则。真正给请求补上历史消息的代码在[会话记忆](./memory)中。

::: details 展开可运行的客户端测试，查看导入和断言

<<< @/../examples/hybrid/ai/src/test/java/lab/ai/ClientTest.java [ClientTest.java]

`template` 对应本页开头，`channel` 演示两个参数。流式断言见[第 08 章](./stream)。
:::

## 排查两个很像的错误

- 模板变量起名为 `id`，填值时写成 `orderId`。先看模板渲染报错和模型入口断点，若断点没有触发，暂时不用调查网络。
- 请求里看不到默认系统指令。先查本次 `prompt()` 后是否又调用了 `system(...)`，再查自定义 Advisor 是否重新构造了消息。直接看最终送达模型的列表最可靠。

::: details 把系统指令改成“只回答数字”，回放模型会遵守吗？
此处的探针先发现系统消息与预期不符并使测试失败。同步更新断言后，回放模型仍执行字符串拼接，它没有理解自然语言的能力。
:::

::: details 为什么不把每次用户请求写入默认模板？
默认模板适合稳定指令，用户输入、租户和会话键属于本次请求。把它们保存在共享可变对象里会让不同请求相互影响。保留模板版本和脱敏后的输入摘要也更便于回放。
:::

## 页面回复看着对，为什么测试还要看输入

`ClientTest.channel` 多传了一个渠道，本例的回放模型仍然照单复述。下面节选参数绑定这一步。

```java
.user(u -> u.text("订单 {id}，渠道 {channel}")
        .param("id", "A17").param("channel", "app"))
```

模板里的两个名字分别对应两次 `param` 的第一个参数。替换后，系统消息仍是“只复述订单号”，用户消息为“订单 A17，渠道 app”。回放对象直接加上“收到”，所以连渠道一起复述了。

如果系统指令意外丢失，这个回放对象照样返回相同文本。探针在调用前先核对两条消息，能发现这个错误。若要验证真实模型能否只答订单号，还需要单独定义答案判定标准。

延伸阅读 · [ChatClient 请求与响应](https://docs.spring.io/spring-ai/reference/1.1/api/chatclient.html) · [Advisors API](https://docs.spring.io/spring-ai/reference/1.1/api/advisors.html)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
