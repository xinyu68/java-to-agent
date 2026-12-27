# 类型注解与静态检查

一篇文档共 3 页，每页读 2 分钟。程序里有个函数叫 `reading_time`，它收到的第一个参数应该是页数 `3`，还是字符串 `"3"`？返回的是分钟数 `6`，还是文字 `"6 分钟"`？

**类型注解**可以把这些约定直接写在变量名、参数名和函数签名上。调用方读第一行就能知道该传什么、接下来可以对结果做什么。

## 把类型提示翻译成调用约定

在[定义函数](./functions)时，`def reading_time(pages, minutes=2):` 已经能表达两个参数和一个默认值。加上注解后，多了三种可以直接读出来的信息。

- `pages: int` 表示期望传入一个整数。
- `minutes: int = 2` 表示也期望传入整数，省略时使用 2。
- `-> int` 写在右括号后面，表示函数应该返回整数。最后的冒号仍然表示接下来是函数体。

变量名后面也可以写类型。`total: int = reading_time(3)` 把这次调用的结果交给 `total`，同时说明它应该是整数。

<<< @/../examples/basics/b17_hints.py#signature [basics/b17_hints.py]

```text
6
15
```

第一次调用计算 `3 * 2`。第二次写了 `minutes=5`，这次计算 `3 * 5`。两次返回的都是整数，可以继续相加。如果函数只负责打印结果，没有需要交给调用方的值，可以把返回类型标成 `-> None`。

平时也常见 `total = reading_time(3)`。静态检查工具能从函数的 `-> int` 推断出 `total` 的类型，很多局部变量就不必重复标注。

## 注解能防住错误请求吗

把“运行前读代码”和“实际执行”分开看。**静态检查**工具会分析类型注解、调用和赋值，找出可能不符合约定的地方。PyCharm 的代码检查和独立工具 mypy 都可以做这类分析。**运行时**则是 Python 真正拿到输入并执行函数体的时刻。

下面第二次调用特意传入了字符串 `"3"`。它能运行完，给出的答案却有问题。

```python
def reading_time(pages: int, minutes: int = 2) -> int:
    return pages * minutes


print(reading_time(3))
print(reading_time("3"))
```

```text
6
33
```

对整数，`3 * 2` 是乘法。对字符串，`"3" * 2` 是把文字重复两次，得到 `"33"`。`print` 打印字符串时没有显示引号，所以第二行乍看也像一个数字。

用 mypy 1.18.2 按 Python 3.12 检查这段代码，报告的关键内容如下。不同编辑器的提示措辞可能不同。

```text [静态检查消息节选]
Argument 1 to "reading_time" has incompatible type "str"; expected "int"
```

这句话说的是第一个参数传来了 `str`，定义需要 `int`。Python 默认不会按参数注解做类型转换，也不会按返回注解阻止 `"33"` 返回。来自上传文件、JSON 或接口的数据需要真正执行解析和检查。下面会先用条件判断处理几种输入，后面的[数据模型](../engineering/models)会把这些规则组织起来。

## 允许传 None 和允许省略参数

有些标题尚未填写。`str | None` 读作“字符串或者 `None`”，竖线把几种可能合在一起，这叫作**联合类型**。等号后面的默认值才决定调用时能不能省略这个参数。

<<< @/../examples/basics/b17_hints.py#optional [basics/b17_hints.py]

```text
未填写
未填写
标题=
标题=排错
```

第一次没传标题，使用默认值 `None`。第二次明确传了 `None`，进入同一条分支。第三次传的是一个长度为 0 的字符串，仍然属于 `str`，因此会和前面的“标题=”拼在一起。

| 定义里怎样写 | 能省略吗 | 注解允许明确传入 `None` 吗 |
|---|---|---|
| `title: str` | 否 | 否 |
| `title: str = "无标题"` | 能 | 否 |
| `title: str \| None` | 否 | 能 |
| `title: str \| None = None` | 能 | 能 |

