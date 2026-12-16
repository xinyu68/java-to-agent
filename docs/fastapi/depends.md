# Depends 依赖注入

列表接口和详情接口都要知道当前读者。如果把读请求头、验证身份、读取用户信息分别复制两遍，规则很容易分叉。先用一个教学请求头来观察依赖解析，然后再把它替换成真正的身份检查。

## 从 Spring 的注入思路出发

Spring 常把生命周期长的 Service 注入 Controller。FastAPI 的 `Depends` 描述“处理当前请求前，先调用谁，拿哪个返回值”。框架还能从依赖函数的签名里继续发现请求参数，组装成依赖图。

<<< @/../examples/web/f08_depends.py [web/f08_depends.py]

## 一次请求如何执行

1. `reader` 声明 `Header()`，默认把 Python 变量 `x_reader` 映射到 HTTP 头 `X-Reader`。未提供时框架报 422。
2. `allowed` 需要 `reader` 的返回值。传入 `guest` 时它抛 403，业务函数不会执行。
3. `documents` 本身也需要 `reader`。同一次请求里相同依赖通常会复用已经得到的结果。观察 `calls`，每个真正进入 `reader` 的请求只记一次。
4. 依赖返回值被填到 `name`，路由只处理业务逻辑。`Annotated` 把类型提示与注入说明放在一起。

## 在 PyCharm 观察同一次请求的复用

分别在 `calls.append(x_reader)`、`if name == "guest"`、`return {"reader": name}` 三行点断点，再右键 **Debug**。每次停下先记下变量，再点 Resume。三次请求按脚本顺序发送。

| 头部 | reader | allowed | documents | 对外结果 |
|---|---|---|---|---|
| 无 | 未进入 | 未进入 | 未进入 | 422 |
| `guest` | 记录一次 | 抛出异常 | 未进入 | 403 |
| `alice` | 记录一次 | 正常结束 | 返回字典 | 200 |

运行结束后应看到 `{'reader': 'alice'} ['guest', 'alice']`。这条输出还说明，上一次请求的 guest 并没有被下一次的 alice 复用。

两种注入位置各有用途。`dependencies=[Depends(allowed)]` 让检查发生，路由不需要它的返回值。`name: Annotated[str, Depends(reader)]` 告诉框架把已解析的值送到参数里。若把 `allowed` 的异常改成 `return False`，这条依赖只会正常返回一个被忽略的布尔值，原先的 403 断言就会失败。要终止请求，应明确抛出 HTTP 异常。

## 为什么传函数名而不加括号

`Depends(reader)` 把可调用对象交给框架，下一次请求时再调用。`Depends(reader())` 会在定义阶段就尝试执行它，缺少请求参数或得到不可调用的值。只有“工厂函数返回另一个依赖函数”才适合在里面写一次调用。

这个请求头由调用者填写，不能构成认证凭据。稍后会用[身份与资源权限](./auth)里的令牌映射来替换。第 14 章会用 `yield` 依赖实现会话清理。

## 自己动手

只把路由参数处的 `Depends(reader)` 改成 `Depends(reader, use_cache=False)`。记录 alice 请求触发了几次 reader，再恢复缓存。

::: details 展开参考解法与验收结果
该路由先执行 `allowed` 子依赖，再执行不复用缓存的读取，alice 会出现两次。最后的断言会变红，说明测试捕获到了重复工作。`calls` 是演示用的进程内列表，正式项目不应把当前用户保存在共享全局状态中。
:::

延伸阅读 · [依赖注入](https://fastapi.tiangolo.com/zh/tutorial/dependencies/) · [子依赖](https://fastapi.tiangolo.com/zh/tutorial/dependencies/sub-dependencies/)
