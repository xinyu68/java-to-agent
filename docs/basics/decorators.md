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

先在 PyCharm 新建文件，自己写出能包住 `find` 的同步计时器。先实现不带标签的 `@timed`，再尝试 `@timed("检索")`。关键在于把 `label` 放在工厂参数里，`func` 放在装饰器参数里，真正调用时才收到 `keyword`。写好后对照 `basics/b14_decorators.py`。

把示例末尾的 `print(find(keyword="接口"))` 替换为下面三行，保持它们在 `if __name__ == "__main__":` 中的缩进。第二次故意传入与类型注解不符的值，测试业务代码报错时包装器怎么做。

```python
print(find("部署"))
print(find(None))
print("查询结束")
```

先预测哪一行不会打印。将 `return decorate`、`return wrapped` 和 `start = ...` 依次设为断点，右键 **Debug**。

| 位置 | 命中次数 | 此时手里有什么 |
|---|---|---|
| `return decorate` | 1 | 标签“检索” |
| `return wrapped` | 1 | 标签和待包装的原函数 |
| `start = ...` | 2 | 两次的位置参数分别为 `("部署",)`、`(None,)` |
| `finally` 内的 `print` | 2 | 一次正常返回，一次有异常待抛出 |

::: details 验收 · 为什么“查询结束”没有打印
第一次有一条耗时记录，调用方打印 `['部署']`。第二次执行 `None in "接口规范"` 会抛 `TypeError`。Python 在异常离开 `wrapped` 前执行 `finally`，所以仍有第二条耗时记录。调用方收到这个异常，后续的 `print("查询结束")` 不会运行。错误输出和普通输出可能在控制台交错。

要保留原行为，`try` 中要有 `return func(...)`，而 `finally` 中只做记录。把 `return` 写在 `finally` 里会覆盖已有返回值，还可能吞掉原异常。如果日志代码自己又抛错，调用方也可能只看到新的错误。
:::

::: details 自测 · 计时器放到 decorate 里、wrapped 外面，两次调用测到的分别是什么？
起点在函数定义时只取了一次。每次都从注册时刻累积到本次结束，两次调用之间的空闲时间也被计入了。单次耗时要在每次进入包装器时重新取起点。
:::

## 为什么装饰器换个位置，路由就漏了日志

这次仍然只用同步函数。想象一个极简的 Web 框架。定义接口时先把某个函数存进字典，收到请求后再按路径取出来调用。现在要记录每次访问草稿的操作。为什么手工执行 `draft()` 能看到日志，从字典里取出函数执行却没有日志？

<<< @/../examples/basics/b14_registration.py [basics/b14_registration.py]

```text
False
进入
退出
1
1
```

把最初的函数叫作 `raw`。上面的定义相当于先后完成两次调用，`draft = audit(get("/draft")(raw))`。装饰器表达式从上到下求值，包装函数时从下到上应用。

| 执行步骤 | 字典里保存的对象 | 当前函数名最终指向 |
|---|---|---|
| `get("/draft")(raw)` | 原函数 `raw` | 这一层返回 `raw` |
| `audit(raw)` | 仍然是 `raw` | 新函数 `wrapped` |

在 `routes[path] = func` 处打断点，执行完模块里的函数定义后，再停到第一处 `print`。可以在 **Evaluate Expression** 里检查 `routes["/draft"] is draft.__wrapped__`，结果为 `True`。`@wraps` 保留了名字，所以只比较 `__name__` 分不出这两个对象。

::: details 动手修复 · 只移动一行，让路由调用也有一对日志
让 `@get` 在上面，`@audit` 紧贴函数定义。这样先把原函数包装好，再登记这个包装器。

```python
@get("/draft")
@audit
def draft():
    return 1
```

重新运行完整脚本。第一行变为 `True`，接下来两次都是“进入、退出、1”。再把 `draft` 内的 `return 1` 改为 `raise ValueError("已撤回")`，只保留最后一次路由调用，验证抛错前也有“退出”。
:::

等学到 [FastAPI 的路由注册](../fastapi/routing) 时，再用真实请求验证。`@app.get(...)` 会把路径、HTTP 方法和端点函数登记到框架中，字典只模拟了保存函数这一步。若要让自定义装饰器也参与请求，要确保框架登记了包装函数，并用 `@wraps` 保留原签名的查找线索。授权等请求级逻辑还可以使用[依赖注入](../fastapi/depends)。

## 选修 · 等待异步端点完成

初次学习可以在同步实验处停下。学过[协程与事件循环](../engineering/asyncio)后，再右键运行 `basics/b14_routes.py`。这次两个端点都用 `async def` 声明。直接调用会得到协程对象，`await` 让当前协程等待结果。本例用 `asyncio.run` 在独立脚本里启动异步入口，`asyncio.sleep(0)` 模拟一次主动让出执行权。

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

`audit("外层")` 接收配置，返回负责接收函数的 `decorate`。`decorate` 再创建异步包装器 `wrapped`。和同步示例一样，`get(path)` 返回的 `register` 把此刻收到的函数写进字典，并原样返回它。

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

::: details 自测 · 在 PyCharm 将 return await func(...) 改成 return func(...)，日志还能表示函数执行完成吗？
不能。包装器直接返回内层协程对象，`finally` 会过早执行，调用方可能拿到协程，还会遇到未等待协程的警告。用同步版 `timed` 直接包住此处的异步函数，也只计入了创建协程的时间。

恢复 `await` 后，再把 `draft` 上方两个装饰器对调，第一行应变为 `True True`，输出 1 前出现“进入 漏记”和“退出 漏记”。检查路由表与函数名是否指向同一对象，再确认这个对象能等到业务结果。两项都满足才算通过。
:::

延伸阅读 · [Python 函数定义与装饰顺序](https://docs.python.org/zh-cn/3.12/reference/compound_stmts.html#function-definitions) · [functools.wraps](https://docs.python.org/zh-cn/3.12/library/functools.html#functools.wraps) · [FastAPI 路径操作装饰器](https://fastapi.tiangolo.com/zh/tutorial/first-steps/)
