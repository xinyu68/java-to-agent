# Python 网络编程与 HTTP 通信基础

查文档 7 得到了“接口”，查文档 99 得到了“不存在”。第三次调用等了很久，只看到一条超时日志。这三次里，服务明确说文档不存在的只有第二次。怎么在代码里把它们分清？

先读一条地址和一份响应。等看懂了报文，页末有一个可独立运行的小程序，服务和客户端都在同一台电脑上，无需公网或账号。

## 从一个地址开始拆

`https://docs.example.org:8443/docs/7?lang=zh` 是一个示意地址。标准库里的 `urlsplit` 把地址拆成几部分，`parse_qs` 把查询字符串拆成键值。仅解析地址不会发请求。

```python
from urllib.parse import parse_qs, urlsplit

url = urlsplit("https://docs.example.org:8443/docs/7?lang=zh")
print(url.scheme, url.hostname, url.port)
print(url.path)
print(url.query)
print(parse_qs(url.query))
```

```text
https docs.example.org 8443
/docs/7
lang=zh
{'lang': ['zh']}
```

主机名和端口帮助客户端找到服务，路径和参数告诉服务要哪份内容。查询参数允许同名键出现多次，所以即使只有一个 `zh`，解析结果也用列表保存。

以新建一条直连的 HTTPS、HTTP/1.1 连接为例，一次调用可能走过下面几步。

| 阶段 | 正在做什么 | 这时失败能否判断文档存在 |
| --- | --- | --- |
| 地址解析 | 通过系统配置、缓存或 DNS 等把主机名解析成 IP | 不能，还没连到服务 |
| TCP 连接 | 连接目标地址和端口，得到一条双向、有序的字节流 | 不能，可能连错了端口或没有进程监听 |
| TLS 握手 | 建立加密通道并验证证书、主机名等 | 不能，需要排查服务身份与信任配置 |
| HTTP 交换 | 发请求，接收状态、响应头和正文 | 收到响应后还要看状态及服务约定 |
| 业务解析 | 把 JSON 还原为对象，检查有没有期望的字段 | 到这里才能按接口约定解释内容 |

中间有代理时，返回 404 的也可能是网关。以下例子里服务的匹配规则很明确，只有 `/docs/7` 存在，其他路径都返回 404。

## 一次请求在传什么

假设本机服务器选到了端口 51820。访问文档 7 的请求可以写成这样，端口只是举例。

```http
GET /docs/7 HTTP/1.1
Host: 127.0.0.1:51820
Connection: close

```

第一行说明方法、请求目标和协议版本。`Host` 告诉对方要访问哪个主机。`Connection: close` 约定这次响应发完就关闭连接。每行在传输时用 `\r\n` 结尾，头部结束处再加一个空行。这条请求没有正文。

下面的响应省略了日期等无关头部。第一行里的 200 是状态码，空行后才是 JSON 正文。

```http
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8
Content-Length: 19

{"title": "接口"}
```

## 为什么写着 19，数起来却只有 15

`Content-Length` 给出的是这次正文的**字节数**。Python 的字符串按字符计数，`encode("utf-8")` 把它变成实际传输的字节序列后，`len` 才得到字节数。

```python
import json

text = '{"title": "接口"}'
body = text.encode("utf-8")
print(len(text), len(body))
print(body[:12])
print(json.loads(body)["title"])
```

```text
15 19
b'{"title": "\xe6'
接口
```

两个汉字在 UTF-8 中各占 3 字节，比按字符数多出 4。前 12 个字节只包含了“接”的第一个字节 `\xe6`。在这里就对前半段单独做 UTF-8 解码，会得到 `UnicodeDecodeError`。

## 用 TCP 发出一条 HTTP 请求

Java 的 `Socket` 和 Python 的 `socket` 都可以收发字节。TCP 保证顺序，发送方写一次，接收方可能要读好几次。`recv(7)` 是“一次**最多**拿 7 字节”，返回一小段并不表示消息已经完整。

下面把上面的状态行和正文放回同一份报文，故意每次只取一个字节，模拟最碎的读取情况。`bytearray` 是可以不断追加内容的字节缓冲区，`extend` 把一段字节接到末尾。`split(分隔符, 1)` 只切第一处，保留正文里的其余内容。

