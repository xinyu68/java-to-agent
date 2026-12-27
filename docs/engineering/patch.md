# 局部更新与字段合并

一份文档目前是私有的，来源是“手册”，标签是 `["AI"]`。作者只点击了“公开”。浏览器发来的请求体很短。

```text [请求体]
{"public": true}
```

服务器已经保存了来源，这次应该允许公开。之后作者又单独点了“清空来源”。

```text [第二次请求的请求体]
{"source": null}
```

现在这份文档已经公开，清空来源会违反“公开文档需要来源”的规则。单看第二次请求，`null` 又确实是来源字段能接收的值。

这就是局部更新的难点。**请求只描述改动，判断结果是否有效还需要旧数据。** HTTP 中常用 `PATCH` 方法表达局部修改。这里约定省略的字段保持不变，`null` 用于清空允许为空的来源，空数组用于清空标签。具体含义由接口约定。

## 一个普通字典就能看懂的合并

在两个字典之间写 `|`，会得到一个新字典。同名键以右侧为准，只有一侧有的键原样保留。

```python
draft = {"tags": ["AI"], "public": False, "source": "手册"}
current = draft | {"public": True}
candidate = current | {"source": None}

print(draft)
print(current)
print(candidate)
```

```text
{'tags': ['AI'], 'public': False, 'source': '手册'}
{'tags': ['AI'], 'public': True, 'source': '手册'}
{'tags': ['AI'], 'public': True, 'source': None}
```

第二行可以保存，第三行是待检查的候选结果。这里的合并只处理第一层键。如果新请求含有 `tags`，它会替换整个列表。没有替换的嵌套对象仍可能共用同一份引用，所以这里没有直接对列表调用 `append`。

## 怎样只取这次请求的字段

局部更新模型可以给每个字段都设默认值，让前端只提交它想改的部分。但如果直接把整个模型导出，默认值也会混进更新。下面的 `UploadPatch` 只表示本次编辑请求。

```python
from pydantic import BaseModel, Field


class UploadPatch(BaseModel):
    tags: list[str] = Field(default_factory=list)
    public: bool = False
    source: str | None = None


edit = UploadPatch(source=None)
print(edit.model_dump())
print(edit.model_dump(exclude_none=True))
print(edit.model_dump(exclude_defaults=True))
print(edit.model_dump(exclude_unset=True))

for raw in ({}, {"public": False}, {"tags": []}):
    patch = UploadPatch.model_validate(raw)
    print(patch.model_dump(exclude_unset=True))
```

```text
{'tags': [], 'public': False, 'source': None}
{'tags': [], 'public': False}
{}
{'source': None}
{}
{'public': False}
{'tags': []}
```

前四行描述的明明是同一次“清空来源”，却导出了四种结果。

| 写法 | 按什么筛选 | 如果把结果覆盖回旧文档 |
| --- | --- | --- |
| `model_dump()` | 保留全部字段 | 顺便清空标签、取消公开，造成误改 |
| `exclude_none=True` | 去掉值为 `None` 的字段 | 真正要清空的来源丢了，却还带着两个默认值 |
| `exclude_defaults=True` | 去掉等于默认值的字段 | 什么也没改 |
| `exclude_unset=True` | 只保留显式设置的字段 | 准确表示本次清空来源的意图 |

最后三行又说明了一个细节。没提交任何字段、明确取消公开、明确清空标签，虽然模型里的值看起来一样，导出的改动分别是 `{}`、`{"public": False}` 和 `{"tags": []}`。

## 两种容易写错的实现

### 错误一，把局部输入当作完整文档

下面的模型要求“公开时必须有来源”。第一次输入只给了 `public=True`，第二次在已有文档上用 `model_copy(update=...)` 复制出一个更新后的对象。这个方法的 `update` 参数接收一个字典，会直接把里面的值放进副本。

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


try:
    Upload(public=True)
except ValidationError as exc:
    print(exc.errors()[0]["loc"], exc.errors()[0]["type"])

