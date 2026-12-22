# 校验、转换与序列化

单个字段的范围检查可以放在 `Field` 上。标签要去重、公开文档必须有来源，这两条规则分别依赖一个字段和多个字段，需要不同的校验入口。

## 转换顺序决定拿到的类型

<<< @/../examples/engineering/e05_validation.py [engineering/e05_validation.py]

```text
{'tags': ['AI', 'Java']}
{"tags":["AI","Java"],"public":false,"source":null}
```

输入的四项先变成 `["AI", "AI", "Java"]`，空白项被过滤。再按首次出现顺序保留两个标签。最后 `public` 采用默认值 `False`，所以缺少来源也能通过。第一行只导出显式提交的字段，第二行连同默认值一起转成 JSON。

`field_validator` 默认在字段类型转换之后运行。此时可以对 `list[str]` 做清理。`dict.fromkeys` 按首次出现顺序去重。需要处理第三方原始格式时才选 `mode="before"`，此时拿到的可能是任何值。`model_validator(mode="after")` 收到已经完成字段解析的实例，跨字段校验成功时要返回 `self`。

## 如何把结果交给 HTTP 层

- `model_dump()` 得到 Python 字典，部分值仍可能是 datetime 等对象。
- `model_dump(mode="json")` 得到 JSON 兼容的 Python 数据，适合放进 HTTPX 的 `json=` 参数。
- `model_dump_json()` 得到 JSON 字符串，适合写入文本文件。再次序列化会多出一层引号。
- PATCH 更新时用 `exclude_unset=True` 只取客户端显式提交过的字段，能够区别“没传”和“传 null 清空”。

规则失败时在校验器中抛 `ValueError`，边界统一接收 `ValidationError`。不要在校验器里查数据库，避免仅仅构造一个对象就发生慢 I/O。

假设数据库里已有 `public=True` 和合法来源。客户端只想换标签，若把第二行所有字段都覆盖回去，就会把公开文档改成私有并清空来源。更新时先取提交的差异，合并旧数据后再校验整份文档，才能检查跨字段约束。

## 一次局部更新如何绕过校验

编辑页提供一个开关。旧文档是私有的，来源为“手册”，标签是 `["AI"]`。点击公开，浏览器只发 `{"public": true}`。紧接着另一个请求想清空来源，只发 `{"source": null}`。在读实现前先给两次操作各写一条断言。

| 当前状态 | 修改要求 | 预期 |
|---|---|---|
| 私有，有来源 | 单独开启公开 | 成功，保留“手册”和标签 |
| 公开，有来源 | 单独清空来源 | 失败，仍为公开且有来源 |
| 公开，有来源 | 同时取消公开并清空来源 | 成功，保留标签 |

### 错误一，把局部输入当作完整文档

在 PyCharm 把本页首段保存为 `e05_validation.py`。在同一目录建一个试验文件，运行以下代码。如果在同一文件末尾练习，可以省略导入 `Upload` 那一行。

```python
from pydantic import ValidationError
from e05_validation import Upload

draft = Upload(source="手册", tags=["AI"])
try:
    changes = Upload(public=True).model_dump(exclude_unset=True)
except ValidationError as exc:
    print(exc.errors()[0]["loc"], exc.errors()[0]["type"])
```

结果是 `() value_error`。断点打在 `require_source`，观察两次进入函数时的 `self`。第一次是合法的旧文档。第二次构造的是 `Upload(public=True)`，来源已被默认成 `None`。异常发生在调用 `model_dump` **之前**，根本没有用到旧来源。空元组表示整份模型的约束失败。

### 错误二，改成直接复制而漏掉最终检查

继续在刚才的文件末尾写入这几行。这次从一份已经公开的文档开始。

```python
current = Upload(public=True, source="手册")
unsafe = current.model_copy(update={"source": None})
print(unsafe.public, unsafe.source)
print(current.public, current.source)
```

输出依次为 `True None` 和 `True 手册`。旧值保住了，但新对象违反规则。`model_copy(update=...)` 信任传入的更新值，不重新调用校验器。即使你给更新值加上字段类型检查，`None` 本来也是来源字段允许的值，仍然需要结合 `public` 判断。

### 先校验允许编辑的字段，再校验合并结果

将部分更新输入建模为 `UploadPatch`。类似在 Spring 中为更新接口单独定义请求 DTO，客户端能改哪些字段就在这里声明，整份文档是否合法由 `Upload` 负责。

