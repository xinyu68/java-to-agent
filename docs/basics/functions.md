# 函数签名与参数传递

为查询函数加两个选项，分别控制返回条数和是否区分大小写。半年后回来看 `search(rows, "api", 3, False)`，最后一位很难一眼认出含义。Python 可以把这个要求写进签名。

## 读懂星号和默认值

<<< @/../examples/basics/b08_functions.py [basics/b08_functions.py]

`*` 左侧的参数允许按位置传，右侧的参数必须写出名字。`limit=3` 表示调用方省略时使用 3。显式传入 `None` 会覆盖默认值，本例在 `limit < 1` 处会出现 `TypeError`。`casefold()` 生成便于比较的字符串，原始标题仍保留大小写。返回值是一个新列表。

`**options` 将字典展开为命名实参。不要把任意用户输入原样展开给内部函数，未知键会触发 `TypeError`，还可能开放本来不该由用户控制的选项。

## 为什么第二次调用带上了上次的标签

默认表达式在函数定义时求值一次。如果把 `[]` 放在签名里，每次省略该参数就会使用同一列表。常见的修复如下。

```python
def add_tag(tag: str, tags: list[str] | None = None) -> list[str]:
    result = [] if tags is None else tags.copy()
    result.append(tag)
    return result
```

`*args` 收集额外的位置实参，函数内部看到元组。`**kwargs` 收集额外的命名实参，内部看到字典。包装现有调用时很有用，普通业务函数尽量保留清晰签名。

## 自己动手

先尝试 `search(rows, "api", 1)`，然后增加一个仅限关键字的 `offset` 参数，从第二条命中记录起取一条。

::: details 展开参考解法与验收结果
第一次传入三个位置参数会得到 `TypeError`。添加 `offset: int = 0`，拒绝负值，将返回改为 `matches[offset:offset + limit]`。用 `offset=1, limit=1` 调用，应只得到 `['api 指南']`。注意先过滤再分页。
:::

延伸阅读 · [函数的特殊参数](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#special-parameters)
