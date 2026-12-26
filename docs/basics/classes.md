# 类、实例与数据类

有两篇笔记，一篇叫“接口”，一篇叫“部署”。两篇都能生成预览，却各自有标题和标签。写一份预览代码，怎么让它知道这次要读哪篇笔记？

先从两篇笔记各自保存标题讲起。每段代码都能独立运行。同名的类在不同例子里会写出完整定义，阅读时只需要看当前这一段。

## 先手写一个普通类

[字典](./dicts)可以用 `note["title"]` 保存和读取标题。如果还想把生成预览、添加标签的操作和数据放在一起，可以定义一个**类**。这里给这种笔记取名 `Note`。用这个类创建出来的一篇具体笔记，叫作它的**实例**。

- `class Note:` 开始定义类，下面缩进的部分属于这个类。`pass` 是占位语句，执行到它时什么都不做。
- `Note()` 创建一个实例。Python 直接在类名后面写括号，省去了 Java 里的 `new`。
- `first.title` 读作“第一篇笔记的标题”。点号后面的 `title` 是**属性**。在这个普通类里，第一次给实例的属性赋值时就能创建它。

<<< @/../examples/basics/b10_instances.py#create [basics/b10_instances.py]

```text
接口
部署
False
```

两次 `Note()` 创建了两个对象。`first.title` 和 `second.title` 虽然都叫 `title`，却存在不同的对象上。最后一行用 `is` 判断两个名字是否指向同一个对象，结果是 `False`。

这里有个不方便的地方。如果只写了 `first = Note()` 就马上读 `first.title`，Python 会报告 `AttributeError`，意思是找不到这个属性。能不能创建笔记时直接把标题交给它？

## 在 `__init__` 里给每篇笔记保存标题

在类里面用 [def](./functions) 定义函数，就能为实例提供方法。`__init__` 是一个有特殊用途的方法，前后各有两个下划线。创建笔记时，Python 会自动调用它来初始化刚创建的实例。

`def __init__(self, title):` 里有两个参数。`self` 代表当前的实例，作用类似 Java 里的 `this`。`title` 接收调用者提供的标题。调用 `Note("部署")` 时，Python 会把新实例传给 `self`，所以括号里只写标题。

<<< @/../examples/basics/b10_instances.py#init [basics/b10_instances.py]

```text
'  接口  '
'接口'
部署
```

写在类里的 `def` 缩进一层，方法里的赋值再缩进一层。回到行首的 `raw = ...` 已经在类外面了。`repr` 把引号显示出来，方便看清两侧的空格。

读 `self.title = title.strip()` 时，先看等号右边，再看左边。

| 执行到哪里 | 第一篇笔记 | 第二篇笔记 |
|---|---|---|
| 参数 `title` 收到的文字 | `"  接口  "` | `"部署"` |
| `title.strip()` 的结果 | `"接口"` | `"部署"` |
| `self.title` 把结果保存到哪里 | `first.title` | `second.title` |

`title` 是这次调用中的局部名字，`self.title` 是留在实例上的属性。只写 `title = title.strip()` 会让局部名字指向清理后的文字，实例上仍然没有标题。这里不需要在 `__init__` 末尾写 `return self`，`Note(...)` 自己就会把初始化好的实例交给调用者。

## 调用 preview 时，self 从哪里来

笔记有了标题，就能把生成预览的操作写成方法。`size=2` 表示省略长度时默认取两个字符。`self.title[:size]` 先找到这篇笔记的标题，再用[切片](./strings)取出开头的一段。

<<< @/../examples/basics/b10_instances.py#preview [basics/b10_instances.py]

```text
检索
检索系统
检索系统
检索系统设计
```

| 调用 | `self` 由谁提供 | `size` |
|---|---|---|
| `note.preview()` | 点号前面的 `note` 自动传入 | 默认值 2 |
| `note.preview(4)` | 点号前面的 `note` 自动传入 | 4 |
| `Note.preview(note, 4)` | 通过类找到函数，显式传入 `note` | 4 |

第二行和第三行做的事相同。平时常用第二种。第三种写法让我们直接看到了平时由 Python 传入的第一个参数。最后一行标题仍然完整，因为切片结果只是被返回给了调用者。

## 为什么只给第一篇加标签，第二篇也有了

