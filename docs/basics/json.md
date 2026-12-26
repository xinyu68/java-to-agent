# JSON 读写与文件更新

网页需要一条文档记录，Python 里已经有了一个字典。把字典打印到屏幕上，看起来和前端要的 JSON 很像。它们能直接互换吗？

## 看起来相似，类型不同

JSON 是一种用文本表达数据的格式。字典是 Python 程序正在使用的对象。标准库 `json` 提供了两个相反的操作。

- `json.dumps(doc)` 把对象写成 JSON 字符串，叫作**序列化**。
- `json.loads(text)` 从 JSON 字符串还原出 Python 的值，叫作**反序列化**。

下面的 `ensure_ascii=False` 让中文直接显示出来。先看引号、布尔值和空值有什么变化。

在 PyCharm 中，保存例子的文件可以叫 `read_doc.py`。如果叫 `json.py`，`import json` 可能会导入[同名的本地文件](./modules)，随后找不到 `dumps` 方法。

```python
import json

doc = {"标题": "接口", "公开": True, "备注": None}
text = json.dumps(doc, ensure_ascii=False)
print(doc)
print(text)
print(type(text))
saved = json.loads(text)
print(saved["标题"])
print(saved == doc)
```

```text
{'标题': '接口', '公开': True, '备注': None}
{"标题": "接口", "公开": true, "备注": null}
<class 'str'>
接口
True
```

第二行的键和字符串用了双引号，`True` 和 `None` 变成了 `true` 和 `null`。虽然它仍然长得像一个字典，第三行却说明 `text` 是 `str`。最后两行能按键读取标题、比较内容，是因为前面已经完成解析。

| Python 里的值 | 写成 JSON | 读回 Python |
|---|---|---|
| `"接口"` | `"接口"` | 字符串 |
| `7`、`1.5` | `7`、`1.5` | 整数、浮点数 |
| `True`、`False`、`None` | `true`、`false`、`null` | 布尔值、`None` |
| 列表、元组 | 数组 `[...]` | 列表 |
| 字符串键的字典 | 对象 `{...}` | 字典 |

这里的相等比较成立，有个前提，数据经过往返转换后仍能保持原来的类型。元组会读成列表，整数键写入 JSON 对象后也会变成字符串键。

```python
import json

original = {7: ("DB", "AI")}
text = json.dumps(original)
print(text)
result = json.loads(text)
print(result["7"])
print(result == original)
```

```text
{"7": ["DB", "AI"]}
['DB', 'AI']
False
```

## 从一段原文得到 JSON

沿用上一页的文档。输入里两个连续的 `\n` 把标题和正文隔开。`indent=2` 表示按层级缩进两个空格，方便人阅读。

```python
import json

text = "# 接口规范\n\n使用 HTTP 传输 JSON。\n"
first, separator, body = text.partition("\n")
doc = {
    "title": first.removeprefix("# ").strip(),
    "body": body.strip(),
    "source": "guide.md",
}
print(json.dumps(doc, ensure_ascii=False, indent=2))
```

```text
{
  "title": "接口规范",
  "body": "使用 HTTP 传输 JSON。",
  "source": "guide.md"
}
```

`partition` 只在第一个换行处分割。`body` 开头还剩一个换行，`strip()` 把它和结尾的换行一起去掉。这里假定原文格式正确，缺标记和空标题的处理见[文档解析规则](./collections#rule)。

## 分清四种转换 {#four}

`dumps` 和 `loads` 最后的字母 `s` 可以用来联想字符串。去掉它，`dump` 和 `load` 直接与已经打开的文件对象配合。

| 目的 | 在内存里处理文本 | 直接读写文件 |
|---|---|---|
| 把字典写出去 | `text = json.dumps(doc)` | `json.dump(doc, f)` |
| 把内容读回来 | `doc = json.loads(text)` | `doc = json.load(f)` |

下面在[临时目录](./files)里创建一个真实文件。第一个 `with path.open` 负责写，退出后文件已关闭。第二个重新打开同一路径，从头读回。

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    path = Path(folder) / "index.json"
    doc = {"title": "接口"}
    with path.open("w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    with path.open(encoding="utf-8") as f:
        saved = json.load(f)
    print(saved["title"])
    print(saved == doc)
```

```text
接口
True
```

`ensure_ascii=False` 决定中文是否写成转义序列，`encoding="utf-8"` 决定实际写到磁盘上的字节。两份 JSON 文本即使中文显示方式不同，读回的字符串也可以相同。

### 多做一次 dumps 会发生什么

```python
import json

text = json.dumps({"id": 7})
twice = json.dumps(text)
print(text)
print(twice)
print(type(json.loads(twice)))
```

```text
{"id": 7}
"{\"id\": 7}"
<class 'str'>
```

第一次编码的输入是字典，第二次的输入已经是一段文字。第二次编码又给整段文字加了一层引号，里面的引号需要转义。此时只做一次 `loads`，拿到的仍是字符串。接收 Python 对象并自动帮忙编码的接口，通常直接传字典即可。

## 文件找到了，内容为什么还是读不出来

文件要先被打开，里面的字节需要按正确编码解码，得到的文字还要符合 JSON 格式。出错的位置能说明是哪一步出了问题。

| 异常 | 已经做到哪一步 | 常见原因 |
|---|---|---|
| `FileNotFoundError` | 正在打开路径 | 相对路径的起点不对 |
| `UnicodeDecodeError` | 已经在读字节 | 编码不符或字节被截断 |
| `json.JSONDecodeError` | 已经读到文字 | 多余逗号、缺引号或内容不完整 |

下面的第二行有一个键，冒号后面直接出现了结束括号。`JSONDecodeError` 上的 `lineno`、`colno` 分别记录解析器发现问题的行号和列号。

```python
import json

text = '{\n"id": }'
try:
    json.loads(text)
except json.JSONDecodeError as error:
    print(error.lineno, error.colno)
    print(error.msg)
```

```text
2 7
Expecting value
```

第二行 `"id": }` 的第 7 个字符是 `}`。解析器在这里需要一个值，所以报出 `Expecting value`。位置指向发现问题的地方，漏掉的值应该出现在它前面。

## 为什么一次失败的保存会清空原文件 {#replace}

磁盘里已有标题 A，准备写入标题 B 和一个标签。标签经过集合去重，结果是 `{"DB"}`。标准库的 JSON 编码器默认不能直接写集合。

下面的例子只操作临时文件。在写新内容之前先看文件大小，`path.stat().st_size` 读到的是字节数。

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    path = Path(folder) / "index.json"
    path.write_text('{"title": "A"}', encoding="utf-8")
    record = {"title": "B", "tags": {"DB"}}
    try:
        with path.open("w", encoding="utf-8") as f:
            print(path.stat().st_size)
            json.dump(record, f)
    except TypeError:
        print("集合不能直接保存")
    text = path.read_text(encoding="utf-8")
    print(text == '{"title": "A"}')
```

