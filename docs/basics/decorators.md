# 闭包与装饰器

`clean` 负责去掉空格，`find` 负责搜索。现在想在调用它们时都记一条日志。把打印语句写进每个函数，业务代码就会和记录日志的代码混在一起。Python 里有一种常见做法，保留原有函数，再给它加上一层负责打印的函数。

## 把函数交出去

[上一章](./closures)的 `make_label` 记住了一个前缀。这里把传进去的东西换成函数。`trace` 接收一个名为 `func` 的参数，返回内部函数 `wrapper`。这个内部函数负责在调用 `func` 的前后做一些事，所以常叫作**包装器**。

<<< @/../examples/basics/b14_wrapping.py#wrap [basics/b14_wrapping.py]

```text
开始
结束
API
```

`logged = trace(clean)` 执行时，`clean` 这个函数被交给了 `trace`。`trace` 定义好 `wrapper`，把它返回给 `logged`。此时没有调用 `clean`，也没有输出。

后面的 `print(logged(" API "))` 才开始处理文字。

| 执行顺序 | 这一行做什么 |
|---|---|
| `logged(" API ")` | 进入 `wrapper`，参数 `word` 是带空格的原文 |
| `print("开始")` | 输出“开始” |
| `result = func(word)` | `func` 指向原来的 `clean`，所以得到 `"API"` |
| `print("结束")` | 输出“结束” |
| `return result` | 把 `"API"` 交给最外层的 `print`，产生最后一行 |

最容易遗漏的是 `return result`。少了它，清理照样会发生，前两条日志也都在，最外层收到的却是 `None`。

## 去掉计时，先看谁调用了谁

如果所有调用都需要日志，可以让名字 `clean` 直接指向包装器。写成普通赋值就是 `clean = trace(clean)`。等号右边先拿到原函数，等号左边再接收返回的新函数。

把 `@trace` 写在 `def clean` 上面，就是这次赋值的简写。这里的 `trace` 叫作**装饰器**。它接收原函数，决定定义结束后，函数名指向什么对象。

函数还有一个 `__name__` 属性，保存函数名字。下面用它看清哪一行在定义时就执行了。

<<< @/../examples/basics/b14_wrapping.py#at [basics/b14_wrapping.py]

```text
注册 clean
准备查询
开始 API
结束
API
wrapper
```

**第一条日志为什么比“准备查询”更早？** 执行到函数定义时，Python 已经把原来的 `clean` 交给 `trace`，这时就打印了“注册 clean”。`trace` 只负责准备包装器，还没有处理任何单词。

程序随后打印“准备查询”。真正执行 `clean("API")` 时，才进入 `wrapper`。它仍能通过闭包里的 `func` 找到原来的清理函数。最后一行的 `wrapper` 则说明，现在名字 `clean` 指向的函数本来叫 `wrapper`。

如果一个模块首次被导入时定义了这样的函数，注册也可能在[导入时](./modules)发生，根本不需要等到第一次查询。

## wraps，为什么日志里还能看到原函数名

现在想让同一个装饰器也支持带关键字参数的函数。这里要处理两件事。

- **转发参数。** [`*args` 和 `**kwargs`](./arguments) 在定义里收集传入的值，在调用 `func(*args, **kwargs)` 时把它们展开。包装器不用事先知道每个函数有哪些参数。
- **保留函数信息。** 标准库 `functools` 提供 `wraps`。`@wraps(func)` 装饰内部的包装器，把原函数的名字、说明文字等信息复制过来，还通过 `__wrapped__` 保留对原函数的引用。

这里把 `from functools import wraps` 写在 `trace` 里面，`wraps` 就是这个函数里的局部名字。每次执行 `trace` 时都会执行导入语句，通常可直接取到已经加载过的模块。

<<< @/../examples/basics/b14_wrapping.py#wrapped [basics/b14_wrapping.py]

```text
page
进入 page
接口设
接口
```

第一行能看到原来的名字 `page`。第二、三行来自 `page("接口设计", limit=3)`，包装器收到位置参数 `("接口设计",)` 和关键字参数 `{"limit": 3}`，原样转交给原函数。

