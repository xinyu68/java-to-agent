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

## 第一步，在 IntelliJ IDEA 启动业务服务

1. 从站点下载示例工程，解压后在 IDEA 用 **File → Open** 打开 `examples/hybrid/business/pom.xml`，选择以项目方式打开。不要把相邻的 `ai` 工程一起导入。
2. 在 **Project Structure → Project SDK** 选择 JDK 8。Maven 工具窗口点重新加载，等待依赖下载。首次导入需要网络，以下业务请求仅走本机回环。
3. 展开 `src/main/java/lab/business`，运行 `BusinessApplication.main`。日志中应出现端口 `8021` 和 `Started BusinessApplication`。保留这个进程。
4. 如果只想核对 Java，直接运行 `BusinessTest.deliveryIsScoped`。它使用 Spring 的测试请求，不依赖 Python。测试类会启动随机回环端口的接口替身和内存 H2，运行结束自动关闭。

::: warning 仅用于存量系统教学
[Spring Boot 2.7.18 支持 Java 8](https://docs.spring.io/spring-boot/docs/2.7.18/reference/html/getting-started.html)，但 [Spring Boot 2.x 的开源支持已经结束](https://spring.io/blog/2023/11/23/spring-boot-2-7-18-available-now/)。本工程只绑定本机，两个公开口令只用于切换合成身份。新服务应选仍受维护的依赖和真实认证机制。
:::

## 第二步，在 PyCharm 读取四次

用 PyCharm 打开 `examples`，选择教程的 Python 3.12 解释器。新建 `check_delivery.py`，右键运行。这里用一个同步 HTTPX 客户端重复发请求，便于先观察一次请求的边界。`trust_env=False` 让回环实验不经过本机环境变量配置的代理。

```python [check_delivery.py]
import httpx


def read(client, key, order):
    reply = client.get(
        f"/delivery/{order}",
        headers={"Authorization": f"Bearer {key}"},
    )
    if reply.status_code == 404:
        return "不可见"
    reply.raise_for_status()
    row = reply.json()
    if row["order_id"] != order or row["status"] not in {"sent", "empty", "timeout"}:
        raise ValueError("响应与发放契约不符")
    return row["status"]


cases = [("demo-a", "A17"), ("demo-a", "D20"),
         ("demo-a", "T30"), ("demo-b", "A17")]
with httpx.Client(base_url="http://127.0.0.1:8021", timeout=3, trust_env=False) as client:
    for key, order in cases:
        print(key, order, read(client, key, order))
```

```text
demo-a A17 empty
demo-a D20 sent
demo-a T30 timeout
demo-b A17 不可见
```

把断点停在 `reply.raise_for_status()`。第一轮检查 `reply.status_code`、`reply.text` 和 `reply.headers["x-trace-id"]`。第四轮不会走到这一行，404 已被提前处理。打印的是课堂口令，真实业务日志里不要输出访问令牌。

## Java 从哪里得到 owner

在 IDEA 打开 `ClassroomFilter`，给 `req.setAttribute("owner", ...)` 那一行下断点，改用 Debug 启动。过滤器要求请求只提供一种身份头，验完后把身份放进 Servlet 请求属性。Controller 用 `@RequestAttribute` 读取。即使访问 `/delivery/A17?owner=alice`，请求参数也改不了过滤器写入的身份。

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

::: details 自测 · 如果查到 A17 为 empty，立刻申请工单可行吗？
不够。普通订单要先确认已付款、规则 A1 适用、已超过 15 分钟，并经过人工审批。预售订单 P40 同样查空，却适用另一条规则。
:::

::: details 面试追问 · 函数改成 HTTP 查询后，新增了哪些失败方式？
传参多了一层序列化，身份和跟踪信息需要显式跨进程传递，还会遇到连接失败、读取超时、非 2xx 状态、错误格式及版本漂移。成功返回后仍应核对订单号和状态枚举，避免串单。
:::

## 自己动手

给 `cases` 再加两组输入，让两种身份都查 B01。然后关闭 Java 服务，重新运行脚本，要求输出一条连接故障提示，与 T30 的 `timeout` 区别开。

::: details 展开参考解法与验收结果
在 `with` 前加 `cases.extend([("demo-a", "B01"), ("demo-b", "B01")])`。再将循环内原来的打印替换为以下内容，保留缩进。

```python
        try:
            print(key, order, read(client, key, order))
        except httpx.ConnectError:
            print("未连接到 Java，未取得任何发放证据")
            break
```

运行 Java 时新增两行分别为 `demo-a B01 不可见`、`demo-b B01 empty`。停止 Java 并确认端口已释放后，本机连接被拒绝只打印一条提示。若请求已经连上，等待响应时发生 `ReadTimeout`，应单独记录读取超时，不能把这两种故障错误地写成发放状态。
:::

**Java 与 Python 混合 AI 应用架构** · [本篇目录](../catalog#hybrid) · [实验环境与复现](../reference#hybrid)

延伸阅读 · [HTTPX 客户端与连接复用](https://www.python-httpx.org/advanced/clients/) · [Java 接口如何成为工具](./adapter)
