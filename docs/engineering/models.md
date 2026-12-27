# Pydantic 模型与字段

一份文档有 3 页。接口传来的却是 `"3"`，带引号的字符串。如果要算两份文档一共多少页，一行乘法就能暴露问题。

```python
data = {"title": "检索", "pages": "3"}
print(data["pages"] * 2)
print(data["pages"])
```

```text
33
3
```

单看第二行，很难发现问题。`print` 展示字符串时省去了引号。第一行的 `* 2` 却是把字符串重复两次，所以得到了 `"33"`。

可以在做乘法时写 `int(data["pages"])`。但如果统计、计费、导出都需要页数，最好让文档刚进入程序时就拥有一个确定的整数页数。Pydantic 可以负责这一步。

## 对照请求 DTO

下面的代码使用上一页介绍的 Python 环境中的 `pydantic` 2.x。它是第三方库。这里暂时只用其中的一个类 `BaseModel`。

- `class Document(BaseModel):` 声明一个叫 `Document` 的类。括号里是父类，`Document` 从它继承了读取数据的方法。
- `title: str` 和 `pages: int` 是两个带类型注解的字段。普通 Python 类里的注解主要表达意图。`BaseModel` 会读取这些注解，生成运行时的解析和校验规则。
- `Document.model_validate(data)` 接收一个字典。成功时返回一个 `Document` 对象，所以可以用 `doc.pages` 取页数。

```python
from pydantic import BaseModel


class Document(BaseModel):
    title: str
    pages: int


data = {"title": "检索", "pages": "3"}
doc = Document.model_validate(data)

print(doc.title, doc.pages * 2)
print(repr(data["pages"]), repr(doc.pages))
```

```text
检索 6
'3' 3
```

`repr` 保留了字符串的引号。左边的 `'3'` 仍在原字典里，右边的 `3` 来自新对象。这种转换允许上游继续传可解析的数字字符串，后面的计算可以直接使用整数。

熟悉 Spring 的话，可以把这一段理解为一次请求绑定。Java 里通常由 Jackson 把请求体转为 DTO，再由 Bean Validation 检查限制。这里一个 `model_validate` 调用就能完成解析和约束检查，普通脚本也能调用它。

## 一次模型创建到底做了什么

输入可能早就拆成了变量，也可能还是一整段 JSON 文本。入口的选择取决于**手里的数据长什么样**。

```python
from pydantic import BaseModel


class Document(BaseModel):
    pages: int


row = {"pages": "3"}
text = '{"pages":"3"}'

print(Document(pages="3").pages)
print(Document.model_validate(row).pages)
print(Document.model_validate_json(text).pages)
```

```text
3
3
3
```

第一行调用构造方法，字段名直接写在参数里。已有字典时，`Document(**row)` 也能把它展开成命名参数。第二行直接传字典。第三行的外层单引号表示 Python 字符串，里面才是 JSON，`model_validate_json` 会先解析文本。如果把这段字符串直接传给 `Document.model_validate`，它将因拿到的输入结构不对而报错。

这三次创建都经过了 `int` 的规则。假如传来 `"三"`，解析会失败，程序拿不到一个页数为 `"三"` 的文档对象。

## 必填、可空和默认值

文档还可以有来源。上游省略 `source` 与明确提交 `"source": null` 是两种请求，后者解析为 Python 的 `None`。设计字段时要分开考虑两个问题。

1. **这个键能不能省略？** 看有没有默认值或生成默认值的函数。
2. **给了这个键，值能不能是 `None`？** 看类型里是否允许 `None`。

| 字段声明 | 省略键 | 传入 `None` | 传入 `"手册"` |
| --- | --- | --- | --- |
| `source: str` | 缺失 | 类型错误 | 通过 |
| `source: str \| None` | 缺失 | 通过 | 通过 |
| `source: str \| None = None` | 默认 `None` | 通过 | 通过 |
| `source: str = "内部"` | 默认 `"内部"` | 类型错误 | 通过 |

下面比较中间两行。`ValidationError` 是 Pydantic 在输入不合规时抛出的异常。`exc.errors()` 给出错误列表，`[0]` 取第一项，`["type"]` 取错误的类别。

