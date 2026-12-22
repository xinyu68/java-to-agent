# Pydantic 模型与字段

上游发来 `{"title":"  检索  ","pages":"3"}`。你需要决定哪些输入可以被规范化，哪些必须拒绝。普通类型注解提供静态提示，Pydantic 在创建模型时实际执行解析与校验。

## 对照请求 DTO

::: code-group

<<< @/../examples/engineering/e04_models.py [engineering/e04_models.py]

```java [Java · Bean Validation 字段]
@NotBlank
@Size(max = 80)
private String title;

@NotNull
@Min(1)
private Integer pages;
```

:::

Java 片段只展示约束。Python 例子还定义了清理空白、处理额外字段的策略。`model_validate` 从字典解析对象。成功后 `doc.pages` 是整数 3。Pydantic 默认允许部分安全转换，不能根据注解就推断严格拒绝字符串。

## 一次模型创建到底做了什么

两个调用分别走成功和失败分支，整个程序依次打印以下四行。

```text
检索 3 int
('title',) string_too_short
('pages',) greater_than_equal
('typo',) extra_forbidden
```

第二次输入里的空格被清理成空串，页数 0 小于下限，额外的 `typo` 违反白名单。三个问题都收进同一个 `ValidationError`，所以一次提交可以反馈三处错误。

再单看第一次成功创建的 `doc`，下面四行能区分输入、对象和输出。

```python
print(doc.title, repr(doc.source), doc.tags)
print(doc.model_dump())
print(doc.model_dump_json())
print(doc.model_fields_set)
```

```text
检索 None []
{'title': '检索', 'pages': 3, 'source': None, 'tags': []}
{"title":"检索","pages":3,"source":null,"tags":[]}
{'title', 'pages'}
```

空白已经被清理，`source` 和 `tags` 补上了默认值。最后一行集合只包含 `title`、`pages`，说明调用者并没有显式提交另外两个字段。集合的显示顺序无需固定。

如果输入来自 JSON 文件，拿到的是一整段 JSON 文本。这个时候可以直接从字符串创建同样的对象。

```python
again = DocumentIn.model_validate_json('{"title":"检索","pages":3}')
assert again == doc
```

`DocumentIn(**data)` 适合按字段调用构造函数，`model_validate(data)` 适合入口已经拿到字典的情形，`model_validate_json(text)` 适合拿到 JSON 文本或字节。把 JSON 字符串原样交给 `model_validate` 会因输入结构不对而失败。

## 必填、可空和默认值

| 字段声明 | 缺少键 | 显式给 null |
|---|---|---|
| `source: str` | 报错 | 报错 |
| `source: str \| None` | 报错 | 接受 |
| `source: str \| None = None` | 使用默认值 | 接受 |

`Field(default_factory=list)` 在缺少键时为该对象创建新列表。`extra="forbid"` 防止字段名拼错后悄悄被忽略。`str_strip_whitespace=True` 在检查标题长度前清理空白，因此只有空格的标题也会失败。

## 升级文档模型，让旧记录继续可读

现在要为标题加多个别名。磁盘上的旧记录只有 `{"title":"A","pages":1}`。老数据不能停机改造，新接口也要接受清空别名的请求。先约定三种不同的输入。

| 输入 | 读取时 | 将来作为编辑请求时 |
|---|---|---|
| 缺少 `aliases` | 提供一份新的空列表 | 不改旧别名 |
| `"aliases":[]` | 接受空列表 | 主动清空 |
| `"aliases":null` | 违反列表类型，报错 | 拒绝 |

在 PyCharm 里建 `e04_models.py`，复制本页开头的 Python 代码。再在同一目录建 `e04b_aliases.py`。先自己写 `class DocumentV2(DocumentIn)`，只增加一个字段。`DocumentIn` 的标题、页数和额外字段策略会被继承。分别在另外两条输入上试一下，预判哪些字段会出现在 `model_fields_set` 里。

::: details 参考实现 · 将旧记录读入，再写出调用方实际提供的字段
<<< @/../examples/engineering/e04b_aliases.py [engineering/e04b_aliases.py]
:::

右键 Run 新文件，第一行是别名数组及输入是否显式包含该字段。前两次都得到 `[]`，但下一行写出的 JSON 不同。

```text
[] False
{"title":"A","pages":1}
[] True
{"title":"A","pages":1,"aliases":[]}
('aliases',) list_type
```

