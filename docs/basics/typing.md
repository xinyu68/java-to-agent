# 类型注解与静态检查

一个函数返回“找到的文档或者没找到”。只写 `dict` 会让调用方猜键名。给结构命名，PyCharm 就能在使用处提示哪些字段可以读取。

## 把类型提示翻译成调用约定

```python
def title_of(doc: dict[str, str] | None) -> str:
    if doc is None:
        return "未找到"
    return doc.get("title", "缺标题")


print(title_of(None))
print(title_of({}))
print(title_of({"title": "排错"}))
```

```text
未找到
缺标题
排错
```

`|` 表示允许多个类型。`None` 代表连记录也没找到，空字典代表确实传来了一条记录，只是没有标题。写成 `if not doc` 就会把前两种情况合并。

真实文档还有整数编号。`dict[str, str]` 表达不了“id 一定是整数、title 一定是字符串”，这时可以用下面的 `TypedDict`。

## 从返回值读起

<<< @/../examples/basics/b17_typing.py [basics/b17_typing.py]

```text
排错 手工录入
```

`lambda` 在这里充当筛选条件。生成器遇到编号 7 就交出这条字典，`next` 拿到它后停止。字典没有 `source` 键，`get` 因而使用“手工录入”。把目标编号改为 8，`next(..., None)` 返回 `None`，整个打印分支都被跳过。

`TypedDict` 描述字典里有哪些键和对应值。`NotRequired[str]` 表示该键可以缺失，和一个必须存在、值允许为 `None` 的键不同。`Document | None` 迫使调用方考虑没找到的分支。写完 `if item is not None` 后，IDE 可以把类型缩窄为 `Document`。

- `list[Document]` 表示具体的可变列表。只遍历时可以像示例接受 `Iterable[Document]`，它还允许传入生成器。
- `Callable[[Document], bool]` 说明调用方必须提供接收一篇文档并返回布尔值的函数。
- `-> None` 代表调用方不用接收有意义的返回值。

## 注解能防住错误请求吗

把 `"id": 7` 改为 `"id": "7"`，留意 PyCharm 的检查提示。再运行，它仍然可能正常执行，字符串与整数的比较却悄悄失败。Python 默认不会在函数入口执行 Java 编译器式的强制检查。对未经验证的 JSON，要在运行时解析并检查，见[工程化篇的数据模型](../engineering/models)。

## 逐步收窄联合类型

假设旧系统导出的编号可能是整数、带空格的字符串或缺失值。筛选函数要接收清理后的文本编号。让函数签名标出这两段的边界。

```python
from collections.abc import Callable


def label(raw: int | str | None, accept: Callable[[str], bool]) -> str:
    if raw is None:
        return "缺失"
    if isinstance(raw, bool):
        return "非法"
    if isinstance(raw, str):
        text = raw.strip()
    else:
        text = str(raw)
    return text if accept(text) else "非法"


for value in [None, " 007 ", 8, True, "x"]:
    print(label(value, str.isdecimal))
```

```text
缺失
007
8
非法
非法
```

`raw is None` 分支提前返回，后续只需处理整数和字符串。Python 中 `bool` 是 `int` 的子类，这里单独拒绝。`isinstance(raw, str)` 成立时可以调用 `strip`，另一条路径转换整数。两条路径汇合时 `text` 都是字符串。静态检查器沿控制流不断缩小可能类型的过程叫类型收窄。

`Callable[[str], bool]` 内层列表是参数类型，最后一项是返回类型。传 `str.isdecimal` 时交给函数的是一个判定规则。换成 `str.lower` 时返回值成了字符串，非空字符串会当作真，`"x"` 反而可能通过。注解可帮助发现这种错误。

## 联合类型和泛型如何选

```python
def first[T](items: list[T]) -> T | None:
    return items[0] if items else None


print(first([0, 1]), first(["标题"]), first([]))
```

```text
0 标题 None
```

`int | str` 表示同一个位置可以出现多种类型。`T` 把输入元素类型与输出关联起来。传 `list[int]` 后，静态返回类型缩小到 `int | None`。判断结果是否缺失时仍需用 `is None`，因为整数零可以是有效值。下一章把这个思路用于[客户端协议和泛型批次](./protocols)。

::: details 自测 · 如何让 label 只接受三位 ASCII 编号？
传入 `lambda s: len(s) == 3 and s.isascii() and s.isdecimal()`。原示例中的 `" 007 "` 返回 `007`，整数 8 变成“非法”。`isdecimal` 本身也接受全角十进制数字，需要限制字母表时再加 `isascii`。
:::

::: details 自测 · 给函数参数标注 str | None，调用时一定能省略它吗？
不能。`value: str | None` 允许显式传入 `None`，但调用仍需给值。写成 `value: str | None = None` 才能省略。这一区分在请求校验中同样重要。
:::

## 自己动手

在 `basics/b17_typing.py` 中先删除可选的 `source` 字段声明，再改一下筛选条件。对比 PyCharm 给出的静态提示和程序运行结果。

按标题“部署”查找，并让函数调用方在未命中时显示“无结果”。增加可缺失的 `tags` 键。

::: details 展开参考解法与验收结果
新增 `tags: NotRequired[list[str]]`。选择条件换为 `lambda doc: doc["title"] == "部署"`。在外层 `if` 对齐的 `else` 中打印“无结果”。先判断再访问字段，避免对 `None` 取下标。
:::

延伸阅读 · [typing 类型注解](https://docs.python.org/zh-cn/3.12/library/typing.html)
