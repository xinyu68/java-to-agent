# 类、实例与数据类

文档有编号、标题和标签。用普通字典表示时，拼错 `title` 往往要到执行路径命中才发现。把文档建模为数据类，可以让 IDE 展示字段、补全构造参数，并给领域行为一个明确位置。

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

<<< @/../examples/basics/b10_classes.py [basics/b10_classes.py]

```text
检索系统 True False
```

`Document.from_line` 先把标题清成“检索系统设计”，再由 `cls(...)` 创建实例。`preview()` 默认取前四个字。`doc.tags.append("AI")` 只改动第一篇的列表，所以读取 `doc.tagged` 得到真，读取 `other.tagged` 得到假。

这里有一个调用细节。`doc.preview()` 是方法调用，`doc.tagged` 是属性访问。`@property` 会在读取时运行函数，将计算值直接交给你。

`@dataclass` 根据带注解的字段生成 `__init__`、展示字符串和相等比较等方法。普通类要自己在 `def __init__(self, title):` 内写 `self.title = title`。调用 `doc.preview` 时，解释器把当前实例作为第一个参数传入，方法体里用 `self` 取它。

## 三个方法入口

| 写法 | 隐式接收 | 这个例子中的用途 |
|---|---|---|
| 普通实例方法 | `self` | 根据当前对象生成摘要 |
| `@property` | `self` | 以属性形式读取计算结果，调用处无括号 |
| `@classmethod` | `cls` | 按输入行创建对象，子类调用时保留实际类型 |

`field(default_factory=list)` 会为每个实例调用一次 `list()`。普通类的类属性若使用共享列表，修改时会影响所有实例。这里的 dataclass 如果直接用 `[]` 作为字段默认值，会在类定义时报 `ValueError`。这里的类型注解提供编辑器提示。工程化篇会用 Pydantic 在运行时校验来自用户的 JSON。

## 扩展一种导出格式

现在要给文档增加两种展示形式。普通 Markdown 标题显示 `# 索引`，草稿显示 `[草稿] # 索引`。标题解析和显示入口应当复用，各种格式只约定一个 `render`。

<<< @/../examples/basics/b10_exporters.py [basics/b10_exporters.py]

```text
Draft False
[草稿] # 索引
['Draft', 'DraftMixin', 'Markdown', 'Exporter', 'ABC', 'object']
```

1. `Exporter` 继承 `ABC`。带 `@abstractmethod` 的 `render` 声明子类必须补齐的操作。直接构造 `Exporter("索引")` 会抛 `TypeError`。`Markdown` 提供了具体实现，可以正常实例化。抽象机制检查是否仍有抽象方法，签名是否兼容还要配合类型检查与测试。
2. `Draft.from_line` 找到继承来的类方法，`cls` 是实际调用它的 `Draft`。`cls.clean(raw)` 先得到“索引”。`@staticmethod` 既不接收实例也不接收类，适合这里仅依赖入参的转换。`cls(...)` 创建草稿对象，继承的 `__init__` 保存标题。若写死 `Markdown(...)`，调用者始终得到普通标题。
3. `draft.empty` 每次访问都会按当前标题计算。属性没有定义 setter，直接给 `draft.empty` 赋值会触发 `AttributeError`。`print(draft)` 则调用 `__str__` 获取可读文本。这种两侧带双下划线的特殊方法也常叫魔术方法，需要按协议返回指定类型，`__str__` 返回整数会报错。

## 按 MRO 跟踪一次 super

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

[抽象基类](https://docs.python.org/zh-cn/3.12/library/abc.html) · [多重继承与方法解析顺序](https://docs.python.org/zh-cn/3.12/tutorial/classes.html#multiple-inheritance)

::: details 自测 · 如果写成 doc.tagged()，会返回 False 吗？
这会抛出 `TypeError`。访问 `doc.tagged` 已经算出一个布尔值，再加括号相当于试图调用 `True()` 或 `False()`。
:::

## 自己动手

运行 `basics/b10_classes.py`，在追加标签前后各查看一次 `doc.tagged`。再用 `doc.tags is other.tags` 验证两个实例的列表是否独立。

添加实例方法 `add_tag`，空标签丢弃，同一标签只保留一次。

::: details 展开参考解法与验收结果
```python
def add_tag(self, value: str) -> None:
    tag = value.strip()
    if tag and tag not in self.tags:
        self.tags.append(tag)
```

把它缩进到类里。对 `doc` 连续传入 `" AI "` 和 `""`，结果仍为 `["AI"]`，`other.tags` 应为空。
:::

延伸阅读 · [数据类](https://docs.python.org/zh-cn/3.12/library/dataclasses.html)