```text
0
集合不能直接保存
False
```

第一行的 `0` 最关键。`json.dump` 还没执行，`"w"` 模式已经清空了原文件。编码器可能先写了一部分内容才遇到集合。`with` 负责关闭文件，`except` 负责处理错误，两者都不能还原 A。

如果先用 `json.dumps` 完成编码，就能在接触原文件之前发现集合问题。即使编码成功，写入途中仍有可能失败。更稳妥的更新顺序是先写一份新文件，成功关闭之后再替换原路径。

### 保存 A、尝试更新、再成功保存 B

下面的 `save_index` 把整个过程放在一起。它使用的几个名字可以先单独看。

- `NamedTemporaryFile` 创建一个名字不重复的临时文件。`dir=target.parent` 让它与目标处在同一目录。`delete=False` 让它在关闭后仍然存在，以便替换。
- `pending` 记住尚未替换的临时路径。`pending.replace(target)` 成功后，目标位置就是新文件。
- `finally` 在成功和异常时都会执行。`unlink(missing_ok=True)` 删除遗留的临时文件，路径已经不存在也不会因此报错。
- `target: Path`、`record: dict` 是参数的类型提示，`-> None` 表示这个函数不靠返回值传递数据。保存失败时，异常会传给调用方。

::: details 完整代码和结果 · 两次保存之间读取原文件
`# region` 和 `# endregion` 是给编辑器标记折叠区域的注释，Python 会跳过它们。`save_index` 定义保存过程，下面的[入口判断](./modules)负责准备数据并调用它。

<<< @/../examples/basics/b12_replace.py [basics/b12_replace.py]

```text
标签无法写入 JSON
{'title': 'A'}
[]
{'title': 'B', 'tags': ['DB']}
```

`list(path.parent.glob("*.tmp"))` 把目录里后缀为 `.tmp` 的路径收集成列表。这行在外层临时目录退出之前就执行，所以 `[]` 说明保存函数已经清理掉失败的那一份。
:::

| 时刻 | 原路径能读到什么 | 临时文件 |
|---|---|---|
| 第一次保存成功 | A | 已替换到目标位置 |
| 正在把 B 写进临时文件 | A | 可能只有部分内容 |
| 集合引发 `TypeError` | A | 由 `finally` 删除 |
| 标签改用列表，成功替换 | B，标签为 `["DB"]` | 已替换到目标位置 |

先关文件再替换，也避免了 Windows 上仍打开的文件句柄妨碍移动。这个方案假设目标目录存在且允许清理。多个写入者覆盖彼此、进程强制终止、断电后数据是否已经持久化，仍然需要单独考虑。

配套工程的 `basics/b12_files.py` 从随附的 `data/guide.md` 读取原文，完成标题提取和 JSON 往返。这里的代码已经给出了每一步的输入和结果。下一页看另一种文件格式，[CSV 表格里有逗号和换行怎么办](./csv)。

延伸查阅 · [Python 3.12 JSON](https://docs.python.org/zh-cn/3.12/library/json.html) · [临时文件](https://docs.python.org/zh-cn/3.12/library/tempfile.html#tempfile.NamedTemporaryFile) · [替换路径](https://docs.python.org/zh-cn/3.12/library/pathlib.html#pathlib.Path.replace)