接下来用 `Document` 表示带标签的文档。标签有好几个，用[列表](./lists)保存。这里的 `tags = []` 直接写在类的缩进里，它创建的是**类属性**。定义类时，这行赋值只执行一次。

<<< @/../examples/basics/b10_instances.py#shared [basics/b10_instances.py]

```text
False
True
['A']
```

第一行说明两个文档是不同的实例。第二行却说明它们找到了同一个列表。原因可以沿着 `first.tags.append("A")` 读出来。

1. `first` 自己没有 `tags`，于是找到了类上的 `Document.tags`。
2. `append` 直接向这个列表里加入 `"A"`。
3. `second` 自己也没有 `tags`，读到的正是刚刚改过的那一个列表。

### 每个实例各有一份标签

把 `self.tags = []` 放在 `__init__` 里，每创建一篇文档都会新建一个列表。添加标签时还可以把清理和去重放进同一个实例方法 `add_tag`。

<<< @/../examples/basics/b10_instances.py#tags [basics/b10_instances.py]

```text
['A']
[]
False
```

三次调用的 `self` 都是 `first`。`if tag and tag not in self.tags` 从左往右判断，先看清理后的文字有没有内容，再看列表里是否还没有这个标签。

| 传入的 `value` | 清理后的 `tag` | 这次调用的结果 |
|---|---|---|
| `" A "` | `"A"` | 第一次出现，加入列表 |
| `"A"` | `"A"` | 已经存在，跳过 |
| `"  "` | `""` | 空字符串，第一个条件就没通过 |

先清理再比较，`" A "` 和 `"A"` 才能被当成同一个标签。`second` 有自己的空列表，整个过程没有向它添加任何内容。

## 用数据类创建文档

如果一个类的主要用途是保存几项数据，逐个把参数赋给 `self` 会很重复。Python 标准库提供了**数据类**，可以根据字段生成初始化、展示和比较的方法。

下面先保留标题一个字段。代码有两处新写法。

- `title: str` 是**类型注解**。冒号左边是字段名，右边说明期望的类型，这里是字符串。只写这个注解没有指定默认值，创建下面的文档时要提供标题。
- `@dataclass` 写在类定义正上方。以 `@` 开头的这种写法叫**装饰器**。这里可以读作“类定义好后，交给 `dataclass` 处理”。它会找到带注解的字段，为这个类补上常用方法。

```python
from dataclasses import dataclass


@dataclass
class Document:
    title: str


first = Document("指南")
second = Document("指南")
print(first.title)
print(first)
print(first == second)
print(first is second)
```

```text
指南
Document(title='指南')
True
False
```

代码里没有手写 `__init__`，却能把 `"指南"` 传进去。打印整个实例时也能看见类名、字段名和字段值。这里数据类默认的 `==` 会比较同一个类的两个实例所保存的字段值。两个标题相同，所以相等。它们是分两次创建的，所以 `is` 为假。

注解帮助读者和编辑器理解字段。`dataclass` 本身不会根据 `str` 自动清洗标题、转换类型或校验外部输入。需要验证上传数据时，后面会用到[数据模型](../engineering/models)。

### default_factory 为什么写 list，不写 list()

在标题后面加一个标签字段。`list[str]` 读作“元素是字符串的列表”。`field` 用来描述这个字段的特殊规则。`default_factory` 指定在缺少这一项时，调用谁来产生默认值。

`list()` 表示**现在调用**，立即得到空列表。只写 `list` 则把创建列表的操作交给数据类，等到某一篇文档需要默认标签时再调用。

```python
from dataclasses import dataclass, field


@dataclass
class Document:
    title: str
    tags: list[str] = field(default_factory=list)


a = Document("指南")
b = Document("指南")
print(a == b)
print(a.tags is b.tags)
a.tags.append("A")
print(a.tags, b.tags)
print(a == b)
```

```text
True
False
['A'] []
False
```

`a` 和 `b` 都没有传入标签，创建它们时各调用了一次 `list()`。两个空列表内容相等，身份不同。加入一个标签后，两篇文档的字段值也不同了。

Python 3.12 在定义数据类时就会拒绝 `tags: list[str] = []`，报告 `ValueError`。这种写法把现成的可变列表当成了默认值。`field(default_factory=list)` 给每个需要默认值的实例单独创建列表。

::: details 都写了 default_factory，什么情况下还会共享？
调用方也可以明确提供第二个参数。下面两次都传入了同一个 `shared`，因此不需要生成默认值。第三次提供的是列表的一个副本。

