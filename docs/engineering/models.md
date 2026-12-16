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

在第一个 `model_validate` 调用处打断点。先看输入里标题的空白和页数的引号，再按 Step Over，展开 `doc`。第一行输出应为 `检索 3 int`。在这一行后面追加以下四行，分别查看成功对象和它的两种导出形式。

```python
print(doc.title, repr(doc.source), doc.tags)
print(doc.model_dump())
print(doc.model_dump_json())
print(doc.model_fields_set)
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

## 读错误的三个字段

`loc` 是从根到错误字段的路径，`type` 是可供程序判断的错误类型，`msg` 适合临时排查。把整个错误直接写进日志可能带出原始正文，本例只展示路径和类型。

## 自己动手

只对页数开启严格模式，比较整数 `3`、字符串 `"3"` 和布尔值 `True`。记得把测试输入放进捕获块。

::: details 展开参考解法与验收结果
将页数改为 `pages: int = Field(ge=1, strict=True)`。三个输入里只有真正的整数 3 可以通过。将 `strict=True` 放到模型配置上会扩大影响范围，对其它字段也生效。
:::

延伸阅读 · [Pydantic 字段](https://docs.pydantic.dev/latest/concepts/fields/)
