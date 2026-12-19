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

## 对照三次请求的执行路径

按脚本顺序从空的 `calls` 开始。这个列表只是为了记录实验结果，和框架内部的依赖缓存是两件事。

| 头部 | reader | allowed | documents | 对外结果 |
|---|---|---|---|---|
| 无 | 未进入 | 未进入 | 未进入 | 422 |
| `guest` | 记录一次 | 抛出异常 | 未进入 | 403 |
| `alice` | 记录一次 | 正常结束 | 返回字典 | 200 |

运行结束后应看到 `{'reader': 'alice'} ['guest', 'alice']`。这条输出还说明，上一次请求的 guest 并没有被下一次的 alice 复用。

两种注入位置各有用途。`dependencies=[Depends(allowed)]` 让检查发生，路由不需要它的返回值。`name: Annotated[str, Depends(reader)]` 告诉框架把已解析的值送到参数里。若把 `allowed` 的异常改成 `return False`，这条依赖只会正常返回一个被忽略的布尔值，原先的 403 断言就会失败。要终止请求，应明确抛出 HTTP 异常。

## 为什么传函数名而不加括号

`Depends(reader)` 把可调用对象交给框架，下一次请求时再调用。`Depends(reader())` 会在定义阶段就尝试执行它，缺少请求参数或得到不可调用的值。只有“工厂函数返回另一个依赖函数”才适合在里面写一次调用。

这个请求头由调用者填写，不能构成认证凭据。稍后会用[身份与资源权限](./auth)里的令牌映射来替换。[事务与会话](./transactions)会用 `yield` 依赖实现会话清理。

::: details 自测 · 紧接着再发一次 alice 请求，calls 里会有几个 alice？
两个。每次 HTTP 请求有自己的依赖缓存。第二次请求仍会执行一次 `reader`，全局实验列表最终是 `["guest", "alice", "alice"]`。生产服务不要用这个列表存放身份。
:::

## 同一条 SSE，连接为什么晚还了十分钟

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

只把路由参数处的 `Depends(reader)` 改成 `Depends(reader, use_cache=False)`。记录 alice 请求触发了几次 reader，再恢复缓存。

::: details 展开参考解法与验收结果
该路由先执行 `allowed` 子依赖，再执行不复用缓存的读取，alice 会出现两次。最后的断言会变红，说明测试捕获到了重复工作。`calls` 是演示用的进程内列表，正式项目不应把当前用户保存在共享全局状态中。
:::

延伸阅读 · [依赖注入](https://fastapi.tiangolo.com/zh/tutorial/dependencies/) · [子依赖](https://fastapi.tiangolo.com/zh/tutorial/dependencies/sub-dependencies/)
