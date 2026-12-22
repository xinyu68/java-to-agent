# Depends 依赖注入

列表接口和详情接口都要知道当前读者。如果把读请求头、验证身份、读取用户信息分别复制两遍，规则很容易分叉。先用一个教学请求头来观察依赖解析，然后再把它替换成真正的身份检查。

## 从 Spring 的注入思路出发

Spring 常把生命周期长的 Service 注入 Controller。FastAPI 的 `Depends` 描述“处理当前请求前，先调用谁，拿哪个返回值”。框架还能从依赖函数的签名里继续发现请求参数，组装成依赖图。

<<< @/../examples/web/f08_depends.py [web/f08_depends.py]

## 从一条正常请求开始

```http
GET /documents HTTP/1.1
X-Reader: alice
```

把这条请求单独拿出来，先让 `reader` 取出 `"alice"`。`allowed` 收到它并正常结束。接着 `documents` 再次需要同一个依赖，框架从本次请求的缓存取回 `"alice"`，响应为 `{"reader":"alice"}`。这条路径有两个地方依赖 `reader`，真正读头部的函数只执行一次。

## 一次请求如何执行

1. `reader` 声明 `Header()`，默认把 Python 变量 `x_reader` 映射到 HTTP 头 `X-Reader`。未提供时框架报 422。
2. `allowed` 需要 `reader` 的返回值。传入 `guest` 时它抛 403，业务函数不会执行。
3. `documents` 本身也需要 `reader`。同一次请求里相同依赖通常会复用已经得到的结果。观察 `calls`，每个真正进入 `reader` 的请求只记一次。
4. 依赖返回值被填到 `name`，路由只处理业务逻辑。`Annotated` 把类型提示与注入说明放在一起。

## 对照四次请求的执行路径

按脚本顺序从空的 `calls` 开始。这个列表只是为了记录实验结果，和框架内部的依赖缓存是两件事。

| 头部 | reader | allowed | documents | 对外结果 |
|---|---|---|---|---|
| 无 | 未进入 | 未进入 | 未进入 | 422 |
| `guest` | 记录一次 | 抛出异常 | 未进入 | 403 |
| `alice` | 记录一次 | 正常结束 | 返回字典 | 200 |
| 仍为 `alice` | 再记录一次 | 正常结束 | 返回相同内容 | 200 |

```text
{'reader': 'alice'} ['guest', 'alice']
{'reader': 'alice'} ['guest', 'alice', 'alice']
```

比较最后两次的增量。每个新请求都要重新读头，且每次只追加一个名字。这个依赖缓存不负责跨请求保存用户信息，也不会把同一个客户端当作同一个请求。

两种注入位置各有用途。`dependencies=[Depends(allowed)]` 让检查发生，路由不需要它的返回值。`name: Annotated[str, Depends(reader)]` 告诉框架把已解析的值送到参数里。若把 `allowed` 的异常改成 `return False`，这条依赖只会正常返回一个被忽略的布尔值，原先的 403 断言就会失败。要终止请求，应明确抛出 HTTP 异常。

## 为什么传函数名而不加括号

`Depends(reader)` 把可调用对象交给框架，下一次请求时再调用。`Depends(reader())` 会在定义阶段就尝试执行它，缺少请求参数或得到不可调用的值。只有“工厂函数返回另一个依赖函数”才适合在里面写一次调用。

这个请求头由调用者填写，不能构成认证凭据。稍后会用[身份与资源权限](./auth)里的令牌映射来替换。[事务与会话](./transactions)会用 `yield` 依赖实现会话清理。

::: details 自测 · 对同一个 TestClient 再发一次不带头的请求，会沿用 alice 吗？
不会。这里在每次 `get` 时单独设置头，下一次请求没有这个头就得到 422。若在 `TestClient` 构造时设置默认头，后续请求会再次携带它。此时是客户端行为，和依赖缓存无关。
:::

## 用一份临时字典看清 yield 在哪里暂停

假设每个请求要借一份只能用一次的资料。读完 7 号应该清理，读不到 8 号也应该清理。你可能在 Java 中用 `try ... finally` 包围业务代码。这里把借出和归还写进同一个依赖，让每个使用它的路由都遵守相同约定。

在 PyCharm 新建 `lease.py`。先写一个局部列表 `marks`，每次经过借出、读取、归还、客户端拿到结果四个位置各追加一个名字。将 `rows` 放在 `borrow` 内，避免清空两个请求共同使用的数据。先预测两次事件顺序，再对照。

<<< @/../examples/web/f08_lease.py [web/f08_lease.py]

