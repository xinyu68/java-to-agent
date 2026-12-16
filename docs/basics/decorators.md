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
