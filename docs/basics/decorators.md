# 闭包与装饰器

导入器和检索器都需要记录耗时。你熟悉的 Spring AOP 可以在调用前后加入公共逻辑。Python 可以把函数当作值传给另一个函数，让它返回新的可调用对象。

## 把函数交出去

`sorted(["ABC", "d"], key=str.lower)` 里的 `str.lower` 是函数本身，排序时才会作用到每个元素。`key=lambda s: len(s)` 则现场构造了一个接收字符串、返回长度的短函数。两者都能作为参数传递。

## 去掉计时，先看谁调用了谁

```python
def trace(func):
    print("注册", func.__name__)

    def wrapper(word):
        print("开始", word)
        result = func(word)
        print("结束")
        return result

    return wrapper


@trace
def clean(word):
    return word.strip()


print("准备查询")
print(clean("API"))
```

```text
注册 clean
准备查询
开始 API
结束
API
```

**第一行为什么出现在“准备查询”之前？** 解释器定义原函数后立刻执行 `clean = trace(clean)`。此时只打印“注册”，返回的是 `wrapper` 这个函数对象。原函数作为 `func` 被内部函数记住，这就是这里的闭包。

后来调用 `clean("API")`，实际先进入 `wrapper`。内部的 `func(word)` 才调用原函数。最后一行来自最外面的 `print`。如果包装器忘了 `return result`，前四行依然会打印，最后看到的却是 `None`。

在此基础上，给装饰器再加一个参数，就可以为不同业务传入“检索”或“索引”等标签。

## 一个记录耗时的装饰器

<<< @/../examples/basics/b14_decorators.py [basics/b14_decorators.py]

```text
检索 · find 耗时 0.002 ms
['接口规范', '接口测试']
```

这是一次示例输出，耗时随机器和运行状态变化。先退出 `finally`，外层的 `print` 才能拿到查询结果。

按执行时间分成两段理解。

1. **定义时**，`@timed("检索")` 等价于在定义后执行 `find = timed("检索")(find)`。先生成 `decorate`，再传入原函数，得到 `wrapped`。
2. **调用时**，`wrapped` 仍能访问外层的 `label` 和 `func`，这就是闭包。它转发参数，返回原结果，在 `finally` 中记录耗时。即使业务抛异常，这次调用仍有记录。

`@wraps(func)` 保留原来的名称、文档和回溯到原函数的链接。去掉它再打印 `find.__name__`，你会看到包装函数的名字。依赖函数签名的框架尤其在意这点。

## 验证调用顺序

在 `return decorate`、`return wrapped` 和 `start = ...` 依次放断点，调用 `find` 两次。前两个断点各命中一次，第三个命中两次。这个装饰器针对同步函数，包装异步函数时要在包装体中真正 `await`，否则只测到了协程对象的创建时间。

## 为什么装饰器换个位置，路由就漏了日志

先做一个只有“保存函数”和“按路径取函数”的小型路由表。两个端点都用 `async def` 声明。调用它们会得到协程对象，`await` 让当前协程等待结果。本例用 `asyncio.run` 在独立脚本里启动异步入口，`asyncio.sleep(0)` 模拟一次主动让出执行权。

<<< @/../examples/basics/b14_routes.py [basics/b14_routes.py]

```text
True False
进入 外层
进入 内层
退出 内层
退出 外层
3
1
```

`audit("外层")` 接收配置，返回负责接收函数的 `decorate`。`decorate` 再创建异步包装器 `wrapped`。`get(path)` 返回的 `register` 把此刻收到的函数写进字典，并原样返回它。定义阶段，装饰器表达式从上到下求值，随后把结果从下到上应用到原函数。

把原始函数暂时记为 `docs_raw` 和 `draft_raw`，两组定义等价于下面的嵌套调用。

```python
docs = get("/docs")(audit("外层")(audit("内层")(docs_raw)))
draft = audit("漏记")(get("/draft")(draft_raw))
```

| 路径 | 保存到字典里的函数 | 调用结果 |
|---|---|---|
| `/docs` | 外层包装器 | 外层进入，内层进入，按相反顺序退出 |
| `/draft` | 原始函数 | 直接得到 1，未执行审计包装器 |

直接调用 `await draft(limit=1)` 会打印“漏记”，因为当前变量绑定到包装器。通过路由访问却仍然拿到之前存下的原始函数。这也是只在单元测试中直接调用端点函数可能遗漏的问题。

### 和 FastAPI 的关系

FastAPI 的 `@app.get(...)` 会在定义期间登记路径、HTTP 方法和端点函数。真正收到请求时，框架匹配路由、处理参数与依赖，再调用已登记的端点。示例的字典只模拟了保存端点的过程。想让异步包装器参与请求处理，应让路由装饰器接收到包装好的函数，并通过 `@wraps` 保留指向原函数的 `__wrapped__`，方便框架检查原签名。授权等请求级逻辑也可以用框架的依赖机制表达。

::: details 自测 · 在 PyCharm 将 return await func(...) 改成 return func(...)，日志还能表示函数执行完成吗？
不能。包装器直接返回内层协程对象，`finally` 会过早执行，调用方可能拿到协程，还会遇到未等待协程的警告。恢复 `await` 后，再把 `draft` 上方两个装饰器对调，第一行应变为 `True True`，输出 1 前出现“进入 漏记”和“退出 漏记”。
:::

[Python 函数定义与装饰顺序](https://docs.python.org/zh-cn/3.12/reference/compound_stmts.html#function-definitions) · [FastAPI 路径操作装饰器](https://fastapi.tiangolo.com/zh/tutorial/first-steps/)

::: details 自测 · 计时器放到 decorate 里、wrapped 外面，两次调用测到的分别是什么？
起点在函数定义时只取了一次。每次都从注册时刻累积到本次结束，两次调用之间的空闲时间也被计入了。单次耗时要在每次进入包装器时重新取起点。
:::

## 自己动手

在 `basics/b14_decorators.py` 增加 `print(find("部署"))`。调试时先验证注册次数，再观察两次查询使用的 `keyword`。

把一次调用改成 `find(None)`，观察耗时记录和异常。怎样确保记录耗时不会吞掉错误？

::: details 展开参考解法与验收结果
保留 `try` 中的 `return func(...)`，`finally` 只记录日志，不写 `return`。错误输入产生 `TypeError`，仍应看到一条耗时记录。把返回放在 `finally` 会掩盖先前的异常。
:::

延伸阅读 · [functools.wraps](https://docs.python.org/zh-cn/3.12/library/functools.html#functools.wraps)