这里的 `exclude_unset=True` 让输出跳过未显式设置的字段。把它删掉再读回去，旧输入会怎样？可以在新文件的末尾追加以下实验。

```python
old = DocumentV2(title="A", pages=1)
for raw in (old.model_dump_json(), old.model_dump_json(exclude_unset=True)):
    again = DocumentV2.model_validate_json(raw)
    print("aliases" in again.model_fields_set)
```

第一行输出 `True`。第一次全量导出补上默认 `aliases: []`，再读时这已经是一个真实的键。第二行输出 `False`。如果你在 Java 里曾给 DTO 的集合字段初始化 `new ArrayList<>()`，只看 getter 得到的空列表，也很难恢复提交时是否存在这个键。

要特别留意两个边界。新模型能读旧记录，不保证配置了 `extra="forbid"` 的旧模型也能读含新键的记录。其次，实例创建后再给字段赋值会改变显式字段集合。需要保留提交意图时，应从刚校验过的输入模型提取差异，再交给[局部更新](./validation)逻辑。

## 读错误的三个字段

`loc` 是从根到错误字段的路径，`type` 是可供程序判断的错误类型，`msg` 适合临时排查。把整个错误直接写进日志可能带出原始正文，本例只展示路径和类型。

## 让错误指向第几份文档的哪个字段

把单份文档改成一次批量导入。顶层有一个业务日期和一个非空数组，数组中每一项都要校验标题和页数。页数来自机器接口，约定发送真正的整数。这里保留日期字符串的转换能力，单独把页数设为严格模式。

<<< @/../examples/engineering/e04a_nested.py [engineering/e04a_nested.py]

```text
[(('items', 0, 'pages'), 'int_type')]
date
{'day': '2026-03-01', 'items': [{'title': '索引', 'pages': 3}]}
```

这次有两条重要边界。

1. `items: list[Source]` 会逐项解析嵌套字典。输入数组从 0 开始编号，路径 `("items", 0, "pages")` 说明错误出在第一项的页数。前端可以由此在表格里标出具体单元格。
2. 外层和内层分别设置 `extra="forbid"`。独立嵌套模型有自己的配置，不能只约束外层并期待它替内部对象拦截拼错的字段。若多个模型遵循相同规范，可以让它们继承同一个已配置的基类。

`Field(strict=True)` 只影响页数。若整个入口都有更严格的要求，还可使用 `model_validate(data, strict=True)`。注意输入形式，严格校验 Python 字典时，日期字段需要 `date` 实例，而对 JSON 文本做严格校验时可以接受符合规范的日期字符串。JSON 自身没有日期类型。

::: details PyCharm 小练习 · 把可用和不可用的文档混在一起
在 `e04a_nested.py` 的末尾追加下列代码。先写出预期路径，再运行。

```python
rows = [{"title": "甲", "pages": 1}, {"title": "乙", "pages": True}]
try:
    ImportBatch.model_validate({"day": "2026-03-01", "items": rows})
except ValidationError as exc:
    print(exc.errors()[0]["loc"])
```

结果是 `('items', 1, 'pages')`。本例整批模型构造失败。若产品允许部分成功，应在入口先校验批次公共字段，再对每份文档单独校验并收集错误，不能无提示地丢掉坏行。
:::

延伸阅读 · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/)

::: details 自测 · 删掉 source 字段定义末尾的 = None，最初的输入还能通过吗？
不能。`str | None` 允许显式提交空值，默认值决定能否省略。删掉默认值后，第一份字典缺少 `source`，会直接在第一个调用处报 `missing`。
:::

## 自己动手

在 PyCharm 的 `e04_models.py` 中给第一个 `model_validate` 打断点，单步查看 `doc`。切换严格模式前，把第一份成功样例的 `"3"` 换为 `3`，让程序能走到后续实验。

只对页数开启严格模式，比较整数 `3`、字符串 `"3"` 和布尔值 `True`。记得把测试输入放进捕获块。

::: details 展开参考解法与验收结果
将页数改为 `pages: int = Field(ge=1, strict=True)`。三个输入里只有真正的整数 3 可以通过。将 `strict=True` 放到模型配置上会扩大影响范围，对其它字段也生效。
:::

延伸阅读 · [Pydantic 字段](https://docs.pydantic.dev/latest/concepts/fields/) · [按显式设置的字段导出](https://docs.pydantic.dev/latest/concepts/serialization/#excluding-and-including-fields-based-on-their-value)
