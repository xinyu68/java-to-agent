# 第一次 Java 与 Python 服务联调

> A17 与 T30 都没有返回发放单号。客服能否据此说“两位用户都还没收到”？

先把问题缩到只需要两个进程。Java 拥有发放记录，Python 负责读取证据。没有模型、数据库服务器或 MCP 客户端也能复现。读完以后，你可以把一个进程内的函数调用改成一次带身份的 HTTP 查询，并区分三类看上去都“没拿到结果”的情况。

## 从一对报文开始

```http
GET /delivery/A17 HTTP/1.1
Host: 127.0.0.1:8021
Authorization: Bearer demo-a
```

```json
{"order_id":"A17","status":"empty"}
```

Java 先把 `demo-a` 映射成 alice，再确认 A17 属于 alice，最后返回发放状态。`empty` 只说明**查询执行成功，当前没有发放记录**。仅凭这个字段还不能判断是否超期，仍需结合是否扣款、商品类型、适用条款和业务时点。

| 口令 | 订单 | HTTP | 业务证据 | 可继续做什么 |
|---|---|---|---|---|
| demo-a | A17 | 200 | empty | 结合扣款信息查规则 |
| demo-a | D20 | 200 | sent | 已找到发放记录 |
| demo-a | T30 | 200 | timeout | 物流系统没能确认，保留未知 |
| demo-b | A17 | 404 | 没有可读结果 | 停止该次查询 |
| demo-a | A7 | 400 | 订单号格式不符合约定 | 修正输入 |
| 身份头缺失 | A17 | 401 | 还没进入订单查询 | 检查身份传递 |

T30 的 HTTP 请求已经成功返回，超时发生在课堂模拟的物流业务内部。如果 Java 进程停了，Python 可能根本收不到 HTTP 响应。两者都不能降级成 `empty`。

::: details 可选复现 · IntelliJ IDEA 和 PyCharm 各运行什么

1. 从站点下载示例工程，解压后在 IDEA 用 **File → Open** 打开 `hybrid/business/pom.xml`，选择以项目方式打开。不要把相邻的 `ai` 工程一起导入。
2. 在 **Project Structure → Project SDK** 选择 JDK 8。Maven 工具窗口点重新加载，等待依赖下载。首次导入需要网络，以下业务请求仅走本机回环。
3. 展开 `src/main/java/lab/business`，运行 `BusinessApplication.main`。日志中应出现端口 `8021` 和 `Started BusinessApplication`。保留这个进程。
4. 如果只想核对 Java，直接运行 `BusinessTest.deliveryIsScoped`。它使用 Spring 的测试请求，不依赖 Python。测试类会启动随机回环端口的接口替身和内存 H2，运行结束自动关闭。

5. PyCharm 打开解压后的 `document-workshop`，选 Python 3.12 解释器，运行根目录 `check_delivery.py` 即可读取下方六笔结果。
:::

::: warning 仅用于存量系统教学
[Spring Boot 2.7.18 支持 Java 8](https://docs.spring.io/spring-boot/docs/2.7.18/reference/html/getting-started.html)，但 [Spring Boot 2.x 的开源支持已经结束](https://spring.io/blog/2023/11/23/spring-boot-2-7-18-available-now/)。本工程只绑定本机，两个公开口令只用于切换合成身份。新服务应选仍受维护的依赖和真实认证机制。
:::

## 同一笔 B01，为什么两个人读到的结果不同

下面只需要跟着一次 `read` 往下读。HTTPX 客户端复用连接，每次请求分别携带当前合成身份。`trust_env=False` 让本机实验不经过环境变量中的代理。

<<< @/../examples/check_delivery.py [check_delivery.py]

```text
demo-a A17 empty
demo-a D20 sent
demo-a T30 timeout
demo-b A17 不可见
demo-a B01 不可见
demo-b B01 empty
```

最后两行只有身份变了。第一位读 B01 得到 404，函数直接返回“不可见”，不会继续把错误响应当订单解析。第二位读到 200，经过编号与状态校验后才得到 `empty`。B01 里的 0 也是编号的一部分。

如果目标端口没有监听，请求连 HTTP 状态码都没拿到。相同入口会停在连接异常分支，打印下面这行。

```text
连接未建立，本次没有发放证据
```

这和第三行 T30 不同。T30 已经从 Java 收到了一份合法响应，响应里描述的是业务查询超时。第 24 章会继续区分发起任务和回查事实两段网络各自的失败。

## Java 从哪里得到 owner

`ClassroomFilter` 里的 `req.setAttribute("owner", ...)` 保存了可信身份。过滤器要求请求只提供一种身份头，验完后把身份放进 Servlet 请求属性。Controller 用 `@RequestAttribute` 读取。即使访问 `/delivery/A17?owner=alice`，请求参数也改不了过滤器写入的身份。

下面是业务服务完整的样本和三个读接口。先沿 `kind=delivery` 读，再看为什么订单入口和明细入口对不可见数据采用了两种返回形式。

<<< @/../examples/hybrid/business/src/main/java/lab/business/OrderController.java [OrderController.java]

`/order/B01` 对 alice 返回 `200 + not_found`，用于让调查流程尽早结束。`/payment/B01` 和 `/delivery/B01` 对同一身份返回 404，不向越权调用者泄露订单是否存在。每个明细接口都要独立检查归属，即使调用方承诺先查订单也一样。

::: details 展开过滤器，检查口令与追踪头的处理
读取进来的 `traceparent` 时只接受课堂约定的 00 版本格式。缺失或不合法时生成新的跟踪标识。这个标识只用于关联，不参与身份判断。

<<< @/../examples/hybrid/business/src/main/java/lab/business/ClassroomFilter.java [ClassroomFilter.java]
:::

## 联调不通时按现象缩小范围

- **Connection refused**。确认运行的是 `business` 中的启动类，IDEA 进程仍在，URL 的端口是 8021。这个练习不需要先运行 FastAPI。
- **401**。只传 `Authorization: Bearer demo-a`，冒号后的值含空格分隔的方案和口令。不要再加 `X-Demo-Key`。
- **报 KeyError 或 JSON 解析失败**。先核对状态和响应的 Content-Type。不要直接拿网关返回的错误页当业务 JSON 解析。
- **H2 提示文件占用**。已有进程可能正在使用同一工作目录中的 `data/hybrid-tickets`。先检查重复启动，避免误删已写入的工单。

::: details 如果查到 A17 为 empty，立刻申请工单可行吗？
不够。普通订单要先确认已付款、规则 A1 适用、已超过 15 分钟，并经过人工审批。预售订单 P40 同样查空，却适用另一条规则。
:::

::: details 函数改成 HTTP 查询后，新增了哪些失败方式？
传参多了一层序列化，身份和跟踪信息需要显式跨进程传递，还会遇到连接失败、读取超时、非 2xx 状态、错误格式及版本漂移。成功返回后仍应核对订单号和状态枚举，避免串单。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [HTTPX 客户端与连接复用](https://www.python-httpx.org/advanced/clients/) · [Java 接口如何成为工具](./adapter)