旧代码中的 `Optional[str]` 与 `str | None` 含义相同。即使名字里有 Optional，省略参数仍然需要默认值。参数确实必填却没传时，解释器在[绑定参数](./arguments#binding)这一步就会报 `TypeError`。

## 从返回值读起

查找文档时，“没找到记录”和“找到一条没有标题的记录”会给用户不同的提示。先看一个简单版本，它最终总要显示一行文字，返回类型就是 `str`。

[字典](./dicts)的注解里按顺序写键和值的类型。`dict[str, str]` 表示键和值都是字符串，外面的 `| None` 表示也可能根本没找到记录。

<<< @/../examples/basics/b17_hints.py#missing [basics/b17_hints.py]

```text
未找到
缺标题
排错
```

第二次调用传入的是空字典。`doc is None` 为假，程序继续用 `get` 查询标题，发现键不存在才返回“缺标题”。如果判断写成 `if not doc`，空字典和 `None` 都会进入同一个分支。

### list、dict 和 tuple 的方括号

读类型时可以从最里面的一项往外看。下面几种写法在文档服务里都很常见。

| 类型 | 可以放什么 | 一个具体的值 |
|---|---|---|
| `list[str]` | 每一项都是字符串 | `["接口", "索引"]` |
| `dict[str, int]` | 字符串键对应整数值 | `{"接口": 2}` |
| `tuple[str, int]` | 第一项是字符串，第二项是整数 | `("接口", 2)` |
| `list[tuple[str, int]]` | 每项都是一对标题和页数 | `[("接口", 2), ("索引", 5)]` |

`list[str]` 描述一种列表类型，`["接口"]` 才是装着文字的具体列表。`titles: list[str]` 只写了注解，没有创建列表。需要马上追加元素时，通常会写 `titles: list[str] = []`。

### TypedDict，让每个键都有自己的类型

现在一篇文档同时有整数编号和字符串标题。`dict[str, int | str]` 只说明每个值可能是整数或字符串，表达不出哪个键对应哪一种类型。

标准库的 `TypedDict` 可以给这种字典结构取一个名字。下面的 `class Document(TypedDict)` 列出各个键及其值类型。默认每个键都需要出现，`NotRequired` 标记的键可以省略。数据仍然是字典，读取时用方括号或 `get`。

```python
from typing import NotRequired, TypedDict


class Document(TypedDict):
    id: int
    title: str
    source: NotRequired[str]
    tags: NotRequired[list[str]]


doc: Document = {"id": 7, "title": "排错"}
print(type(doc))
print(doc["id"] + 1)
print(doc.get("source", "手工录入"))
print(doc.get("tags", []))
```

```text
<class 'dict'>
8
手工录入
[]
```

`id` 是必填整数，所以可以直接加 1。`source` 和 `tags` 都可以缺失，读取时各自给了默认值。两个 `get` 都不会在原字典里加入新键。

| 字段声明 | `{}` 中可以省略该字段吗 | 字段存在时可以填 `None` 吗 |
|---|---|---|
| `source: str` | 否 | 否 |
| `source: str \| None` | 否 | 能 |
| `source: NotRequired[str]` | 能 | 否 |
| `source: NotRequired[str \| None]` | 能 | 能 |

这些是给静态检查工具的约定。只把一份 JSON 标成 `Document`，运行时其中的 `"7"` 仍然是字符串。用整数 `7` 去匹配它，比较结果会是 `False`。

## 逐步收窄联合类型

旧数据里的文档编号可能是 `8`、`" 007 "` 或 `None`。需要把正常编号统一成文字，同时保留开头的零。可以先把输入标成 `int | str | None`，再用条件判断把每一步可能遇到的类型缩小。这就是**类型收窄**。

`isinstance(raw, str)` 判断值是否为字符串。`text.isdecimal()` 检查它非空且全部由十进制数字组成。还有一处值得单看，Python 中 `bool` 是 `int` 的子类，`isinstance(True, int)` 也成立。这里不接受布尔值作为编号，先把它排除。

<<< @/../examples/basics/b17_hints.py#narrow [basics/b17_hints.py]

```text
缺失
007
8
非法
非法
```

| 输入 | 走过的分支 | 结果 |
|---|---|---|
| `None` | 第一个判断就返回 | 缺失 |
| `" 007 "` | 字符串去掉两端空格，保留前导零 | 007 |
| `8` | 整数转为字符串 `"8"`，再检查内容 | 8 |
| `True` | 布尔值提前返回 | 非法 |
| `"x"` | 字符串清理后仍不符合数字要求 | 非法 |

`raw is None` 的分支已经返回，后面无需再处理 `None`。到了 `raw.strip()` 所在的分支，检查器知道 `raw` 一定是字符串。两条分支结束后，`text` 都是字符串，所以可以安心调用 `isdecimal`。

### Callable，怎样描述一个判断函数

另一份数据要求编号恰好有三位，而且只能用英文键盘上的 `0` 到 `9`。清理逻辑可以复用，只把“是否合格”作为一个[函数参数](./arguments)传进去。

`Callable[[str], bool]` 从左到右表示“可调用，接收一个字符串，返回布尔值”。内层方括号列出输入类型，最后一项是返回类型。`str.isdecimal` 可以作为这样的判断函数传入，`str.isdecimal("8")` 与 `"8".isdecimal()` 结果一样。

下面的 `isascii()` 检查字符是否都在 ASCII 编码范围内。把它和数字检查放在一起，就可以排除全角数字。

```python
from collections.abc import Callable


def three_digits(text: str) -> bool:
    return (
        len(text) == 3
        and text.isascii()
        and text.isdecimal()
    )


def label(raw: str, accept: Callable[[str], bool]) -> str:
    text = raw.strip()
    if accept(text):
        return text
    return "非法"


for sample in [" 007 ", "8", "１２３", "x"]:
    print(label(sample, str.isdecimal), label(sample, three_digits))
```

```text
007 007
8 非法
１２３ 非法
非法 非法
```

每行左边是普通十进制规则，右边是三位 ASCII 规则。全角的 `"１２３"` 可以通过 `isdecimal()`，但通不过 `isascii()`。`str.lower` 同样接收字符串，却返回字符串。若把它当作判断函数，`"x"` 转小写后仍是非空字符串，在 `if` 里就会被当成真。

## 找到第一条记录，也可能没有结果

下面把前面出现的类型组合到一个查询里。它接受一批文档和一个判断条件，找到匹配的第一条就停下，没找到时返回 `None`。

- `Iterable[Document]` 说明只需要逐项遍历文档，列表和[生成器](./generators)都可以。只凭这个注解，不能假定输入一定支持下标取值。
- `Callable[[Document], bool]` 表示判断函数每次接收一条文档，返回是否匹配。
- `Document | None` 表示返回一条文档，或者没有结果。

```python
from collections.abc import Callable, Iterable
from typing import NotRequired, TypedDict


class Document(TypedDict):
    id: int
    title: str
    tags: NotRequired[list[str]]


def first_match(
    docs: Iterable[Document],
    accepts: Callable[[Document], bool],
) -> Document | None:
    for doc in docs:
        if accepts(doc):
            return doc
    return None


def is_deploy(doc: Document) -> bool:
    return doc["title"] == "部署"


rows: list[Document] = [{"id": 7, "title": "排错"}]
item = first_match(rows, is_deploy)
if item is None:
    print("无结果")
else:
    print(item["title"], item.get("tags", []))
```

```text
无结果
```

`is_deploy` 收到的标题是“排错”，所以返回 `False`。循环结束也没有找到记录，`first_match` 返回 `None`。只有 `else` 分支中的 `item` 才能按文档来读，这个判断避免了直接对 `None` 取下标。

::: details 同样的查找写成 lambda 和生成器表达式
`lambda doc: doc["id"] == 7` 表示一个没有单独取名的函数。冒号前面的 `doc` 是参数，后面的比较结果就是返回值。这里按编号 7 查询，`next(生成器, None)` 拿到第一条就停止，耗尽仍没有结果时返回 `None`。

<<< @/../examples/basics/b17_typing.py [basics/b17_typing.py]

```text
排错 手工录入
```

这次查到了编号 7，进入 `if item is not None` 分支。它没有 `source` 键，所以打印默认来源“手工录入”。同一份数据如果查编号 8，就不会进入打印分支。
:::

## 数据类可以在哪里检查字段

外部记录用字典时习惯写 `doc["title"]`。如果还要在创建对象时统一清理标题、拒绝空白、算出预览，可以用[数据类](./classes)把这些行为放在一起。

下面的 `field(default_factory=list)` 为每个没有传标签的实例单独创建列表。`field(init=False)` 表示这个字段不用调用方传入。数据类生成的 `__init__` 把输入字段存好之后，会调用我们写的 `__post_init__`。此时可以读到标题，用它计算预览。

```python
from dataclasses import dataclass, field


@dataclass
class Document:
    title: str
    tags: list[str] = field(default_factory=list)
    preview: str = field(init=False)

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("标题不能为空")
        self.preview = self.title[:2]


first = Document("  部署手册  ")
second = Document("排错")
first.tags.append("发布")
print(first.title, first.preview)
print(first.tags, second.tags)

try:
    Document("   ")
except ValueError as error:
    print(error)
```

```text
部署手册 部署
['发布'] []
标题不能为空
```

第一篇文档的预览来自清理后的标题。两次创建都省略了 `tags`，所以只给第一篇加标签不会影响第二篇。第三次输入虽然是 `str`，但清理后没有内容。拒绝它的是 `if not self.title` 这条业务规则。

这个 `preview` 只在初始化时计算一次。若之后允许修改标题，预览也需要同步更新，或者用[属性方法](./classes)在读取时重新计算。

## 想把选项限制为两个词，怎么写

`str` 能告诉人“这里传文字”，却没写清允许哪些文字。例如预览服务只约定两种显示方式，简短和详细。标准库 `typing` 中的 `Literal` 可以在方括号里列出确切取值。

```python
from typing import Literal

def label(mode: Literal["short", "full"]) -> str:
    if mode == "short":
        return "简短"
    if mode == "full":
        return "详细"
    return "无法识别"

print(label("short"))
print(label("full"))
print(label("other"))
```

```text
简短
详细
无法识别
```

最后一次是有意传错。PyCharm 可以根据注解提醒调用者，直接执行时 Python 仍然进了函数。末尾那句返回值来自我们写的分支。Java 中把参数声明成枚举，编译器会约束调用类型；这里传进去的仍是一个普通字符串。到第三篇，FastAPI 会主动读这些注解，在调用函数之前检查请求。

## 联合类型和泛型如何选

前面的 `int | str` 表示一个位置允许两种类型。假如有个函数取列表第一项，传进整数列表就应该得到整数，传进标题列表就应该得到字符串。这里还要把输入和输出的类型**关联起来**。

Python 3.12 可以在函数名后写 `[T]`，这里的 `T` 是类型参数，代表这次调用中列表元素的类型。`list[T]` 里的 `T` 和返回值 `T | None` 里的 `T` 指向同一种类型。这种写法叫**泛型**。

<<< @/../examples/basics/b17_hints.py#generic [basics/b17_hints.py]

```text
0
标题
None
```

判断的是列表有没有元素，所以 `[0, 1]` 能返回 `0`。对于 `list[int]`，静态返回类型是 `int | None`，只有调用方确认结果不为 `None` 之后，才能按整数使用它。

下一章把这个关系用到一个装着多条结果的类上，再看一个已有的客户端如何满足 [Protocol 接口](./protocols)的要求。

延伸查阅 · [Python 3.12 类型提示](https://docs.python.org/zh-cn/3.12/library/typing.html) · [TypedDict](https://docs.python.org/zh-cn/3.12/library/typing.html#typing.TypedDict) · [数据类初始化后处理](https://docs.python.org/zh-cn/3.12/library/dataclasses.html#post-init-processing)
