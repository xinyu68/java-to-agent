# 路径、文件与 JSON

为本地知识库读入一篇 UTF-8 文档，提取标题、正文和来源，保存为 JSON 再读回来。打开 `basics/data/guide.md`，先看看第一行是否包含 Markdown 的标题标记。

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

## 自己动手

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
