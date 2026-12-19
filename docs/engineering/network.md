# Python 网络编程与 HTTP 通信基础

同一张文档卡片有时显示“找不到文档”，有时显示“查询超时”。如果你的代码把两者都转成空字符串，上游 Agent 可能在数据尚未读到时就断言“资料不存在”。这一章先用本机的真实 TCP 连接拿到一条 HTTP 响应，再回到业务含义。

## 从一个地址开始拆

假设检索服务地址为 `https://docs.example.org:8443/docs/7?lang=zh`。这个地址只作示意，不需要访问。下表以新建一条直连的 HTTP/1.1 连接为例。

| 步骤 | 在解决什么问题 | 哪个现象能帮你定位 |
|---|---|---|
| 解析 URL | 方案、主机、端口、路径和查询参数分别是什么 | 把路径拼成 `/doc/7` 可能命中不了预期路由 |
| 解析主机名 | 操作系统把域名转换为一个或多个候选地址，可能使用缓存、hosts 或 DNS | `socket.gaierror` 提示名称或地址解析有问题 |
| 建立 TCP 连接 | 连接某个地址的 8443 端口，建立双向有序的字节流 | 被拒绝时先核对服务监听地址、端口和进程 |
| TLS 握手 | HTTPS 客户端验证服务身份，建立加密通道 | 证书过期、域名不匹配、信任链不完整应分别排查 |
| 交换 HTTP 消息 | 客户端发方法、请求目标、头和可选正文。服务端返回状态、头和正文 | 有 404、503 时已有某一层 HTTP 服务给出响应 |
| 验证业务结构 | 将响应正文解码为 JSON，并校验字段 | HTTP 200 也可能缺少 `title`，或返回其他订单的数据 |

Java 的 `Socket` 与 Python 的 `socket` 都允许你直接读写字节。两者之上的 HTTP 客户端负责复用连接和解析报文。这里先亲自做一次报文拆解，便于理解下一章 HTTPX 抛出的异常。

## 在本机启动一个只有两种回答的服务

在 PyCharm 中右键运行 `engineering/e07a_network.py`。这个脚本只用标准库。服务监听本机 `127.0.0.1`，端口传 0 让系统挑一个空闲端口。它不依赖公网、DNS 或证书，也不会要求你同时开两个运行窗口。

<<< @/../examples/engineering/e07a_network.py#service

`DocumentHandler` 类似一个极简 Controller。请求 `/docs/7` 时返回标题，访问其他路径时返回 404。每个响应都先把字典转为 UTF-8 字节，再计算 `Content-Length`。一个常见错误是对编码前的字符串调用 `len`。

```python
text = '{"title": "接口"}'
print(len(text), len(text.encode("utf-8")))
```

```text
15 19
```

“接”“口”各占一个 Python 字符，在 UTF-8 中各占 3 个字节。若只声明 15 字节，按这个长度读取的客户端会拿到截断的 JSON。在复用连接的场景，剩余字节还会干扰下一次响应。

`local_api()` 由 `@contextmanager` 修饰。进入 `with` 时先创建服务，启动另一个线程处理请求，`yield` 把实际端口交给调用者。退出时即使客户端抛异常，`finally` 也会停止服务并等待线程结束，最外层 `with` 随后释放监听套接字。这个小服务只用于回环实验。

## 用 TCP 发出一条 HTTP 请求

假设系统分配了 51820 端口，第一条请求在网络上的逻辑结构如下。实际端口每次运行可能不同。最后一个请求头后还有一个空行。

```http
GET /docs/7 HTTP/1.1
Host: 127.0.0.1:51820
Connection: close

```

客户端收到的响应保留关键字段后如下。HTTP/1.1 的头和正文之间用 `\r\n\r\n` 分隔。

```http
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8
Content-Length: 19

{"title": "接口"}
```

下面的客户端只读这个服务的响应。文件开头已导入 `json` 和 `socket`。先尝试预测 `recv(7)` 会执行几次。

<<< @/../examples/engineering/e07a_network.py#wire

