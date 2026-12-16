# 函数签名与参数传递

为查询函数加两个选项，分别控制返回条数和是否区分大小写。半年后回来看 `search(rows, "api", 3, False)`，最后一位很难一眼认出含义。Python 可以把这个要求写进签名。

## 读懂星号和默认值

<<< @/../examples/basics/b08_functions.py [basics/b08_functions.py]

```text
['API 规范']
['api 指南']
```

第一行把 `{"limit": 1}` 展开成 `limit=1`，两个标题都能匹配，切片只保留第一个。第二行指定 `match_case=True`，大写 API 被排除，只剩小写 api。

`*` 左侧的参数允许按位置传，右侧的参数必须写出名字。`limit=3` 表示调用方省略时使用 3。显式传入 `None` 会覆盖默认值，本例在 `limit < 1` 处会出现 `TypeError`。`casefold()` 生成便于比较的字符串，原始标题仍保留大小写。返回值是一个新列表。

`**options` 将字典展开为命名实参。不要把任意用户输入原样展开给内部函数，未知键会触发 `TypeError`，还可能开放本来不该由用户控制的选项。

## 为什么第二次调用带上了上次的标签

下面这段代码里，两次调用都只传了一个标签。先猜第二行会打印几个元素。

```python
def add_tag(tag, tags=[]):
    tags.append(tag)
    return tags


print(add_tag("Java"))
print(add_tag("Python"))
```

```text
['Java']
['Java', 'Python']
```

| 时刻 | 默认列表的内容 |
|---|---|
| 执行 `def`，计算默认值 | `[]` |
| 第一次进入函数 | `[]` |
| 第一次追加并返回 | `["Java"]` |
| 第二次进入函数 | `["Java"]` |
| 第二次追加并返回 | `["Java", "Python"]` |

默认表达式在定义函数时求值一次。多次省略 `tags` 就取到同一个列表。它的共享效果类似 Java 中多个调用修改同一份静态集合。若这两次调用来自不同用户，第二个用户就会看见第一个人的标签。

让每次调用在函数体内创建自己的列表。下面还对传入的列表做了浅拷贝，保证调用者原有的数据不变。

```python
def add_tag(tag: str, tags: list[str] | None = None) -> list[str]:
    result = [] if tags is None else tags.copy()
    result.append(tag)
    return result


print(add_tag("Java"))
print(add_tag("Python"))
```

```text
['Java']
['Python']
```

`None` 表示调用者没有提供列表，显式传入的空列表也属于有效输入。用 `is None` 能保留这两种情况的区别。当没有传值时才需要新建集合的规则同样适用于字典。

`*args` 收集额外的位置实参，函数内部看到元组。`**kwargs` 收集额外的命名实参，内部看到字典。包装现有调用时很有用，普通业务函数尽量保留清晰签名。

::: details 自测 · tags=[] 会让所有参数都共享吗？显式传入 [] 又会怎样？
共享的是省略参数时复用的默认值。每次执行 `add_tag("A", [])` 时，调用方都会新建一个列表。如果两次都传同一个变量，原版函数仍会修改它，修复版会先复制。
:::

## 自己动手

在 PyCharm 新文件里分别运行两版 `add_tag`。然后切到 `basics/b08_functions.py`，用查询函数练习传参。

先尝试 `search(rows, "api", 1)`，然后增加一个仅限关键字的 `offset` 参数，从第二条命中记录起取一条。

::: details 展开参考解法与验收结果
第一次传入三个位置参数会得到 `TypeError`。添加 `offset: int = 0`，拒绝负值，将返回改为 `matches[offset:offset + limit]`。用 `offset=1, limit=1` 调用，应只得到 `['api 指南']`。注意先过滤再分页。
:::

延伸阅读 · [函数的特殊参数](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html#special-parameters)