```text
200 borrow read release returned
404 borrow read release returned
```

1. `Depends(borrow)` 让 FastAPI 管理这个生成器。执行到 `yield rows` 时，函数暂停，路由拿到的就是那份字典。
2. 路由要么复制出标题，要么抛出 `HTTPException`。结束依赖时，正常路径从 `yield` 后继续，异常路径会把异常传回生成器。`finally` 对两条路径都生效。
3. `returned` 记录进程内 `TestClient.get` 返回。它能证明这一次调用结束后资源已清理。要判断响应发送过程中是否还占着资源，需要在发送过程中另设观测点。

::: details 反例 · 去掉 finally，只在 yield 后面清理会怎样？
在练习副本里用下面的函数替换 `borrow`，让它仍在 `observe` 内部，以便写入同一个 `marks`。

```python
def borrow():
    rows = {7: "指南"}
    marks.append("borrow")
    yield rows
    rows.clear()
    marks.append("release")
```

查 7 仍有四个事件。查 8 时异常回到 `yield`，普通语句被跳过，只剩 `borrow read returned`。字典本身会被回收，但锁、文件和数据库连接需要明确释放。恢复 `finally` 后再断言两条路径的事件一致。
:::

到这里已经可以学[下一章的路由拆分](./routers)。下面的对照实验建议学过[连接池与事务](./transactions)和[流式响应](./sse)后再回来运行。

## 进阶回访 · 同一条 SSE，连接为什么晚还了十分钟

假设查询只用 10 毫秒，之后客户端慢慢读十分钟。想知道数据库连接何时归还，可以在每一步记录真实连接池的 `checkedout()`。PyCharm 右键运行 `web/f08_scope.py`，每轮只给池子一条连接。脚本让两段数据立即发完，观察顺序就够了。

```text
function open:1 copy:1 route:1 close:0 first:0 last:0 return:0
request  open:1 copy:1 route:1 first:1 last:1 close:0 return:0
```

先沿依赖图走。`stream` 需要 `copy_value` 和 `borrow`，而 `copy_value` 也需要 `borrow`。两条路径的依赖和作用域相同，所以只借一次连接。`copy_value` 把查询结果复制成普通整数，`stream` 返回一个稍后才迭代的响应对象。

<<< @/../examples/web/f08_scope.py#scopes [web/f08_scope.py]

- `yield db` 前是进入资源上下文，暂停时把连接交给依赖方。退出时由 `with` 归还连接，遇到异常也会退栈。`close` 是正常退出后加的观测点。
- `scope="function"` 在业务函数返回后、发送响应前退出，第一段开始时已经没有占用。
- `scope="request"` 是这个版本中 `yield` 依赖的默认选择，响应发送完成后再退出。若客户端读取慢，连接可能长期无法归还。

::: details 让生成器继续用 db 查询，能保持 function 作用域吗？
此时连接已经关闭。优先在路由内把必要字段查完，或让生成器在每次分页时独立短借、读完即还。确实依赖一个长游标时要控制并发、超时和取消清理，并给其他请求预留连接。

嵌套的 `yield` 依赖也有顺序要求。外层服务依赖内层连接，应先退出服务，再归还连接。请求级的生成器依赖不能围绕更早退出的函数级生成器依赖。把 `use_cache=False` 设在某个依赖点会要求重新执行该次依赖，若重复借连接，在这个容量为一的池中可能直接等到超时。
:::

本实验对应 FastAPI 0.139.2 的 [yield 与作用域](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/)。需要跨请求共享的引擎放在 [应用生命周期](./deploy)，事务成功与否要在决定 HTTP 状态前明确下来。

## 自己动手

在 PyCharm 打开 `f08_depends.py`，在 `calls.append(x_reader)`、`if name == "guest"` 和 `return {"reader": name}` 分别打断点。右键 **Debug**，对照上表逐次 Resume。

只把路由参数处的 `Depends(reader)` 改成 `Depends(reader, use_cache=False)`。观察第一次 alice 请求触发了几次 reader，再恢复缓存。

::: details 展开参考解法与验收结果
该路由先执行 `allowed` 子依赖，再执行不复用缓存的读取，第一次 alice 请求就会记录两次。第一处 `assert calls == ...` 会失败，说明测试捕获到了重复工作。`calls` 是演示用的进程内列表，正式项目不应把当前用户保存在共享全局状态中。
:::

延伸阅读 · [依赖注入](https://fastapi.tiangolo.com/zh/tutorial/dependencies/) · [子依赖](https://fastapi.tiangolo.com/zh/tutorial/dependencies/sub-dependencies/)