```python
from pydantic import BaseModel, ValidationError


class Required(BaseModel):
    source: str | None


class OptionalSource(BaseModel):
    source: str | None = None


try:
    Required.model_validate({})
except ValidationError as exc:
    print(exc.errors()[0]["type"])

print(Required(source=None).source)
print(OptionalSource().source)
print(OptionalSource(source="手册").source)
```

```text
missing
None
None
手册
```

`Required` 适合需要调用方明确表态的场合，即使暂时没有来源也得说一声。`OptionalSource` 允许调用方完全省去这个键。空字符串 `""` 又是另一种情况，类型上仍是字符串，单凭 `str` 拦不住空标题。

## 给字段加上业务限制

`Field(...)` 负责描述单个字段的额外规则。`ConfigDict(...)` 生成整份模型的配置，放在 Pydantic 识别的类属性 `model_config` 上。

| 写法 | 这份文档的规则 |
| --- | --- |
| `str_strip_whitespace=True` | 去掉字符串两端的空白，再检查长度 |
| `Field(min_length=1, max_length=80)` | 标题至少 1 个字符，最多 80 个 |
| `Field(ge=1)` | `ge` 指大于或等于，页数从 1 开始 |
| `extra="forbid"` | 遇到未声明的键就报错，默认行为会忽略多余的键 |
| `Field(default_factory=list)` | 缺少标签时调用 `list()`，为这份文档生成一个空列表 |

`default_factory` 要接收一个能被调用的对象。这里写 `list` 是把创建列表的办法交给 Pydantic。`list()` 已经产生了列表，不能再当作函数来调用。前两个 `Field` 里只写了限制，没有提供默认值，所以标题和页数仍然必填。

下面第一份输入有多余的空格，第二份同时有空标题、零页和一个意外的键。`type(doc.pages).__name__` 读取实际类型的名字。

<<< @/../examples/engineering/e04_models.py [engineering/e04_models.py]

```text
检索 3 int
('title',) string_too_short
('pages',) greater_than_equal
('typo',) extra_forbidden
```

## 读错误的三个字段

第二次调用只抛出一个 `ValidationError`，其中却有三条错误。比如第一条可以这样读。

- `loc` 给出出错的位置。`('title',)` 是只有一个元素的元组，指向字段 `title`。
- `type` 给出错误类别。`string_too_short` 意味着空格被去掉之后，标题的长度小于 1。
- `msg` 是人读的解释，比如字符串至少要有 1 个字符。程序判断错误分支时，使用 `type` 会比匹配一整句提示更直接。

错误详情里还可能含有原始输入。记录日志时可以提取位置和类别，避免把整段上传内容写出来。

## 什么情况下拒绝数字字符串

报表导入可以容忍 `"3"`，内部接口可能约定只能传真正的整数。给某一个字段加上 `strict=True`，就能单独收紧它的输入规则。

```python
from pydantic import BaseModel, Field, ValidationError


class PageCount(BaseModel):
    pages: int = Field(strict=True, ge=1)


for value in (3, "3", True, 0):
    try:
        item = PageCount(pages=value)
    except ValidationError as exc:
        print(repr(value), exc.errors()[0]["type"])
    else:
        print(repr(value), "通过")
```

```text
3 通过
'3' int_type
True int_type
0 greater_than_equal
```

`True` 在 Python 的一些数字计算里能当作 1 用，严格的整数字段会拒绝它。`0` 的类型正确，失败在页数下限。看到这两类错误，排查方向就很清楚了。

## 升级文档模型，让旧记录继续可读

搜索功能新增了文档别名 `aliases`，例如 `["使用手册", "快速上手"]`。这是一个实际保存的列表字段。旧数据里完全没有这个键。给它一个空列表作为默认值，旧记录就能读进来了。

那怎么区分“旧记录没写别名”和“作者明确清空了别名”？这里用到三个成员。

- `doc.model_fields_set` 是一组显式设置过的字段名。刚创建完模型时，用 `"aliases" in doc.model_fields_set` 判断输入是否给了这个字段。
- `doc.model_dump()` 把模型导出成字典，默认也包含自动补上的字段。
- `doc.model_dump_json(exclude_unset=True)` 把结果导出为 JSON 文本。`exclude_unset=True` 表示跳过没有显式设置过的字段，导出字典时也可以用。

