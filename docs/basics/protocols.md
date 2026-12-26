# 从 Java 接口到 Python Protocol 与泛型

假设一个标题摘要功能已经写好了。平时它要把标题交给模型客户端，测试时只想用一个返回固定文字的对象。两种对象怎么才能用在同一处？

先从调用方需要的一个方法讲起，再看怎样保留一批结果中每个元素的类型。下面所有客户端都只在本地处理字符串，没有网络请求。

## 从调用者反推最小接口

最简单的客户端收到一行提示文字，返回前几个字符作为预览。`prompt` 是提示文字，`limit` 是最多保留的字符数。[函数签名](./arguments)里单独的 `*` 表示后面的 `limit` 必须按名字传。

```python
class PreviewClient:
    def complete(self, prompt: str, *, limit: int) -> str:
        return prompt[:limit]


client = PreviewClient()
print(client.complete("接口设计说明", limit=4))
```

```text
接口设计
```

最后一行只关心三件事。对象有一个叫 `complete` 的方法，它接受这段文字和名叫 `limit` 的参数，并且返回字符串。调用方并不关心客户端怎样生成这段文字。

### 用 Protocol 写出这个约定

在 Java 里，通常会把这个方法声明在 `ModelClient` 接口中，由实现类写出 `implements ModelClient`。Python 标准库里的 `Protocol` 允许按成员和调用方式判断两种类型能否配合。一个已经写好的类即使没有声明继承这个协议，也可以满足它。

`class ModelClient(Protocol)` 声明一个协议。方法里的 `...` 是 Python 的省略号写法，在这里表示只描述签名，具体逻辑交给实现类。函数参数 `client: ModelClient` 则表示接收一个满足这份约定的对象。

```python
from typing import Protocol


class ModelClient(Protocol):
    def complete(self, prompt: str, *, limit: int) -> str:
        ...


class PreviewClient:
    def complete(self, prompt: str, *, limit: int) -> str:
        return prompt[:limit]


def preview(client: ModelClient) -> str:
    return client.complete("接口设计说明", limit=4)


print(preview(PreviewClient()))
```

```text
接口设计
```

`PreviewClient` 的定义和上一段完全相同。静态检查器比较它和协议里的方法，发现参数与返回类型都兼容。真正执行时，`client.complete(...)` 仍然调用传进来的那个对象的方法。

如果协议里的 `prompt` 可以按名字传，实现也应当接受这个名字。即使上面的业务代码恰好按位置传递了提示文字，协议仍允许其他调用方写 `prompt="接口设计说明"`。

### 替身怎么记住每一次调用

现在希望客户端无论收到什么，都返回固定的“事务摘要”。同时还想知道它实际收到了哪个标题、长度限制是多少。这种代替外部服务、行为可以预先确定的对象叫作**测试替身**。

`self.calls` 在每次创建实例时初始化为空列表。`list[tuple[str, int]]` 沿用[上一章的嵌套注解](./typing)，表示列表里的每一项都是一对“字符串、整数”。

```python
class FakeClient:
    def __init__(self, answer: str):
        self.answer = answer
        self.calls: list[tuple[str, int]] = []

    def complete(self, prompt: str, *, limit: int) -> str:
        self.calls.append((prompt, limit))
        return self.answer


first = FakeClient("事务摘要")
second = FakeClient("另一个回答")
print(first.complete("提交事务", limit=12))
print(first.calls)
print(second.calls)
```

```text
事务摘要
[('提交事务', 12)]
[]
```

第一行显示的是预先给定的回答。第二行记录的是实际调用时传入的数据。第二个对象没有收到调用，所以第三行还是空列表。`FakeClient` 接受了 `limit` 并记下它，返回内容始终由 `answer` 决定。

## 换客户端以后，业务函数做了什么

下面的 `summarize` 先清理标题，标题只有空格时直接拒绝。标题有效时，它给文字加上“概括：”，调用一次 `complete`，最后去掉回复两端的空白。如果回复也只是一串空格，就报告“空回复”。

这里的 `raise ValueError(...)` 和 `except ValueError` 沿用[异常处理](./errors)的写法。最后一行 `assert 条件` 用来核对调用记录。普通运行时，条件成立便继续执行，不打印内容。条件不成立会报 `AssertionError`。Python 的优化模式可以省略断言，所以这里用它检查测试结果，业务输入仍用 `if` 和 `raise` 判断。

<<< @/../examples/basics/b17_clients.py#clients [basics/b17_clients.py]

