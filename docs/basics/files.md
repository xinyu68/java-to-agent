# 路径、文件与 JSON

把 Markdown 里的标题和正文变成一条 JSON 记录，既要处理文件位置，也要处理数据格式。先让输入留在内存里，看清每次转换的结果。

## 从一段原文得到 JSON

下面的 `text` 就是后面 `guide.md` 样本的内容。`\n\n` 把标题和段落隔开，最后一个 `\n` 是文件末尾的换行。

```python
import json

text = "# 接口规范\n\n使用 HTTP 传输 JSON。接口查询支持分页。\n"
first, _, body = text.partition("\n")
doc = {
    "title": first.removeprefix("# ").strip(),
    "body": body.strip(),
}
encoded = json.dumps(doc, ensure_ascii=False, indent=2)
print(encoded)
print(json.loads(encoded) == doc)
```

```text
{
  "title": "接口规范",
  "body": "使用 HTTP 传输 JSON。接口查询支持分页。"
}
True
```

`partition` 只切开第一个换行，`_` 接收不再使用的分隔符。正文开头还剩一个换行，`strip()` 会把它和结尾换行一起移除。`encoded` 的类型是 `str`，最后一行先把它解析回字典，才能比较内容。

下面的工程版把输入换成真实文件，并在字典里多保存一个 `source` 字段。

## 选择文件路径的基准

`Path("data")` 相对于进程的工作目录。`Path(__file__).resolve().parent` 来自当前模块的位置。下方示例用后者寻找随代码分发的样本。`/` 在 Path 对象上负责拼接路径，换盘符和操作系统后仍能使用。

<<< @/../examples/basics/b12_files.py [basics/b12_files.py]

示例在临时目录写回，离开 `with` 后自动清理。想看实际文件，在 `saved = ...` 处打断点，看 `output` 的值。在两个不同的工作目录运行，应得到完全相同的记录。

## 分清四种转换

| 内存与文件之间 | 内存与文本之间 |
|---|---|
| `json.dump(data, file)` 写入已打开的文件 | `json.dumps(data)` 返回字符串 |
| `json.load(file)` 从文件读取 | `json.loads(text)` 从字符串解析 |

`ensure_ascii=False` 保留可读的中文，`encoding="utf-8"` 控制实际字节编码。二者作用不同。文本文件读不出来先检查 `UnicodeDecodeError`，内容读出但 JSON 格式坏了看 `JSONDecodeError`，路径错误看 `FileNotFoundError`。

## 一个常见的覆盖事故

`open("index.json", "w")` 会先清空已有文件。如果序列化中途失败，之前的索引也丢了。对需要保留的数据，先写同一目录下的临时文件，写完关闭后再替换目标文件。多进程同时写时还要解决并发访问，后面会换成数据库。

## 一份带中文、逗号和换行的 CSV

把下面的表格当成另一个系统的导出文件。第一条标题包含逗号，第二条标题跨越两行。表头占第一行，第三条记录的时间有问题。

```text [docs.csv]
id,title,created
007,"用户,指南",2026-03-01T10:00:00+08:00
008,"上篇
下篇",2026-03-01T03:00:00Z
009,草稿,待确认
```

有的工具会在 UTF-8 文件开头加三个标记字节，称为 BOM。用普通 UTF-8 解码时会多出一个不可见字符。先在内存里定位这种表头错位。

```python
data = "id,title".encode("utf-8-sig")
print(data[:3])
print(repr(data.decode("utf-8").split(",")[0]))
print(repr(data.decode("utf-8-sig").split(",")[0]))
```

```text
b'\xef\xbb\xbf'
'\ufeffid'
'id'
```

`utf-8-sig` 读取时会跳过开头的 UTF-8 BOM，也能读取没有 BOM 的 UTF-8。它不能自动识别其他编码。若来源约定 GB18030，读取时按约定指定编码。随手加上 `errors="ignore"` 会悄悄丢失字节，可能把两个原本不同的编号读成同一个值。

## 大文件按记录处理

在 PyCharm 运行 `basics/b12_csv.py`。它在临时目录生成上面的完整样本，处理完自动清理。

<<< @/../examples/basics/b12_csv.py [basics/b12_csv.py]

```text
007 '用户,指南' 2026-03-01T02:00:00+00:00
008 '上篇\n下篇' 2026-03-01T03:00:00+00:00
检查结束行 5
(2, 1)
```

- `newline=""` 让 CSV 解析器处理换行。`DictReader` 按表头生成字典，自动识别引号内的逗号与换行。手写 `line.split(",")` 在第一条就会错列。表头按约定检查，避免列名重复时覆盖数据。
- 列数不足时，缺失的值默认是 `None`。列数过多时，多余字段默认归入键 `None`。本例拒绝这两类记录。空字符串仍是字符串，必填列还需独立的非空规则。
- 每次只处理一条逻辑记录并更新计数。多行标题通过 `repr` 展示为 `\n`。`reader.line_num` 是已经消耗的物理行数，因而坏记录结束在第 5 行。时间转换细节见[文本清洗与日期时间处理](./clean-time)。
- 直接迭代文件适用于每行一条记录的纯文本。CSV 应迭代解析器。两者都要避免先调用 `read_text()`、`readlines()` 或 `list(reader)`。若要落库，可累计固定条数再写出，同时限制单条记录大小。

::: details 自测 · 将最后一条改成未闭合的引号，能继续当成普通坏日期跳过吗？
本例启用 `strict=True`，未闭合的引号在读取记录时会触发 `csv.Error`，甚至会把后续行当作同一字段。此处循环体还没有拿到 `row`，里面的 `except ValueError` 无法接住。应在文件级别记录解析错误并停止该文件，避免以不确定的边界继续导入。
:::

[CSV 文件读写与换行规则](https://docs.python.org/zh-cn/3.12/library/csv.html)

::: details 自测 · 已经得到 JSON 文本，再调用一次 dumps，随后 loads 一次会得到字典吗？
会得到字符串。第二次编码给原文加了一层引号并转义内部引号，一次解码只剥去这一层。传给 HTTP 客户端的 `json=` 参数通常应该是原始字典。
:::

## 自己动手

在 PyCharm 中打开 `basics/b12_files.py`，从 `source` 跟到 `saved`。若是从空目录练习，可以直接用上面的 `text` 手工创建 `data/guide.md`。

读取 `data` 下所有 Markdown，按文件名排序，只打印每篇的标题。再刻意把 `json.loads` 的参数换成 `"{"` 看报错内容。

::: details 展开参考解法与验收结果
```python
for path in sorted(source.parent.glob("*.md")):
    first = path.read_text(encoding="utf-8").partition("\n")[0]
    print(first.removeprefix("# ").strip())
```

样例按顺序显示“接口规范”和“数据库索引”。捕获 `json.JSONDecodeError as exc` 时可以打印 `exc.lineno` 和 `exc.colno`，帮助定位损坏的位置。
:::

延伸阅读 · [读写文件和 JSON](https://docs.python.org/zh-cn/3.12/tutorial/inputoutput.html#reading-and-writing-files)