最后一行直接调用 `page.__wrapped__` 指向的原函数，没有经过日志包装器，`limit` 也使用默认值 2。这个对照说明，两个函数的名字可以相同，实际执行的代码却不同。

`wraps` 还让读取函数签名的工具可以沿着 `__wrapped__` 找到原函数。它不会替我们调用原函数或转交返回值，那两件事仍然由包装器完成。

## 一个记录耗时的装饰器

装饰器本身也可能需要设置。检索和导入共用计时代码，但希望记录里有不同的业务名称。写成 `@timed("检索")`，就多出了一次调用。

`timed("检索")` 先接收标签，返回一个装饰器 `decorate`。接下来 `decorate` 接收待包装的函数，返回 `wrapped`。这种专门用来创建装饰器的函数，常叫作**装饰器工厂**。

| 什么时候 | 谁拿到什么 | 交出去什么 |
|---|---|---|
| 读到 `@timed("检索")` | `timed` 拿到标签 `"检索"` | `decorate` 函数 |
| 定义好 `find` | `decorate` 拿到原来的 `find` | `wrapped` 函数，此后由 `find` 这个名字调用 |
| 每次调用 `find("部署")` | `wrapped` 拿到搜索词 | 查询结果，或者原函数抛出的异常 |

标准库 `time` 里的 `perf_counter()` 会读取一个适合计时的数值，前后两次相减得到经过的秒数。起点放在 `wrapped` 内部，这样每次查询都会重新计时。`records` 中每一项都是 `(业务标签, 经过的秒数)`。

下面的例子调用两次，第二次故意传入 `None`。`finally` 会在返回结果或异常离开前执行。实际耗时每次都会变化，页面只显示稳定的记录数量和标签。

<<< @/../examples/basics/b14_wrapping.py#timed [basics/b14_wrapping.py]

```text
['部署']
调用方收到了 TypeError
2
['检索', '检索']
```

<a id="验证调用顺序"></a>

| 调用 | 原函数做了什么 | `finally` 做了什么 | 调用方得到什么 |
|---|---|---|---|
| `find("部署")` | 在三个标题里找到一项 | 追加第一条耗时记录 | `['部署']` |
| `find(None)` | 判断 `None in "接口规范"` 时抛出 `TypeError` | 追加第二条耗时记录 | 异常传到外面的 `except` |

第二次调用出错后，控制流直接转到 `except TypeError`，所以“查询结束”没有打印。`finally` 只做记录，`try` 中的返回值和原来的异常都能交给调用方。如果在 `finally` 里写 `return`，就可能覆盖原来的结果，甚至让异常消失。

这里把记录放在列表里只是为了看清发生了几次。配套工程的 `basics/b14_decorators.py` 用同样的结构直接打印每次耗时，秒数乘以 1000 得到毫秒。如果把读取起点的语句移到 `decorate` 里，起点就只在定义函数时取了一次，连两次查询之间的空闲时间都会被算进去。

## 为什么装饰器换个位置，路由就漏了日志

一个接口的“路由”可以先理解为**从请求路径找到处理函数的规则**。下面用字典模拟登记的这一步。`routes["/draft"]` 取到的是一个函数，再加上 `()` 就会执行它。例子不启动服务器。

- `get(path)` 返回装饰器 `register`。`register` 把收到的函数存进字典，再原样返回这个函数。
- `audit(func)` 返回一个包装器，在调用前打印“进入”，离开时打印“退出”。

当两个装饰器叠在一起时，先从上往下求出装饰器表达式的值，接着从**最靠近函数定义的那一层开始**应用。这里 `@get("/draft")` 紧靠 `def draft`，所以先登记，后包装。

<<< @/../examples/basics/b14_registration.py [basics/b14_registration.py]

```text
False
进入
退出
1
1
```

把原函数暂时叫作 `raw`，两层的结果可以分开看。

| 顺序 | 发生的调用 | `routes["/draft"]` 指向 | 这一层返回 |
|---|---|---|---|
| 1 | `get("/draft")(raw)` | 原函数 `raw` | `raw` |
| 2 | `audit(raw)` | 仍然是原函数 `raw` | 新包装器，最终由 `draft` 指向 |