```python
from dataclasses import dataclass, field


@dataclass
class Document:
    title: str
    tags: list[str] = field(default_factory=list)


shared = []
first = Document("甲", shared)
second = Document("乙", shared)
third = Document("丙", shared.copy())
first.tags.append("A")
print(second.tags)
print(first.tags is second.tags)
print(third.tags)
```

```text
['A']
True
[]
```

这个例子里的标签都是字符串，`copy()` 复制外层列表就足够了。列表里还有其他可变容器时，内层仍有可能共享，详见[可变对象与拷贝](./copies)。
:::

## 三个方法入口

已经见过的 `note.preview()` 属于实例方法，调用时需要一篇现成的笔记。下面再看另外两种常见写法。

### property，读取时计算一个值

`@property` 把方法变成可以用属性形式读取的值。每次读 `doc.tagged`，Python 都会调用下面的函数。`bool(self.tags)` 把列表转换成布尔值，空列表得到 `False`，有标签后得到 `True`。

<<< @/../examples/basics/b10_instances.py#property [basics/b10_instances.py]

```text
False
True
```

这里只有列表需要保存。是否有标签可以随时从列表算出来，添加标签后也不用再维护一个开关。写成 `doc.tagged()` 会报 `TypeError`，因为 `doc.tagged` 已经得到了布尔值，再加括号相当于把布尔值当函数调用。

### classmethod，从一行文字创建对象

手里只有一行 `"# 接口"`，还没有笔记实例时，可以直接从类开始。`@classmethod` 表示下面是**类方法**。调用 `Note.from_line(...)` 时，Python 把类 `Note` 传给第一个参数，按惯例写成 `cls`。

<<< @/../examples/basics/b10_instances.py#factory [basics/b10_instances.py]

```text
接口
```

