# 函数签名与参数传递

## 从一个标题看参数和返回值 {#title-of}

`print` 能直接显示文字。假如网页和导出文件都要先把空白标题替换成“未命名”，可以把这几行处理逻辑放进一个**函数**，给它取名 `title_of`。两处代码都能把原始标题交给它，再各自使用处理结果。

`def` 表示定义函数。`raw` 是接收输入的名字，叫作**参数**。冒号后缩进的几行是函数体，调用时才会执行。`return` 把结果交还给调用它的地方，并结束这次调用。

<<< @/../examples/basics/b08_title.py [basics/b08_title.py]

```text
部署手册
未命名
```

读第一条 `print` 时，从括号里面往外看。`title_of("  部署手册  ")` 先执行，`strip()` 去掉两端空白。`title` 有内容，`not title` 为假，跳过空标题分支，最后返回 `"部署手册"`。外面的 `print` 才把它显示出来。第二次传入三个空格，清理后得到空字符串，函数提前返回“未命名”。

::: details 同一段逻辑在 Java 里怎么写？
```java [Java 8 类中的方法]
static String titleOf(String raw) {
    String title = raw.trim();
    if (title.isEmpty()) {
        return "未命名";
    }
    return title;
}
```

两种写法对本例的普通空格结果一致。Java 的 `trim()` 和 Python 的 `strip()` 对部分 Unicode 空白的处理有差异。原来带类型说明的 `def title_of(raw: str) -> str:` 表示期望传入字符串、返回字符串。注解不会在调用前自动转换实参，详见[类型注解](./typing)。
:::

## 读懂星号和默认值

为查询函数加两个选项，分别控制返回条数和是否区分大小写。半年后回来看 `search(rows, "api", 3, False)`，最后一位很难一眼认出含义。Python 可以把这个要求写进签名。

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

## 先绑定参数，再进入函数体

用同一个签名同时区分位置、普通参数和关键字。这里把“如何清洗标题”也做成一个参数，方便在不同导入任务间切换。

```python
def normalize(title, /, transform=str.strip, *, prefix=""):
    return prefix + transform(title)


values = ("  API  ",)
options = {"prefix": "文档-"}
print(normalize(*values, **options))
print(normalize("API", transform=str.lower))
print(normalize("API", str.lower, prefix="导入-"))
```

```text
文档-API
api
导入-api
```

`/` 左侧的 `title` 仅限位置传递。中间的 `transform` 可以按位置或名字传递。`*` 后的 `prefix` 仅限关键字。调用时 `*values` 拆成位置实参，`**options` 拆成命名实参，第一行等价于 `normalize("  API  ", prefix="文档-")`。这里的单元素元组必须保留逗号。

函数也能充当值。传入 `str.lower` 时还未处理标题，执行到 `transform(title)` 才真正调用。写成 `str.lower()` 会在组装实参时就因缺少字符串而报错。这个差别在后面的回调、装饰器和依赖注入中都会出现。

| 反例 | 哪一步失败 |
|---|---|
| `normalize(title="API")` | 位置专用参数被当成关键字 |
| `normalize("API", str.lower, "草稿")` | 多给了一个位置实参 |
| `normalize("API", prefix="A", **options)` | 两处都提供了 `prefix` |

三种情况都会触发 `TypeError`，即使在 `return` 行打断点也进不去。需要覆盖默认配置时，可以先写 `merged = {**options, "prefix": "A"}`，再只展开一次。字典构造允许同名键覆盖，函数实参不能重复绑定。

::: details 自测 · 怎样把输入 "  API  " 变成 "标题-api"，还能沿用原函数？
传一个普通函数处理两个步骤，先去空格再转小写。

```python
def clean(value):
    return value.strip().lower()


print(normalize("  API  ", clean, prefix="标题-"))
```

运行结果应为 `标题-api`。调用处传 `clean`，不要提前调用它。
:::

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