```python
import json

wire = (
    "HTTP/1.1 200 OK\r\n"
    "Content-Length: 19\r\n"
    "\r\n"
    '{"title": "接口"}'
).encode("utf-8")

raw = bytearray()
for i in range(len(wire)):
    part = wire[i:i + 1]
    if i < 4:
        print(part)
    raw.extend(part)

head, body = bytes(raw).split(b"\r\n\r\n", 1)
for line in head.decode("ascii").split("\r\n"):
    print(line)
print(len(body), json.loads(body))
```

```text
b'H'
b'T'
b'T'
b'P'
HTTP/1.1 200 OK
Content-Length: 19
19 {'title': '接口'}
```

前四次合起来才是 `HTTP`。收齐后，`head` 里还有状态行和响应头之间的 `\r\n`，按它拆开就能逐行打印。哪怕一个汉字被分到三次读取里，正文也能在收齐后正确还原。

## 在本机启动一个只有两种回答的服务

把刚才的内存切片换成真实 TCP 读取，就能看到两种结果。这份程序只需要 Python 3.12 标准库，直接运行一个文件。以下是它打印的结果，每行分别是状态行、正文字节数和还原的对象。

```text
HTTP/1.1 200 OK 19 {'title': '接口'}
HTTP/1.1 404 Not Found 23 {'detail': '不存在'}
```

::: details 完整程序 · 服务端怎样发，客户端怎样读

`ThreadingHTTPServer` 在本机 `127.0.0.1` 上监听，端口 0 表示交给系统选择空闲端口。收到 GET 时框架调用 `do_GET`。`send_response` 写状态，`send_header` 写头，`end_headers` 结束头部，`wfile.write` 写正文。

`threading.Thread` 让服务能在后台接受请求，同时主程序发出请求。`target` 接收稍后运行的函数，`args=(0.05,)` 给这个函数传一个参数，这里是服务检查停止信号的间隔。`@contextmanager` 把函数变成可配合 `with` 使用的资源管理器。`yield` 交出端口，退出时 `shutdown` 通知服务停止，`join` 等后台工作结束。这里可以先把 `with local_api() as bound` 读作“拿到一个可用的本机端口，结束后自动收尾”。

客户端的 `sendall` 负责把整段请求交给套接字发送。`while part := sock.recv(7)` 先给 `part` 赋值，再判断是否有数据。收到 `b""` 表示对方已关闭发送方向，循环结束。`status, *fields` 把第一行留给状态，其余行收成列表。下面的字典推导式按每行第一个冒号分开头名与值，把头名转为小写后取出长度。

<<< @/../examples/engineering/e07a_network.py [engineering/e07a_network.py]

```text
HTTP/1.1 200 OK 19 {'title': '接口'}
HTTP/1.1 404 Not Found 23 {'detail': '不存在'}
```

这里用“读到连接关闭”为结束条件，因为请求明确要求关闭连接。长度校验能发现正文截断。若换成允许复用连接的服务，即使正文已经收齐，对方也可能继续保持连接。通用 HTTP 客户端还要处理分块传输、压缩、重定向等情况，业务项目直接使用下一章的 HTTPX 更合适。
:::

## 为什么第二条也能读到 JSON

404 说明本机服务已经处理请求并选择了一个失败状态，仍然可以用正文解释原因。把编号换成 8 也会返回相同的 404 和 23 字节正文。503 表示服务暂时不可用。超时则可能连状态行都没收到，也可能只收到一半正文。它们都不该静默变成“搜索成功，结果为空”。

## 网络编程学到哪一层够用

| 需求 | 适合的方式 | 要分清的边界 |
| --- | --- | --- |
| 连续查多份文档 | 普通 HTTP 请求，客户端复用连接 | 连接能重复用，每次请求各有结果 |
| 模型边生成边显示 | HTTP 流，按服务约定解析 SSE 事件或逐行 JSON | 一次收到的字节可能只有半条事件，也可能包含多条 |
| 语音持续上传，同时接收识别事件 | WebSocket 双向消息 | 双方都能主动发送，还要考虑断开后的会话恢复 |

下一章用 [HTTPX](./httpx) 把报文的细节交给客户端，集中看“请求是否成功”和“返回的数据能不能用”。

延伸查阅 · [Python 3.12 套接字](https://docs.python.org/zh-cn/3.12/library/socket.html) · [本地 HTTP 示例服务](https://docs.python.org/zh-cn/3.12/library/http.server.html) · [URL 解析](https://docs.python.org/zh-cn/3.12/library/urllib.parse.html) · [WebSocket API](https://developer.mozilla.org/zh-CN/docs/Web/API/WebSockets_API)
