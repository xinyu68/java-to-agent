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