```text
概括：提交事务
事务摘要
[('概括：提交事务', 12)]
缺少标题 0
空回复 1
```

前两次调用传入同一个标题，`summarize` 生成的提示文字相同。预览客户端截取前 12 个字符，整段文字都能放下。替身返回设定好的 `" 事务摘要 "`，经清理后得到“事务摘要”。第三行能看出，实际送给替身的是已经去掉多余空格、加好前缀的提示文字。

后两次调用用的是新对象 `blank`，它的回答始终是三个空格。两条错误信息旁边的数字来自 `len(blank.calls)`。

| 输入标题 | 哪一步先失败 | 到这一步累计收到几次调用 |
|---|---|---|
| `"  "` | 清理标题后发现为空，还没进入 `complete` | 0 |
| `"索引"` | 标题通过检查，收到回复后发现回复为空 | 1 |

如果只看错误信息，很容易漏掉“标题为空却仍然请求了一次服务”的问题。最后一行断言还核对了内容和次数，确保这批记录里只有 `("概括：索引", 12)` 这一项。

这里的 `limit` 只是预览示例约定的字符数。真实模型接口常用 token 作为计量单位，长度含义要按具体接口确定。

## 用错误实现验证运行时边界

如果新客户端也有 `complete`，却把参数名写成了 `size`，用 `limit=12` 调用就会失败。运行之前，`isinstance` 能判断出这种差别吗？

普通协议默认不能直接用于 `isinstance`。在协议上加上 `@runtime_checkable`，才可以用它做简单的运行时检查。这个装饰器让 Python 检查所需的成员是否存在，它不会逐一核对参数名称和返回值类型。

下面特意把不兼容的对象传给 `preview`，对比成员检查和真正调用的结果。

```python
from typing import Protocol, runtime_checkable


@runtime_checkable
class ModelClient(Protocol):
    def complete(self, prompt: str, *, limit: int) -> str:
        ...


class WrongClient:
    def complete(self, prompt: str, *, size: int) -> str:
        return prompt[:size]


def preview(client: ModelClient) -> str:
    return client.complete("测试", limit=12)


wrong = WrongClient()
print(isinstance(wrong, ModelClient))
try:
    print(preview(wrong))
except TypeError:
    print("调用签名不匹配")
```

```text
True
调用签名不匹配
```

同一个对象在三种检查中会得到不同的结果。

| 检查 | 能看到什么 |
|---|---|
| 静态检查 `preview(wrong)` | 协议需要 `limit`，实现只接受 `size`，参数不兼容 |
| 运行 `isinstance(wrong, ModelClient)` | 找到了 `complete`，结果是 `True` |
| 真正执行 `client.complete("测试", limit=12)` | `limit` 这个名字没有参数接收，抛出 `TypeError` |

用 mypy 1.18.2 按 Python 3.12 检查这段代码，能看到下面这条提示。它在分析 `preview(wrong)` 时就找到了问题。上面的两行输出来自实际执行，两者可以同时成立。

```text [静态检查消息节选]
Argument 1 to "preview" has incompatible type "WrongClient"; expected "ModelClient"
```

此处知道错误来源，才用简短的提示展示 `TypeError`。在真实客户端里，方法内部也可能发生同一类型的异常，定位时还需要看回溯和具体消息。就算静态检查通过，也不能从 `-> str` 推断一段文字一定非空。

::: details 第三方客户端只提供 generate 方法怎么办
可以用一个小类接收原来的客户端，对外提供约定的 `complete`，在里面把 `limit` 换成第三方需要的 `max_length`。这种做法叫作**适配器**。这里假定两边都按字符数限制长度。

```python
class Vendor:
    def generate(self, text: str, max_length: int) -> str:
        return text[:max_length]


class Adapter:
    def __init__(self, vendor: Vendor):
        self.vendor = vendor

    def complete(self, prompt: str, *, limit: int) -> str:
        return self.vendor.generate(prompt, max_length=limit)


client = Adapter(Vendor())
print(client.complete("文档索引", limit=2))
```

```text
文档
```

`Adapter` 自己接收 `limit=2`，转交给 `generate` 时使用 `max_length=2`。这样其他调用方仍然可以按 `complete` 的约定工作。
:::

### Callable、Protocol 和抽象基类怎么选

