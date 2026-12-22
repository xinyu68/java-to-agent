# 类、实例与数据类

给第一篇文档加上标签，第二篇文档也出现了同一标签。明明创建了两个对象，问题出在哪里？本章先解决这个问题。完成标签练习就能继续[异常处理](./errors)。页末的多继承实验适合需要读框架源码时再看。

## 先手写一个普通类

```python
class Note:
    def __init__(self, title: str):
        self.title = title.strip()

    def preview(self, size: int = 2) -> str:
        return self.title[:size]


note = Note("  检索系统设计  ")
print(note.title)
print(note.preview(), Note.preview(note, 2))
```

1. 执行 `class` 语句时创建类。执行 `Note(...)` 时创建实例，然后调用 `__init__` 初始化它。这里没有 `new`，`__init__` 也无需返回对象。
2. `title` 是本次初始化的局部参数，`self.title` 是实例之后还能读取的属性。只写 `title = title.strip()` 会让下一行访问 `note.title` 失败。
3. `self` 的作用类似 Java 的 `this`。定义方法时显式写出它，调用绑定到实例的方法时 Python 自动传入。最后两个调用都返回“检索”。

当字段增加到十几个，逐个编写初始化、打印调试和比较方法就会很重复。下面保留业务方法，把这些常规工作交给 `dataclass`。

## 用数据类创建文档

在 PyCharm 新建 `notes.py`，写下这段最小实现。**先预测两项比较结果**，再右键运行。

```python
from dataclasses import dataclass, field


@dataclass
class Document:
    title: str
    tags: list[str] = field(default_factory=list)


a = Document("指南")
b = Document("指南")
print(a == b, a.tags is b.tags)
a.tags.append("A")
print(a, b)
```

```text
True False
Document(title='指南', tags=['A']) Document(title='指南', tags=[])
```

`@dataclass` 会根据字段生成初始化、展示和相等比较等方法。默认的 `==` 比较同类对象保存的字段值。两个空列表的内容相等，`is` 却能看出它们各自独立。想象一个 Java 构造器，每次执行都会创建新的 `ArrayList`。

`default_factory=list` 把创建列表的动作留给初始化过程。省略 `tags` 时，每次构造都会调用一次 `list()`。如果直接写 `tags: list[str] = []`，Python 3.12 的数据类会在定义时拒绝这个可变默认值，报 `ValueError`。普通类若只写类属性 `tags = []`，两个实例就可能改到同一个列表。

::: details 故意让两个实例共享列表，会发生什么？
在刚才的 `Document` 定义后单独运行这段。

```python
shared = []
first = Document("甲", shared)
second = Document("乙", shared)
first.tags.append("A")
print(second.tags, first.tags is second.tags)
```

输出 `['A'] True`。调用方传了现成的列表，构造器就不再调用工厂。调试这种问题时先确认构造参数来自哪里。如果想各自保存一份，可以分别传入 `shared.copy()`，这里标签都是字符串。
:::

## 自己动手

给刚写好的 `Document` 添加实例方法 `add_tag(self, value)`。要求先清除首尾空白，再丢弃空标签和重复标签。在同一个文件底部用两篇文档做验收，先给第一篇依次传入 `" A "`、`"A"`、`"  "`，第二篇保持不动。希望看到 `['A']` 和 `[]`。

::: details 展开完整示例与调试过程
完整示例还加了从一行标题创建文档、生成摘要、查看是否有标签三个入口。可以先只对照 `add_tag`。

<<< @/../examples/basics/b10_classes.py [basics/b10_classes.py]

```text
检索系统 True False
['A'] [] False
```

在 `if tag and tag not in self.tags:` 和 `self.tags.append(tag)` 两行各打一个断点。右键 **Debug**。前者会停三次，后者只停一次。

| 原始参数 | 去空白后 | 进入判断时的标签 | 结果 |
|---|---|---|---|
| `" A "` | `"A"` | `[]` | 写入一次 |
| `"A"` | `"A"` | `["A"]` | 已存在 |
| `"  "` | `""` | `["A"]` | 空串，短路跳过后面的比较 |

如果先去重后清理，`"A"` 和 `" A "` 就有可能各写一次。把前两个调用交换顺序，结果也应相同。
:::

## 三个方法入口

在 `basics/b10_classes.py` 里，`Document.from_line("# 检索系统设计")` 先清理标题，再让 `cls(...)` 创建实例。这里假设输入已经合法。类型注解能让 IDE 提示字段，外部数据的运行时校验留给[工程化篇](../engineering/models)。

观察 `doc.preview()` 和 `doc.tagged`。前者调用方法，默认取前四个字。后者访问属性，Python 在读取时执行 `return bool(self.tags)`，所以第一次加标签前后分别得到 `False`、`True`。