下面的 `DocumentV2` 继承了旧版的字段和配置，只增加一个字段。前半段依次读取旧记录、明确写了空列表的记录、明确写了 `null` 的记录。后半段比较两种导出方式。

<<< @/../examples/engineering/e04_compat.py [engineering/e04_compat.py]

```text
[] False
{"title":"A","pages":1}
[] True
{"title":"A","pages":1,"aliases":[]}
('aliases',) list_type
True
False
extra_forbidden
```

前两份文档读出来都是 `[]`，但只有第二份真的提交了 `aliases`。这和 Java DTO 给集合初始化 `new ArrayList<>()` 时有类似之处，仅靠 getter 拿到空列表，分不清是谁把它设为空。第三份传的是 `null`，它既没有省略字段，也没有给出列表，所以得到 `list_type`。

后面的 `True` 和 `False` 来自**重新读取**。完整导出会把默认的 `[]` 也写进字典，新读者自然认为它被提交过。只导出显式字段则保留了缺省状态。模型创建后再给属性赋值也会影响 `model_fields_set`，所以需要保留请求原意时，应该在接收数据时就提取它。

最后一行来自旧版读者。新版能读旧数据，不代表旧版也能读新版写出的所有数据。旧版禁止多余字段，看到 `aliases` 就报错。新旧服务同时在线时，可以先让所有读者认识这个字段，再让写入方开始保存它。

## 让错误指向第几份文档的哪个字段

::: details 选读 · 一次导入多份文档

`items: list[Source]` 表示列表中的每一项都要按 `Source` 的规则读取。外层 `ImportBatch` 负责日期、列表是否为空和外层未知键，内层 `Source` 管理每份文档的标题、页数和内部未知键。独立的内层模型有自己的配置。

`date` 来自标准库 `datetime`，表示年月日。`date(2026, 3, 1)` 创建日期对象。这里外层允许从日期字符串解析，内层的页数要求严格整数。

<<< @/../examples/engineering/e04a_nested.py [engineering/e04a_nested.py]

```text
[(('items', 0, 'pages'), 'int_type')]
date
{'day': '2026-03-01', 'items': [{'title': '索引', 'pages': 3}]}
```

第一行里最重要的是 `('items', 0, 'pages')`。从左到右，先找到 `items` 列表，再取下标 0 的第一份文档，最后看它的 `pages`。这就能把错误提示写成“第 1 份文档的页数必须是整数”。

如果第一份正确、第二份页数填了 `True`，错误位置就变成 `('items', 1, 'pages')`。这类错误会使整个批次模型创建失败。若业务允许部分成功，可以先检查批次公共字段，再按顺序分别校验每份文档并记录错误。

后两行使用了一份合法数据。默认导出成字典时，日期仍然是 `date` 对象。`mode="json"` 会把日期转成适合 JSON 的字符串，外层仍然是字典。

对整个入口启用严格校验时还要留意输入形式。Python 字典能直接装 `date` 对象，严格模式下日期字符串就不符合要求。JSON 没有日期类型，即使在严格模式下，也可以用符合规范的日期字符串来表示它。

```python
from datetime import date

from pydantic import BaseModel, ValidationError


class Report(BaseModel):
    day: date


try:
    Report.model_validate({"day": "2026-03-01"}, strict=True)
except ValidationError as exc:
    print(exc.errors()[0]["type"])

print(Report.model_validate({"day": date(2026, 3, 1)}, strict=True).day)
print(Report.model_validate_json('{"day":"2026-03-01"}', strict=True).day)
```

```text
date_type
2026-03-01
2026-03-01
```
:::

下一页 [校验、转换与序列化](./validation) 从重复的标签开始，解释怎样在类型检查前后加入自己的规则。

参考资料 · [Pydantic 模型](https://docs.pydantic.dev/latest/concepts/models/) · [字段](https://docs.pydantic.dev/latest/concepts/fields/) · [严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [按显式设置的字段导出](https://docs.pydantic.dev/latest/concepts/serialization/#excluding-and-including-fields-based-on-their-value)