| 调用方真正需要什么 | 常用写法 |
|---|---|
| 收到一段文字，返回一个判断结果 | [`Callable[[str], bool]`](./typing)，直接把函数传进来 |
| 对象提供指定的方法，支持指定的关键字参数 | `Protocol`，例如要求有 `complete(..., limit=...)` |
| 一组子类共享实现，缺少指定方法就不允许创建实例 | [抽象基类](./classes)，用 `ABC` 和 `@abstractmethod` 描述 |

## 泛型保留输入和输出之间的类型关系

上面解决的是“传进来的对象能做什么”。现在换一个问题。一次处理多篇文档时，可能要保存一批标题，也可能要保存一批页数。它们都能取出第一项，怎样让检查器知道标题批次里取出的是文字？

### 先看只有一个类型参数的类

上一章的 `def first[T](...)` 把列表元素和返回值关联起来。Python 3.12 也可以在类名后写 `[T]`。`class Batch[T]` 读作“一批元素，元素的类型用 `T` 表示”。

`items: list[T]` 表示批次里的列表。`first` 返回的 `T | None` 意味着，批次非空就交出一个这种类型的值，空批次返回 `None`。`@dataclass` 会根据 `items` 字段生成初始化方法。

```python
from dataclasses import dataclass


@dataclass
class Batch[T]:
    items: list[T]

    def first(self) -> T | None:
        if self.items:
            return self.items[0]
        return None


words = Batch[str](["草稿", "发布"])
counts = Batch[int]([0, 12])
empty = Batch[str]([])
print(words.first())
print(counts.first())
print(empty.first())
```

```text
草稿
0
None
```

| 创建的对象 | 代入的 `T` | `first()` 的静态返回类型 | 本次的值 |
|---|---|---|---|
| `words` | `str` | `str \| None` | `"草稿"` |
| `counts` | `int` | `int \| None` | `0` |
| `empty` | `str` | `str \| None` | `None` |

判断条件是 `if self.items`，检查整个列表有没有元素。`[0, 12]` 有两个元素，第一个值虽然是零，仍然可以取出来。调用方要区分零和空批次，应当用 `is None` 判断结果。

### 由传入的值推断批次类型

只有一条结果时，可以用一个函数把它放进列表，再构造一批结果。函数名后的 `[U]` 声明了这个函数自己的类型参数。`value: U` 和 `-> Batch[U]` 关联起来，参数是什么类型，返回批次的元素就是什么类型。

```python
from dataclasses import dataclass


@dataclass
class Batch[T]:
    items: list[T]

    def first(self) -> T | None:
        if self.items:
            return self.items[0]
        return None


def singleton[U](value: U) -> Batch[U]:
    return Batch([value])


words = singleton("draft")
counts = singleton(12)
word = words.first()
if word is not None:
    print(word.upper())
print(counts.first())
```

```text
DRAFT
12
```

`words` 对应 `Batch[str]`。`word` 先有字符串或 `None` 两种可能，经过 `if word is not None` 后，分支里只剩下字符串，可以调用 `upper()`。如果返回类型笼统写成 `str | int | None`，即使排除了 `None`，还得考虑整数。

配套工程的 `basics/b17_protocols.py` 把函数写成 `def singleton[T](value: T) -> Batch[T]`。类和函数各自声明类型参数，即使都取名 `T`，它们也各有自己的作用范围。这里用两个字母便于区分。

::: details 类型参数会检查实际装入的元素吗？
`Batch[str]([12])` 与字段约定不符，静态检查工具可以报告错误。普通数据类生成的初始化方法仍有可能直接保存整数列表。`isinstance(value, Batch[str])` 也不能逐个验证元素，这样使用带参数的泛型会触发 `TypeError`。运行时要先判断对象是不是 `Batch`，再逐项检查它的内容。

这里的方括号声明语法从 Python 3.12 开始提供。旧项目中可能先从 `typing` 导入 `TypeVar` 和 `Generic`，写 `T = TypeVar("T")` 声明类型参数，再写 `class Batch(Generic[T])`。两种写法都能描述批次与元素类型的关系。
:::

泛型说明了元素的类型，至于两份数据有没有共用同一个列表，还要看对象是怎么创建和复制的。下一章从给搜索结果加标签讲起，介绍[可变对象、浅拷贝与深拷贝](./copies)。

延伸查阅 · [Python 3.12 的 Protocol 和运行时检查](https://docs.python.org/zh-cn/3.12/library/typing.html#typing.Protocol) · [用户定义的泛型](https://docs.python.org/zh-cn/3.12/library/typing.html#user-defined-generic-types) · [类型参数列表](https://docs.python.org/zh-cn/3.12/reference/compound_stmts.html#type-params)