<<< @/../examples/engineering/e05a_patch.py [engineering/e05a_patch.py]

在新文件 `e05a_patch.py` 里运行这段代码。断点依次放在 `changes`、`candidate` 和 `return`。PyCharm 停在一行时这一行还没有执行，单步越过再查看赋值结果。

| 检查点 | 只开启公开 | 随后只清空来源 |
|---|---|---|
| `patch` 的 `public` | `True` | 默认值 `False` |
| `changes` | `{"public": True}` | `{"source": None}` |
| `candidate` 中的可见性与来源 | `True`，手册 | `True`，空 |
| 完整模型校验 | 返回新对象 | 抛出 `ValidationError` |

第一步的 `extra="forbid"` 让拼错的 `publci` 直接报错。第二步只提取本次输入的键，这样第二列中默认的 `False` 不会混入更新。第三步用字典合并运算符 `|` 生成新字典，同名键由右侧覆盖。最后用字典重建 `Upload`，标签清理和公开约束都会重新执行。

```text
{'tags': ['AI'], 'public': True, 'source': '手册'}
() value_error
True 手册
{'tags': ['AI'], 'public': False, 'source': None}
```

`current = apply_patch(...)` 要等右侧成功后才会重新绑定，失败时 `current` 仍指向上一次成功的对象。接入数据库时也要先校验候选状态，再写入。若多个请求可能同时修改这份文档，写入时还要检查读到的版本是否仍有效。本页只演示同一进程里的顺序更新。

::: details 改需求 · 怎么让客户端只能改来源和标签？
在 `UploadPatch` 中去掉 `public`，保留 `extra="forbid"`。再提交 `{"public": False}` 应得到路径 `('public',)` 与错误类型 `extra_forbidden`。旧文档依然用完整的 `Upload` 读取。字段白名单只能约束输入，用户是否有权编辑仍要由服务检查。
:::

### 校验器该放在哪里

- 兼容历史输入 `"AI,Java"` 时可以在 `@field_validator("tags", mode="before")` 里只对字符串做 `split(",")`，其他原值交给类型系统。先确认协议真的允许这种写法。
- 当前 `unique_tags` 用默认的 after 模式，接收已经通过元素校验的列表。若直接传入字符串且没有 before 处理，它没有机会修复输入。
- 验证通过后，给 HTTP 客户端的 `json=` 传 `model_dump(mode="json")` 生成的字典。若传 `model_dump_json()` 返回的字符串，客户端会把整段 JSON 再编码成一个字符串。

::: details 试一试 · 把补丁的 exclude_unset 换成 exclude_none 会怎样？
显式清空来源的意图丢失，同时默认的 `public=False` 和空标签会进入补丁，可能意外取消公开并清空标签。更新请求必须能区分“没提交”和“提交空值”。
:::

::: details 自测 · 显式传 public=False，它和默认值相同，exclude_unset 会删掉它吗？
会保留。`Upload(public=False).model_dump(exclude_unset=True)` 得到 `{"public": False}`。这个选项看字段有没有传过。`exclude_defaults=True` 才按是否等于默认值过滤。
:::

## 自己动手

在 PyCharm 调试 `e05_validation.py`，分别在两个校验器打断点。第一次看 `items`，第二次看 `self.tags`，比较清理前后的值。

在 `e05a_patch.py` 的副本里构造一份公开文档，来源为“手册”、标签为 `["AI"]`。先发空补丁，再显式发空标签，最后发包含空白和重复项的标签。检查旧对象有没有变化。

::: details 展开参考解法与验收结果
```python
old = Upload(public=True, source="手册", tags=["AI"])
assert apply_patch(old, {}).tags == ["AI"]
assert apply_patch(old, {"tags": []}).tags == []
updated = apply_patch(old, {"tags": [" Java", "Java", " "]})
assert updated.tags == ["Java"]
assert updated.public and updated.source == "手册"
assert old.tags == ["AI"]
```

空补丁不会清空旧标签，显式空数组会。重复标签在最后一次完整建模时被清理。
:::

延伸阅读 · [Pydantic 校验器](https://docs.pydantic.dev/latest/concepts/validators/) · [model_copy 的更新约定](https://docs.pydantic.dev/latest/api/base_model/#pydantic.BaseModel.model_copy)