current = Upload(public=True, source="手册")
unsafe = current.model_copy(update={"source": None})
print(unsafe.public, unsafe.source)
print(current.public, current.source)
```

```text
() value_error
True None
True 手册
```

第一行出错时，`Upload(public=True)` 的 `source` 取了默认值 `None`。校验器看不到已经保存的“手册”。此时对象还没创建成功，接着调用 `model_dump(exclude_unset=True)` 也来不及。

### 错误二，改成直接复制而漏掉最终检查

后两行恰好暴露了反方向的错误。旧对象保留了来源，但新对象已经变成“公开且没有来源”。`model_copy(update=...)` 信任传入的更新数据，不会重新执行模型校验。即使提前确认过 `None` 是 `source` 接受的类型，也没有判断它与 `public=True` 的组合。

## 先校验允许编辑的字段，再校验合并结果

让两个类分担不同的工作。`UploadPatch` 接收编辑请求，控制可以提交哪些字段。`Upload` 表示一份完整文档，负责清理标签、判断能否公开。最后只根据合法的完整文档更新当前状态。

下面是一份独立程序。前两个类把规则写全，核心流程在 `apply_patch` 的四行里。

<<< @/../examples/engineering/e05_merge.py [engineering/e05_merge.py]

```text
{'tags': ['AI'], 'public': True, 'source': '手册'}
() value_error
True 手册
{'tags': ['AI'], 'public': False, 'source': None}
['AI']
[]
['Java']
('publci',) extra_forbidden
['AI']
```

### 前两次请求逐行看

| `apply_patch` 处理到哪里 | 只开启公开 | 随后只清空来源 |
| --- | --- | --- |
| `patch` 解析输入 | `public` 为 `True` | `public` 是默认的 `False` |
| `changes` 提取提交的键 | `{"public": True}` | `{"source": None}` |
| `candidate` 与旧数据合并 | 公开，有“手册” | 公开，没有来源 |
| `Upload.model_validate` | 通过，返回新文档 | 抛出 `ValidationError` |

第二次请求看起来 `patch.public` 是 `False`。关键在于 `changes` 里根本没有 `public`，所以合并后仍然是公开状态，校验能正确拦住这次修改。

第三行输出为什么还是 `True 手册`？执行 `current = apply_patch(...)` 时，Python 先计算等号右边。调用抛出异常，赋值就没有发生，`current` 仍然指向上次成功返回的对象。

第四行一次提交了“取消公开”和“清空来源”。两处修改一起合并，最终是私有且无来源，符合规则。这里只打印返回值，未重新赋值给 `current`。

### 余下五行说明了什么

循环里的每一次都从同一份公开文档出发。空请求保留原标签，明确传空列表会清空，传入带空格和重复项的列表会在完整模型中整理为 `["Java"]`。拼错的 `publci` 被 `extra="forbid"` 拦下。最后的 `["AI"]` 说明原文档的标签还在。

::: details 选读 · 允许修改什么，谁有权修改

假设某个入口只允许编辑来源和标签，它的请求模型里可以只保留这两个字段，并禁止多余字段。这样即使有人额外传入 `public`，也会得到 `extra_forbidden`。完整文档模型仍然需要 `public`，否则就无从判断来源可否清空。

字段白名单只回答这个入口接受什么数据。当前用户能否编辑这份文档，还要由服务层检查。

上面的程序按顺序处理请求。数据库环境中，如果另一个请求在读取与写入之间改了这份文档，旧的判断可能已经失效。常见做法是写入时要求版本号仍与读取时相同，版本冲突时重新读取，再根据业务决定重试还是提示冲突。
:::

下一页 [配置与环境变量](./settings) 继续用模型处理外部输入。这一次，输入来自应用启动时的不同配置来源。

参考资料 · [按字段值或设置状态导出](https://docs.pydantic.dev/latest/concepts/serialization/#excluding-and-including-fields-based-on-their-value) · [model_copy 的更新约定](https://docs.pydantic.dev/latest/api/base_model/#pydantic.BaseModel.model_copy)
