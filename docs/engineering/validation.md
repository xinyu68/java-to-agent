# 校验、转换与序列化

上传文档时出现一组标签 `[" AI", "AI", " ", "Java"]`。四项都是字符串，`list[str]` 完全能接受它们。真正想保存的却只有 `["AI", "Java"]`。

这个例子需要三步。先把输入读成合适的类型，再按业务规则整理，最后把结果转成对方需要的格式。第三步叫**序列化**。先从中间那步最普通的 Python 代码看起。

## 先把清理过程看清楚

`strip()` 去掉字符串两端的空白。它会返回一个新字符串。`" "` 清理后得到空字符串，在 `if` 中会被当作假值。

```python
items = [" AI", "AI", " ", "Java"]
cleaned = []

for item in items:
    tag = item.strip()
    if tag:
        cleaned.append(tag)

print(cleaned)
print(dict.fromkeys(cleaned))
print(list(dict.fromkeys(cleaned)))
```

```text
['AI', 'AI', 'Java']
{'AI': None, 'Java': None}
['AI', 'Java']
```

第一行还剩两个 `"AI"`。`dict.fromkeys(cleaned)` 用这些标签当字典的键，值默认是 `None`。相同的键只能保留一份，位置按首次出现的顺序确定。最后 `list(字典)` 只取键，得到第三行。把这几步放进一个函数，就有了标签清理规则。

## 转换顺序决定拿到的类型

Pydantic 允许把函数登记到模型上。创建模型时它会自动调用这些函数，这类函数叫**校验器**。先看只处理一个字段的情形。

- `@field_validator("tags")` 标明这个函数负责 `tags`。默认的运行时机是 `after`，也就是 Pydantic 检查完这个字段的类型之后。
- `@classmethod` 把函数声明成类方法。第一个参数 `cls` 代表当前的类，Python 调用时会自动传入。第二个参数 `items` 才是 Pydantic 交给我们的字段值。
- 函数返回什么，模型就把什么保存到 `tags`。正常分支要记得 `return`。

```python
from pydantic import BaseModel, ValidationError, field_validator


class Upload(BaseModel):
    tags: list[str]

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, items: list[str]) -> list[str]:
        print("开始清理", items)
        cleaned = []
        for item in items:
            tag = item.strip()
            if tag:
                cleaned.append(tag)
        return list(dict.fromkeys(cleaned))


print(Upload(tags=[" AI", "AI", " ", "Java"]).tags)
try:
    Upload(tags="AI,Java")
except ValidationError as exc:
    print(exc.errors()[0]["type"])
```

```text
开始清理 [' AI', 'AI', ' ', 'Java']
['AI', 'Java']
list_type
```

两次创建只打印了一次“开始清理”。第一次的四个字符串都通过了类型检查，`clean_tags` 才能逐个调用 `strip()`。第二次传的是一整个字符串，检查 `list[str]` 时就失败了。给 `clean_tags` 写再多处理逗号的逻辑，这个输入也到不了那里。

## 旧接口传来逗号分隔的字符串

假设旧客户端明确约定一个标签里不能有逗号，`"AI,Java"` 表示两个标签。现在可以在类型检查**之前**把旧格式转换成列表。

`mode="before"` 让函数接触原始输入。`object` 表示它可能是任意对象。`isinstance(raw, str)` 确认它是字符串后，才能安全地调用 `split(",")`。其他输入原样交还给 Pydantic，让类型规则判断是否合法。

```python
from pydantic import BaseModel, ValidationError, field_validator


class Upload(BaseModel):
    tags: list[str]

    @field_validator("tags", mode="before")
    @classmethod
    def read_legacy(cls, raw: object) -> object:
        print("转换前", repr(raw))
        if isinstance(raw, str):
            return raw.split(",")
        return raw

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, items: list[str]) -> list[str]:
        print("类型通过", items)
        cleaned = [item.strip() for item in items if item.strip()]
        return list(dict.fromkeys(cleaned))


for value in (" AI,AI,Java", ["Java"], ["AI", None]):
    try:
        print("最终保存", Upload(tags=value).tags)
    except ValidationError as exc:
        problem = exc.errors()[0]
        print(problem["loc"], problem["type"])
```

```text
转换前 ' AI,AI,Java'
类型通过 [' AI', 'AI', 'Java']
最终保存 ['AI', 'Java']
转换前 ['Java']
类型通过 ['Java']
最终保存 ['Java']
转换前 ['AI', None]
('tags', 1) string_type
```

`cleaned` 那一行是前面那个循环的列表推导式写法。按处理顺序读，就是遍历每一项，保留去掉空白后仍有内容的项，收集清理后的字符串。

最后一个输入本身已经是列表，出错的是下标 1 的 `None`。`before` 只承担约定好的格式兼容，错误类型和位置仍由 Pydantic 报出来。若标签本身可以包含逗号，就不能用这种拆分方式，应该让调用方直接传列表。

## 校验器该放在哪里

现在再加一条规则，私有文档可以没有来源，公开文档必须填来源。只看 `source` 的值无法做决定，需要同时知道 `public` 的值。

`@model_validator(mode="after")` 作用于完整模型。字段解析成功后，函数通过 `self` 同时读取两个属性。它是实例方法，不需要 `@classmethod`。返回类型 `Self` 来自标准库 `typing`，表示返回当前这种对象，校验通过时返回 `self` 即可。