所以第一行 `routes["/draft"] is draft` 为 `False`。第二至四行来自直接调用 `draft()`。最后一行来自通过路径调用 `routes["/draft"]()`，只得到 1，没有任何日志。

`routes["/draft"] is draft.__wrapped__` 在这个版本里为 `True`。用 `is` 可以比较实际是不是同一个对象，只看 `__name__` 则会被 `wraps` 保留下来的名字迷惑。

### 先包装，再登记，异常时也会有退出记录

下面让 `@audit` 紧靠函数定义。`@get` 接到的就是已经带日志的包装器。还增加了一条路径 `/withdrawn`，用它观察业务函数抛出异常时的行为。

<<< @/../examples/basics/b14_wrapping.py#registered [basics/b14_wrapping.py]

```text
True
进入
退出
1
进入
退出
1
进入
退出
已撤回
```

第一次和第二次分别直接调用、通过路由调用，都执行同一个包装器。第三次经过 `/withdrawn`，内部抛出 `ValueError`，包装器先在 `finally` 打印“退出”，再由调用方显示“已撤回”。

这也解释了为什么有时直接调用函数的测试通过了，真实请求却漏掉日志。需要看框架登记的究竟是哪一个对象。后面的 [FastAPI 路由注册](../fastapi/routing)会讲 `@app.get(...)` 如何登记路径、HTTP 方法与端点。请求级的权限检查还可以交给[依赖注入](../fastapi/depends)。

## 选修 · 等待异步端点完成

同步例子已经能说明装饰顺序。异步代码还多了一件事，调用处理函数和等到它执行完成是两个时刻。完整的调度过程会在[协程与事件循环](../engineering/asyncio)展开。

::: details 两层异步包装器，为什么先退出内层？
这里的例子只用标准库。读代码前先看四个新写法。

| 写法 | 在本例中做什么 |
|---|---|
| `async def docs(limit: int)` | 声明协程函数。`: int` 提示参数期望为整数。调用它会得到一个协程对象，函数体还没有完成 |
| `await func(...)` | 在当前协程中等待被调用的异步操作完成，取得它的结果或收到异常 |
| `await asyncio.sleep(0)` | 暂停当前任务一次，给事件循环机会运行其他任务 |
| `asyncio.run(main())` | 在独立脚本里启动事件循环，运行 `main` 协程直到结束 |

文件开头三引号括起来的文字是模块说明。`audit("外层")` 和前面的 `timed("检索")` 都先接收标签，再返回装饰器。下面同时展示了两种登记顺序。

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

`/docs` 先套内层，再套外层，最后才登记。调用时先到外层，外层等待内层，内层又等待原函数。因此原函数给出 3 后，内层先完成自己的 `finally`，然后才轮到外层。两层都返回同一个值 3。

`/draft` 先登记原函数，外面的“漏记”包装器只绑定到了 `draft` 这个名字。通过路径调用只得到 1。若登记的是包装器，第一行就会是 `True True`，最后一个 1 前还会依次出现“进入 漏记”和“退出 漏记”。

`return await func(...)` 中的 `await` 也很重要。对于这里的协程函数，写成 `return func(...)` 只会把内部协程对象交回去，包装器的 `finally` 会提前执行。此时“退出”只能说明拿到了一个待执行的对象，无法说明业务已经处理完成。
:::

下一章会遇到另一类调用后不立即给出全部结果的函数。它可以先交出一项数据，记住暂停的位置，等下一次读取时再继续。见[迭代器与生成器](./generators)。

延伸查阅 · [Python 3.12 函数定义与装饰器](https://docs.python.org/zh-cn/3.12/reference/compound_stmts.html#function-definitions) · [functools.wraps](https://docs.python.org/zh-cn/3.12/library/functools.html#functools.wraps) · [perf_counter](https://docs.python.org/zh-cn/3.12/library/time.html#time.perf_counter) · [协程与任务](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html#coroutines)