- `create_connection` 发起连接。这里的 3 秒是套接字操作的超时设置，不能用作整批请求的总预算。
- `sendall` 尝试发完给定字节，失败会抛异常。即使它成功返回，仍需读响应才能知道服务端处理结果。
- `while part := sock.recv(7)` 先把读到的字节赋给 `part`，再判断其是否为空。每次最多收到 7 字节，可能更少。TCP 不保留发送方每次写入的边界，不能从消息长度精确推断读取次数。
- 读到 `b""` 表示对端已经结束发送。此例明确要求 `Connection: close`，所以可以一直等到这次连接关闭。若用了长连接，读完当前响应后服务端还会等下一条请求，此时等待连接关闭可能一直等到超时。
- 先拼字节再解码。若中文字符的字节被拆到两次读取里，对每一段直接调用 `.decode("utf-8")` 可能抛 `UnicodeDecodeError`。

代码里只实现了当前示例需要的消息处理。它假设正文有正确的长度字段，不支持分块传输、压缩等通用情况。接入业务时直接使用 [HTTPX](./httpx)。

## 为什么第二条也能读到 JSON

```python
with local_api() as bound:
    for key in (7, 99):
        print(*read_document(bound, key))
```

```text
HTTP/1.1 200 OK 19 {'title': '接口'}
HTTP/1.1 404 Not Found 23 {'detail': '不存在'}
```

第二次请求成功建立了连接、完成了 HTTP 交换、解析出了 JSON。业务函数必须再解释状态码。当前服务明确定义该路径的 404 为“文档不存在”。切换到带鉴权的服务后，404 也可能表示当前身份看不到目标。若查询超时，则连这条依据也没有。

::: details 自测 · 浏览器能访问 localhost，脚本却连接失败，先检查什么？
先核对端口和协议。再检查服务只监听了 IPv4 的 127.0.0.1，还是也监听 IPv6 的 ::1。localhost 可以有多个候选地址，客户端也可能按不同顺序尝试。可在 PyCharm 中用 `socket.getaddrinfo("localhost", 8022, type=socket.SOCK_STREAM)` 查看候选。解析成功只证明找到了地址，不证明端口可用。这里的 8022 仅为示例端口。
:::

## 网络编程学到哪一层够用

| 需求 | 首选方式 | 还要处理什么 |
|---|---|---|
| 一次查询拿一份完整文档 | 普通 HTTP 请求 | 状态码、响应模型、失败重试 |
| 客户端发出问题，服务端不断推送生成片段 | HTTP 流，按契约选择 SSE 或逐行 JSON | 消息边界、断流、结束标记、取消 |
| 客户端持续上传语音，服务端也随时发送识别事件 | WebSocket 双向消息 | 消息类型、心跳、断开重连、会话恢复 |

WebSocket 支持两端主动发送消息。仅仅想逐字展示答案时，先看一次 HTTP 流能否满足需求。连接复用、连续输出、双向通信是三个不同的问题。

HTTPS 练习可以先看配置。内网服务使用企业签发的证书时，应使用可信的 CA 配置并保留主机名校验。把证书验证关掉只会掩盖配置问题。

## PyCharm 动手 · 让消息跨越更多读取边界

在脚本中把 `recv(7)` 临时改为 `recv(1)`，给 `raw.extend(part)` 加断点，观察前 4 个字节。继续运行，再尝试把请求的文档编号改成 8。

::: details 参考解法与验收
前四次应依次获得 `b"H"`、`b"T"`、`b"T"`、`b"P"`，状态行从 HTTP 开始。整条响应依旧可以解析，正文仍是 19 或 23 字节。改查 8 后返回 404，正文长度为 23。若每次只读取一个字节就出错，检查是不是把解码提前到了循环里。

再在 `with local_api()` 内追加下面两行，把观察写成断言。

```python
assert read_document(bound, 7)[1:] == (19, {"title": "接口"})
assert read_document(bound, 8)[0] == "HTTP/1.1 404 Not Found"
```
:::

延伸阅读 · [Python 3.12 套接字](https://docs.python.org/zh-cn/3.12/library/socket.html) · [本地 HTTP 实验服务](https://docs.python.org/zh-cn/3.12/library/http.server.html) · [WebSocket API](https://developer.mozilla.org/zh-CN/docs/Web/API/WebSockets_API)