`cls(text.strip())` 在这次调用里就是 `Note("接口")`。这段代码假定输入合法，`removeprefix` 只负责移除已有的前缀。缺少标记时该不该接受，取决于[文档解析规则](./collections#rule)。

| 写法 | 调用时自动传入 | 得到什么 |
|---|---|---|
| `note.preview()` | 当前实例 `self` | 一段标题 |
| `doc.tagged` | 当前实例 `self` | 读取时算出的布尔值 |
| `Note.from_line("# 接口")` | 当前类 `cls` | 一篇新笔记 |

::: details 完整示例 · 把这些写法放进同一个 Document
配套工程的 `basics/b10_classes.py` 把前面的清理、去重、预览和创建方式合在一起。方法里的注解也可以按字段注解的思路读。

- `size: int = 4` 表示长度期望是整数，省略时使用 4。
- 右括号后的 `-> str` 和 `-> bool` 表示期望返回字符串或布尔值。`-> None` 说明方法只做修改，没有其他结果要返回。
- `-> "Document"` 表示会返回文档。这个例子在 Python 3.12 里定义方法时，外层类还没有定义完，给名字加引号可以稍后再解析这个类型。
- `if __name__ == "__main__":` 是前面介绍过的[模块入口](./modules)，直接运行文件时会执行下面的示例。

<<< @/../examples/basics/b10_classes.py [basics/b10_classes.py]

```text
检索系统 True False
['A'] [] False
```

第一行里的预览只取标题前四个字。第一篇有标签，第二篇没有。第二行还显示，两篇文档的标签列表各自独立。
:::

数据类也是类，能像普通类一样定义方法。关于类型检查和装饰器如何工作，后面会分别讲[类型注解](./typing)和[装饰器](./decorators)。接下来读[异常处理与定位](./errors)只需要理解普通类、实例和方法。下面的继承示例可按需查阅。

## 选修 · 扩展一种导出格式

普通标题显示 `# 索引`，草稿需要在前面多加 `[草稿]`。`class Draft(Markdown):` 表示 `Draft` 继承 `Markdown`。前者叫子类，后者叫父类。子类可以沿用父类的方法，也可以写一个同名方法改变行为，这叫重写。

在下面的 `Draft.render` 里，`super().render()` 会继续找到 `Markdown.render`，复用它已经写好的标题格式。

<<< @/../examples/basics/b10_instances.py#inherit [basics/b10_instances.py]

```text
# 索引
[草稿] # 索引
```

`Draft` 没有自己写 `__init__`，所以 `Draft("索引")` 也沿用 `Markdown` 的初始化方法。展示时先算出 `"# 索引"`，再拼上前缀。

### 按 MRO 跟踪一次 super

::: details 一个类有两个父类时，怎样判断调用顺序？
有些框架把“补一个前缀”单独写在一个小类里。这种给其他类补充特定行为的小类常称为 `Mixin`。`class Draft(DraftMixin, Markdown):` 同时继承两个类，这叫多重继承。

Python 按**方法解析顺序**（Method Resolution Order，简称 MRO）查找方法。`Draft.__mro__` 是一个按该顺序排列的类的元组，每个类的 `__name__` 是它的名字。最后的 `object` 是 Python 类继承体系的根。

下面把草稿前缀单独设为“待审”。`Reversed` 把两个父类的顺序反过来，其他方法原样继承。

<<< @/../examples/basics/b10_instances.py#order [basics/b10_instances.py]

```text
[待审] # 索引
# 索引
# 索引
Draft
DraftMixin
Markdown
object
```

| 查找过程 | 结果 |
|---|---|
| 调用 `Draft("索引").render()` | `Draft` 没有定义 `render`，先找到 `DraftMixin.render` |
| 在这个方法里读取 `self.prefix` | `self` 仍是草稿实例，先读到 `Draft` 自己的 `"[待审] "` |
| 执行 `super().render()` | 沿着本次实例的 MRO，从 `DraftMixin` 后面继续，找到 `Markdown.render` |
| 普通 `Markdown` 或 `Reversed` 调用 `render` | 先找到 `Markdown.render`，这个实现直接返回，标题没有前缀 |

`DraftMixin` 的定义里没有写 `Markdown`，照样能在组合后调用它。单独创建 `DraftMixin` 并调用 `render` 时，后面却找不到提供 `render` 的类。这也是阅读多重继承代码时要看实际对象的 MRO 的原因。
:::

<a id="只改草稿-不影响普通导出"></a>

::: details 配套导出器里的抽象类、静态方法和对象打印
配套工程的 `basics/b10_exporters.py` 在前面例子的基础上还规定了一条约定，每种导出格式都要实现 `render`。它用标准库 `abc` 的 `ABC` 定义抽象基类，用 `@abstractmethod` 标记需要子类实现的方法。下面是只保留这条约定的完整程序。

这里还用到一个特殊方法 `__str__`，它负责把对象转换成人类可读的文字，必须返回字符串。`print` 打印这里的对象时会用到它。

```python
from abc import ABC, abstractmethod


class Exporter(ABC):
    @abstractmethod
    def render(self):
        pass

    def __str__(self):
        return self.render()


class Markdown(Exporter):
    def render(self):
        return "# 索引"


print(Markdown())
```

```text
# 索引
```

`Markdown` 补齐了抽象方法，可以创建实例。直接创建 `Exporter()` 会报 `TypeError`，因为还缺少 `render` 的具体实现。抽象类能检查方法有没有实现，但参数和返回值是否符合约定仍需另外检查。

工程里的版本允许传入不同标题。`Draft.from_line(" 索引 ")` 中的 `cls` 是实际调用的 `Draft`，继承的类方法仍会创建草稿实例。它调用 `@staticmethod` 标记的 `clean` 清理标题。静态方法只接收明确传入的参数，没有自动传入的 `self` 或 `cls`。

工程版的 `draft.empty` 是通过 `@property` 计算的只读属性，标题“索引”对应 `False`。默认草稿输出 `[草稿] # 索引`。相比上面的简化版，工程版的 MRO 在 `Markdown` 和 `object` 之间还经过 `Exporter` 和 `ABC`。草稿前缀放在子类里，普通的 `Markdown` 始终只显示 `# 索引`。

已有的几个类都能提供 `render`，又不需要共同继承一个类时，可以继续查阅 [Protocol](./protocols)。
:::

延伸查阅 · [Python 3.12 类和实例](https://docs.python.org/zh-cn/3.12/tutorial/classes.html) · [数据类与默认工厂](https://docs.python.org/zh-cn/3.12/library/dataclasses.html#default-factory-functions) · [内置函数 super](https://docs.python.org/zh-cn/3.12/library/functions.html#super) · [抽象基类](https://docs.python.org/zh-cn/3.12/library/abc.html)