| 写法 | 隐式接收 | 这个例子中的用途 |
|---|---|---|
| 普通实例方法 | `self` | 根据当前对象生成摘要 |
| `@property` | `self` | 以属性形式读取计算结果，调用处无括号 |
| `@classmethod` | `cls` | 按输入行创建对象，子类调用时保留实际类型 |

::: details 自测 · 如果写成 doc.tagged()，会返回 False 吗？
这会抛出 `TypeError`。访问 `doc.tagged` 已经算出一个布尔值，再加括号相当于试图调用 `True()` 或 `False()`。
:::

## 选修 · 扩展一种导出格式

另开 `basics/b10_exporters.py`，它可以独立运行。这次要给文档增加两种展示形式。普通 Markdown 标题显示 `# 索引`，草稿显示 `[草稿] # 索引`。标题解析和显示入口应当复用，各种格式只约定一个 `render`。

<<< @/../examples/basics/b10_exporters.py [basics/b10_exporters.py]

```text
Draft False
[草稿] # 索引
['Draft', 'DraftMixin', 'Markdown', 'Exporter', 'ABC', 'object']
```

1. `Exporter` 继承 `ABC`。带 `@abstractmethod` 的 `render` 声明子类必须补齐的操作。直接构造 `Exporter("索引")` 会抛 `TypeError`。`Markdown` 提供了具体实现，可以正常实例化。抽象机制检查是否仍有抽象方法，签名是否兼容还要配合类型检查与测试。
2. `Draft.from_line` 找到继承来的类方法，`cls` 是实际调用它的 `Draft`。`cls.clean(raw)` 先得到“索引”。`@staticmethod` 既不接收实例也不接收类，适合这里仅依赖入参的转换。`cls(...)` 创建草稿对象，继承的 `__init__` 保存标题。若写死 `Markdown(...)`，调用者始终得到普通标题。
3. `draft.empty` 每次访问都会按当前标题计算。属性没有定义 setter，直接给 `draft.empty` 赋值会触发 `AttributeError`。`print(draft)` 则调用 `__str__` 获取可读文本。这种两侧带双下划线的特殊方法也常叫魔术方法，需要按协议返回指定类型，`__str__` 返回整数会报错。

### 按 MRO 跟踪一次 super

`DraftMixin` 是给其他类附加草稿前缀的小类，依赖后面还有一个能渲染标题的实现。第三行展示方法解析顺序（MRO），可以沿这条顺序定位 `self.render()`。

| 本次查找 | 命中与返回 |
|---|---|
| 从实际类型 `Draft` 开始查找 `render` | `DraftMixin.render` |
| 执行其中的 `super().render()` | 从当前类之后继续查找，命中 `Markdown.render` |
| 内层结果返回 | 外层在 `# 索引` 前拼上 `[草稿] ` |

`super()` 按当前对象的 MRO 继续向后找。这里 `DraftMixin` 的定义中从未提过 `Markdown`，直接实例化 `DraftMixin` 再调用 `render` 也会因为缺少下一个实现而失败。多继承中的协作方法需要采用兼容的签名，调用顺序复杂时，可以改为把负责渲染的对象作为参数传入。

::: details 自测 · 在 PyCharm 将基类顺序换成 Draft(Markdown, DraftMixin)，还能显示草稿前缀吗？
不会。`Markdown.render` 先被找到，返回标题时也没有继续调用 `super`，因此第二行只显示 `# 索引`。还可以删除 `Markdown.render` 并将类体替换为 `pass`，直接执行 `Markdown("索引")`，此时应看到抽象类无法实例化的提示。
:::

### 只改草稿，不影响普通导出

把 `Draft` 的前缀改成 `[待审] `，保留通用的 `DraftMixin` 和 `Markdown`。在 `DraftMixin.render` 和 `Markdown.render` 各设一个断点。预测两个导出对象会分别经过哪些断点。

::: details 展开选修验收
将 `Draft` 原有的 `pass` 替换为类属性，再分别导出。

```python
class Draft(DraftMixin, Markdown):
    prefix = "[待审] "


print(Draft.from_line(" 索引 "))
print(Markdown.from_line(" 索引 "))
```

第一行输出 `[待审] # 索引`。虽然 `render` 的代码在 `DraftMixin` 里，`self` 仍然是 `Draft` 实例，所以 `self.prefix` 取到子类提供的值。第二行只经过 `Markdown.render`，输出 `# 索引`。
:::

如果已有两个无关的类都实现了 `render`，只想让调用方知道它们有这个方法，可对照后面的 [Protocol](./protocols)。

延伸阅读 · [数据类](https://docs.python.org/zh-cn/3.12/library/dataclasses.html) · [抽象基类](https://docs.python.org/zh-cn/3.12/library/abc.html) · [多重继承与方法解析顺序](https://docs.python.org/zh-cn/3.12/tutorial/classes.html#multiple-inheritance)
