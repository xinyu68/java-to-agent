# 从 Java 接口到 Python Protocol 与泛型

想测试“清理标题、生成提示、调用模型、拒绝空回复”这一段逻辑。每次修改都请求外部服务，既慢又难复现。先把用到的能力写出来，再用一个能记录调用的替身。这里的两个客户端只在本地处理字符串，没有网络和模型费用。

## 从调用者反推最小接口

如果在 Java 中给构造器注入 `ModelClient`，实现类通常声明 `implements ModelClient`。在 Python 中也可以把依赖作为参数传给函数。`Protocol` 允许静态检查器根据成员和签名判断兼容性，已有客户端可以不改继承关系就接入。

<<< @/../examples/basics/b17_protocols.py#client [basics/b17_protocols.py]

按同一个标题分别调用两次。下面的代码与刚才的定义放在同一文件。

```python
fake = FakeClient(" 事务摘要 ")
print(summarize(PreviewClient(), " 提交事务 "))
print(summarize(fake, " 提交事务 "))
print(fake.calls)
```

```text
概括：提交事务
事务摘要
[('概括：提交事务', 12)]
```

1. `summarize` 将外侧空格去掉，按业务约定加上“概括：”，把结果作为位置参数传入。`limit` 必须能按这个关键字传递。示例用字符数限制预览长度，后面的真实模型按 token 计量。
2. `PreviewClient` 截取输入，方便观察提示文本。`FakeClient` 固定返回预设答案，还把实际参数记在实例自己的列表中。两者都没有继承 `ModelClient`。
3. `summarize` 清理回复后交给调用者。只检查“事务摘要”会漏掉提示拼错、次数翻倍的错误。第三行让这些变化也能被测试发现。

假如接入另一个 SDK，它提供 `generate(text, max_length)`，可以加一个适配器，在 `complete` 里转换参数名。让业务函数继续依赖小接口，避免每个调用者都知道 SDK 的方法名。

::: details 自测 · 把客户端里的 limit 改叫 size，参数数量相同，为什么仍可能失败？
业务调用明确传了 `limit=12`。如果实现只接受 `size`，解释器会报告未知关键字。将实际客户端作为参数传到 `summarize` 时，静态检查器也有机会在运行前发现这种不兼容。
:::

## 用错误实现验证运行时边界

<<< @/../examples/basics/b17_protocols.py#wrong [basics/b17_protocols.py]

```python
wrong = WrongClient()
print(isinstance(wrong, ModelClient))
try:
    wrong.complete("测试", limit=12)
except TypeError:
    print("调用签名不匹配")
```

```text
True
调用签名不匹配
```

`@runtime_checkable` 让这个协议可以用于 `isinstance`。本例中对象有 `complete`，运行时检查就通过了。它不会替你验证方法参数与返回类型。删掉协议上的装饰器，直接调用 `isinstance(wrong, ModelClient)` 本身就会抛 `TypeError`，静态类型提示仍可用。

把 `summarize(wrong, "提交")` 写在 PyCharm 里，观察参数类型提示。即使编辑器没有提示，也能用上面的真实调用复现失败。第三方数据仍需在入口检查，静态类型无法保证模型实际返回非空文本。

| 需要表达的约束 | 可以从这里开始 |
|---|---|
| 一个可传递的单参数文本处理函数 | `Callable[[str], str]` |
| 有命名方法、关键字参数的客户端 | `Protocol` |
| 一组受自己控制的子类，共用模板逻辑、必须实现某些抽象方法 | [抽象基类](./classes) |

## 泛型保留输入和输出之间的类型关系

如果把多条结果装进同一种批次，第一项可能是文本，也可能是整数。写成 `str | int | None` 会让取到文本批次的调用者也要考虑整数。Python 3.12 可以在类名或函数名后声明类型参数。

下面沿用本页开头导入的 `dataclass`。如果单独运行，在文件顶部加上 `from dataclasses import dataclass`。

<<< @/../examples/basics/b17_protocols.py#generic [basics/b17_protocols.py]

```python
words = singleton("草稿")
counts = singleton(12)
empty = Batch[str]([])
print(words.first(), counts.first(), empty.first())
```

```text
草稿 12 None
```

- `singleton[T]` 把传入值的类型带到 `Batch[T]`。传入字符串得到 `Batch[str]`，其中 `first` 的静态返回类型是 `str | None`。整数批次对应 `int | None`。
- 两处 `T` 分别在函数和类内声明，各有作用域。即使改写成 `def singleton[U](value: U) -> Batch[U]`，关系依然成立。
- `None` 代表空批次。用 `if self.items` 判断列表有无元素，首个元素是 `0` 时仍能返回 `0`。访问 `words.first().upper()` 前要先排除空值。
- 在旧项目里也可能见到 `T = TypeVar("T")` 再写 `class Batch(Generic[T])`。本章使用的方括号声明语法需要 Python 3.12 或更新版本。

::: details 自测 · 为什么 Batch[str]([12]) 可能构造成功？
`dataclass` 的构造器把传入列表赋给字段，类型参数提供的是静态信息。可以观察 PyCharm 的提示，再打印 `Batch[str]([12]).first()` 验证运行时仍可能得到整数。也不能用 `isinstance(value, Batch[str])` 检验内部元素，应先检查容器再检查元素。
:::

## 自己动手

在 PyCharm 右键运行 `basics/b17_protocols.py`。先观察两个成功调用和一个故意失败的调用。接着新建一个替身，验证空标题和空回复都会被拒绝，但只有后者产生一次调用记录。

::: details 展开参考解法与验收结果
把这段放在文件末尾，使用上方已有的类和函数。

```python
client = FakeClient("   ")
for title in ["  ", "索引"]:
    try:
        summarize(client, title)
    except ValueError as exc:
        print(exc, len(client.calls))
assert client.calls == [("概括：索引", 12)]
```

```text
缺少标题 0
空回复 1
```

如果将 `calls` 移成类属性，前面的替身已经写入一条记录，最后的断言就会失败。下一章继续排查[复制对象与共享状态](./copies)。
:::

延伸阅读 · [Protocol 与运行时检查](https://docs.python.org/zh-cn/3.12/library/typing.html#typing.Protocol) · [用户定义的泛型](https://docs.python.org/zh-cn/3.12/library/typing.html#user-defined-generic-types)
