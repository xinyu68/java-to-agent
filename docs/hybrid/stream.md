# 流式响应与 SSE

客户看到第一段“收到”，就关掉了页面。后端应该继续生成吗？已经写入数据库的工单是否应该取消？回答这两个问题之前，先分清**模型输出流、HTTP 连接、业务任务**这三种生命周期。

这次先实现最短的一条流。Java 在 250 毫秒间隔的两个模拟片段后，再发送一个明确的完成事件。时间是实验设置，实际到达时间还受调度和网络缓冲影响。

## 从一个返回值换成一串事件

| 类型 | 这里的含义 | 对应的 Python 直觉 |
|---|---|---|
| `Mono<T>` | 异步产生零或一个值，也可能出错 | 等待一次异步结果，需另考虑空完成 |
| `Flux<T>` | 订阅后产生零至多个值，最后完成或出错 | 用 `async for` 逐项消费 |
| `ServerSentEvent<String>` | 一条带事件名和数据的 SSE 消息 | [第四篇](../llm/sse)里以空行分隔的事件 |

`Flux` 是一个可订阅的数据源。这里返回给 Spring MVC，由框架负责订阅和写响应。Controller 里若自己 `subscribe()` 一次，再把同一个冷流返回，就可能触发第二次生成。生产请求不要先 `collectList().block()` 聚合全部内容，否则用户将失去逐段阅读的好处。

## 读一遍 Controller

```java
@GetMapping(value = "/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
public Flux<ServerSentEvent<String>> stream() {
    return ChatClient.create(new ReplayModel()).prompt().user("A17").stream().content()
            .map(s -> ServerSentEvent.builder(s).event("delta").build())
            .concatWithValues(ServerSentEvent.builder("ok").event("done").build());
}
```

[回放模型的 stream](./spring)返回 `Flux<ChatResponse>`。`content()` 取出文本片段，`map` 逐条加上事件名，`concatWithValues` 等前面的流正常结束再追加 `done`。这样，消费者不需要猜测连接关闭意味着生成完成还是网络中断。

在 IntelliJ IDEA 运行 `hybrid/ai` 中的 `AiApplication.main`，确认监听 8022。浏览器直接访问 [本机事件流](http://127.0.0.1:8022/stream) 可查看原始内容，部分浏览器会等待缓冲区刷新。这里不需要启动业务服务。

```text
event:delta
data:收到␠

event:delta
data:A17

event:done
data:ok

```

第一段“收到”后面有一个空格，上文用 ␠ 标出，线上传送的是普通空格。协议里的 `data:` 后内容是载荷，不能对每一段无条件 `trim()`。把两条 delta 的数据按顺序拼接，会得到 `收到 A17`。只收到一条 delta 时可以展示草稿，还不能记为完成。

::: details 查看完整 Controller 和两条 JUnit 测试

<<< @/../examples/hybrid/ai/src/main/java/lab/ai/AiApplication.java [AiApplication.java]

`deliveryProvider` 是[第 18 章](./mcp-server)注册的工具，启动时只构造客户端。直接访问 `/stream` 不会触发订单查询。

<<< @/../examples/hybrid/ai/src/test/java/lab/ai/ClientTest.java [ClientTest.java]

测试中允许用带超时的 `block` 等待有限结果。这个写法只用于核对数据，不能照搬到请求处理链。
:::

## 消费者断开后会发生什么

实验中的 `stopAfterFirst` 在事件源后挂一个 `doOnCancel`，消费端执行 `take(1)`。第一段送达后，观察上游收到取消信号，消费者拿到的列表里只有一条 delta。

```java
var cancelled = new AtomicBoolean();
var events = new AiApplication().stream()
        .doOnCancel(() -> cancelled.set(true))
        .take(1)
        .collectList().block(Duration.ofSeconds(5));
assertTrue(cancelled.get());
```

注意观察点。`take(1)` 可以对下游正常完成，同时向上游发出取消。测试覆盖的是进程内订阅关系。真实浏览器断开要等服务端识别连接异常，代理缓冲和写入频率会影响发现时间。即使应用已取消订阅，远端模型是否停止生成和计费也取决于适配器及供应商。

当消费者慢于生产者时，响应式流允许下游按需申请数据，这叫背压。Spring MVC 可以适配流式返回值，向 Servlet 响应写数据仍可能阻塞。检查写线程池、队列上限和代理缓冲。不要用无限队列掩盖慢客户端。若只在最后一次看到全文，分别观察模型首次输出时间、服务端首次写出时间、浏览器首次收到时间，逐跳排查。

::: details 自测 · 收到两段正文，连接关闭但没有 done，可以判成功吗？
按本例的协议不能。标记为中断，已持久化的长任务可按任务号查最终状态。若真实流里还包括工具参数，务必等待完整结构再解析。
:::

::: details 面试追问 · 为什么关闭页面不会自动取消工单？
取消订阅只控制这条输出流。任务的取消需要有权限的显式指令、状态检查与持久化记录。已提交的工单有自己的业务生命周期，撤回要另走业务流程。
:::

## 自己动手

在 IDEA 分别运行 `ClientTest.events` 和 `stopAfterFirst`。随后把取消实验改成消费两条 delta，确认文字已完整却仍没有完成事件。

::: details 展开参考解法与验收结果
把 `take(1)` 改成 `take(2)`，保留 `assertNotNull(events)`，再用下方断言。

```java
assertEquals(2, events.size());
assertEquals("收到 A17", events.getFirst().data() + events.getLast().data());
assertTrue(events.stream().allMatch(e -> "delta".equals(e.event())));
assertTrue(cancelled.get());
```

如果希望在生产者出错时返回业务错误事件，应约定独立的终止类型。不要在故障分支继续发 `done / ok`。
:::

延伸阅读 · [Spring MVC 异步响应](https://docs.spring.io/spring-framework/reference/web/webmvc/mvc-ann-async.html) · [Reactor 订阅与取消](https://projectreactor.io/docs/core/release/reference/coreFeatures/simple-ways-to-create-a-flux-or-mono-and-subscribe-to-it.html)

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)