```python
from typing import Self

from pydantic import BaseModel, ValidationError, model_validator


class Upload(BaseModel):
    public: bool = False
    source: str | None = None

    @model_validator(mode="after")
    def require_source(self) -> Self:
        if self.public and not (self.source or "").strip():
            raise ValueError("公开文档需要来源")
        return self


print(Upload().public)
print(Upload(public=True, source="手册").source)
try:
    Upload(public=True, source="  ")
except ValidationError as exc:
    issue = exc.errors()[0]
    print(issue["loc"], issue["type"])
    print(issue["msg"])
```

```text
False
手册
() value_error
Value error, 公开文档需要来源
```

`(self.source or "")` 让 `None` 或空字符串都得到 `""`，这样后面一定能调用 `strip()`。空格清理后同样得到 `""`。只有在 `public` 为真且清理结果为空时，才会抛出 `ValueError`。这里只检查清理后的值，未给 `self.source` 重新赋值。

Pydantic 将这里的 `ValueError` 归入 `ValidationError`。`loc` 为 `()`，意味着整份数据合在一起不符合规则。若函数本身写错，比如把 `len(None)` 当成正常操作，引发的 `TypeError` 在 Pydantic 2 中会直接传出来。把这类程序错误也当成客户填错了表单，会掩盖真正的问题。

| 规则 | 放在哪里 | 原因 |
| --- | --- | --- |
| 标题至少一个字 | `Field(min_length=1)` | 内置限制已经够用 |
| 兼容旧版字符串 | 字段 `before` | 原始值还没进入列表检查 |
| 标签清理和去重 | 字段 `after` | 已知每项都是字符串 |
| 公开时必须注明来源 | 模型 `after` | 需要多个字段一起判断 |
| 来源文档是否存在、用户能否访问 | 服务层 | 需要数据库或当前用户信息，构造对象时不宜访问外部服务 |

::: details 选读 · 默认值也会自动走字段校验吗？

字段缺省时，Pydantic 2 默认信任声明的默认值。如果默认值也必须经过同一套规则，可以在这个字段上配置 `validate_default=True`。

```python
from pydantic import BaseModel, Field, ValidationError


class Unchecked(BaseModel):
    pages: int = Field(default=0, ge=1)


class Checked(BaseModel):
    pages: int = Field(default=0, ge=1, validate_default=True)


print(Unchecked().pages)
try:
    Checked()
except ValidationError as exc:
    print(exc.errors()[0]["type"])
```

```text
0
greater_than_equal
```

这里故意给出一个不合规的默认值。真实的页数默认值若能确定，直接写合法的 `1` 更合适。对 `Unchecked` 显式传入 `pages=0` 时，仍然会触发范围检查。
:::

## 把两条规则放进同一份模型

下面是接收新版列表格式的完整示例。旧客户端兼容逻辑只在前面的例子里需要。`dict.fromkeys(...)` 里的 `t.strip() for t in items if t.strip()` 是生成器表达式，按顺序把清理后的标签交给字典，作用和前面先收集到 `cleaned` 再传进去相同。

<<< @/../examples/engineering/e05_validation.py [engineering/e05_validation.py]

```text
{'tags': ['AI', 'Java']}
{"tags":["AI","Java"],"public":false,"source":null}
```

这里的 `public` 取默认值 `False`，所以即使没有来源也通过了整体验证。第一行只导出显式提交的键，第二行导出完整模型。两行的差别既有字段数量，也有数据格式。

## 如何把结果交给 HTTP 层

日期最容易看出三种导出方式的区别。标准库的 `json.dumps` 接收 Python 数据，返回 JSON 文本。HTTP 客户端通常也会对 `json=` 参数做一次类似的编码。

```python
import json
from datetime import date

from pydantic import BaseModel


class Report(BaseModel):
    day: date


report = Report(day=date(2026, 3, 1))
original = report.model_dump()
payload = report.model_dump(mode="json")
text = report.model_dump_json()

print(original)
print(payload)
print(text)
print(type(payload).__name__, type(text).__name__)
print(json.dumps(text))
```

```text
{'day': datetime.date(2026, 3, 1)}
{'day': '2026-03-01'}
{"day":"2026-03-01"}
dict str
"{\"day\":\"2026-03-01\"}"
```

- 在 Python 内部继续计算日期，用 `model_dump()`。日期对象还在。
- 交给 HTTPX 的 `json=` 参数，用 `model_dump(mode="json")`。这份字典里的日期已变成字符串，客户端会把整份字典编码一次。
- 已经需要完整的 JSON 文本，用 `model_dump_json()`。最后一行展示了再次编码的后果，最外层多了一对引号，原来的双引号也被转义了。接收方解析一次后得到的是字符串。

## 一次局部更新如何绕过校验

<a id="错误一-把局部输入当作完整文档"></a>
<a id="错误二-改成直接复制而漏掉最终检查"></a>
<a id="先校验允许编辑的字段-再校验合并结果"></a>

一份私有文档已经填了来源。点击“公开”时，浏览器只提交了 `{"public": true}`。如果直接用本页的 `Upload` 来接收，它看不到数据库里的来源，就会误报“公开文档需要来源”。反过来，如果直接覆盖旧对象的属性，又可能漏掉真正违反规则的修改。

下一页 [局部更新与字段合并](./patch) 用连续两次请求解释，在哪一步取出本次提交的字段，在哪一步重新检查完整文档。也可以直接查看[两种容易写错的实现](./patch#两种容易写错的实现)和[合并后校验的完整程序](./patch#先校验允许编辑的字段-再校验合并结果)。

参考资料 · [Pydantic 校验器](https://docs.pydantic.dev/latest/concepts/validators/) · [默认值校验](https://docs.pydantic.dev/latest/concepts/fields/#validate-default-values) · [序列化](https://docs.pydantic.dev/latest/concepts/serialization/)
