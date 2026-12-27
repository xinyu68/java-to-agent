# 用 PyCharm 定位导入故障

三个文件的第一行在编辑器里看起来分别是 `# API`、`# SQL` 和 `# SDK`。第一份和第三份正常，第二份却报“首行需要一级标题”。负责导入的同事重新敲了一遍标题，发回来还是报错。到底是哪一个字符不对？

## 先把失败的那一份找出来

下面用三段字节代表磁盘里读到的原始内容。`b` 开头的是字节串，`\xef` 这样的写法表示一个十六进制值为 `ef` 的字节。`enumerate(samples, 1)` 从 1 开始给样本编号，变量 `line` 代表第几份文件。

```python
def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


samples = [b"# API", b"\xef\xbb\xbf# SQL", b"# SDK"]
for line, raw in enumerate(samples, 1):
    text = raw.decode("utf-8")
    try:
        title, _ = parse(text)
        print(title)
    except ValueError as exc:
        print("失败", line, exc)
```

```text
API
失败 2 首行需要一级标题
SDK
```

能看到 SDK，说明上一次解析失败被循环里的 `except` 接住了。能看到“首行需要一级标题”，说明第二份文件已经成功解码，随后才被 `parse` 拒绝。现在要看的正是两步之间的 `text`。

## 用条件断点停在第二份输入

断点是调试器暂停执行的位置。一般的行断点会停在该行即将执行时。对同一个循环，只关心其中一份数据，还可以给断点加一个条件。

在 PyCharm 里，对上面这段程序的一次调试会经过以下几个位置。整段代码就是一个独立的 Python 文件。行号旁的空白处可以设置红色断点，右键断点的 **Condition** 可以填写条件，文件的 **Debug** 入口会启动调试。

| 停在哪里 | 调试窗口里能看到什么 | 这时还不知道什么 |
|---|---|---|
| `title, _ = parse(text)`，条件是 `line == 2` | `raw` 和 `text` 已有值，`line` 是 2 | 这一轮尚未给 `title` 赋值，窗口里的 API 来自上一轮 |
| **Step Into** 进入 `parse` | 参数 `text` 就是刚才的字符串 | 刚进入函数时还没有 `first` |
| **Step Over** 执行拆分和清理，停在 `if` | `first.startswith("# ")` 为 `False` | 需要继续查为什么前缀不匹配 |
| 沿异常处理回到调用方 | `except` 分支打印第二份失败 | 循环仍会继续到第三份 |

**Evaluate Expression** 可以在当前停下的位置求表达式的值。`repr(text)` 会把隐藏字符显示成转义形式，`ord(text[0])` 给出首字符的 Unicode 编号。`raw[:3]` 则取原始字节的前三个，用 `hex(" ")` 分隔显示。这里两份样本都非空，取下标 0 是安全的。

下面把同一组观察值直接打印出来，就能对照调试器里的结果。

```python
for raw in [b"# API", b"\xef\xbb\xbf# SQL"]:
    text = raw.decode("utf-8")
    print(raw[:3].hex(" "))
    print(repr(text), len(text), ord(text[0]), text.startswith("# "))
```

```text
23 20 41
'# API' 5 35 True
ef bb bf
'\ufeff# SQL' 6 65279 False
```

`#` 的编号是 35。第二份的首字符却是 65279，写成 Unicode 码位就是 `U+FEFF`。磁盘里的 `ef bb bf` 三个字节被普通 UTF-8 解码成了这**一个**字符，所以长度从肉眼以为的 5 变成了 6。编辑器通常不把它显示在标题前面。

调试窗口求值也会执行 Python 代码。这里查看已经读到的值就够了。像 `file.read()` 这样的表达式会移动读取位置，可能把正在追查的现场改掉。

## 用 utf-8-sig 处理文件开头的 BOM

这种文件开头的字节序标记叫 BOM（Byte Order Mark）。在 UTF-8 文件里，它起到标识编码的作用。对约定使用 UTF-8 的文档，Python 的 `utf-8-sig` 解码器会跳过文件起始的 UTF-8 BOM，没有标记的文档仍会正常解码。`lstrip()` 默认清理空白，`U+FEFF` 不属于它会清理的空白字符。

```python
raw = b"\xef\xbb\xbf# SQL"
print(repr(raw.decode("utf-8").lstrip()))
print(repr(raw.decode("utf-8-sig")))
print(repr(b"# API".decode("utf-8-sig")))
print(repr(b"# A\xef\xbb\xbfB".decode("utf-8-sig")))
```

```text
'\ufeff# SQL'
'# SQL'
'# API'
'# A\ufeffB'
```

最后一行的标记出现在中间，仍然保留。给整个字符串做全局替换会连正文里的字符也删掉。只在文件入口按编码约定解码，后面的标题判断就可以保持原样。

## 解码成功和标题合格是两件事

最初的代码把 `decode` 放在 `try` 之前。如果中间那份文件只有一个非法字节 `0xff`，即便用了 `utf-8-sig`，仍然会在进入 `try` 之前抛出 `UnicodeDecodeError`。这次最后一份就读不到了。

下面把解码和解析分成两个小步骤。第一步失败后，`continue` 直接进入下一轮。第二步的 `else` 只会在 `try` 中的解析正常完成时运行。列表 `entered` 记录确实走到了 `parse` 的样本序号，相当于把该行断点的每次命中都记了下来。

<<< @/../examples/engineering/e14_trace.py [engineering/e14_trace.py]

```text
[(1, 'A'), (2, '解码失败'), (3, 'B')]
进入解析器的序号 [1, 3]
[(1, '标题错误'), (2, 'C')]
进入解析器的序号 [1, 2]
[(1, '解码失败'), (2, 'C')]
进入解析器的序号 [2]
```

第一批的 1 和 3 都进入了解析器，因此带 BOM 和不带 BOM 的标题都能读到。第二批的 `b"body"` 能解码，到了标题检查才失败。第三批的 `b"\xff"` 连字符串都没得到，只有编号 2 会进入解析器。两批看起来都失败一份，真正出问题的位置却相差一步。

这里尤其容易误读变量。调试器停在第一批第二份的 `continue` 上时，`text` 可能还显示 `'# A'`。因为右边的 `decode` 抛错，本轮赋值没有发生。另一个容易误用的做法是 `errors="ignore"`，它会丢掉坏字节，让空字符串进入解析器，反而把编码故障记成了标题故障。

为了便于观察，上面把正常标题和错误提示放在同一个位置。真有一篇文档就叫“解码失败”，光看这两个字无法准确统计。下一章[代码质量与批量文档导入](./quality)会把成功文档和失败记录分别保存。

延伸阅读 · [PyCharm 断点](https://www.jetbrains.com/help/pycharm/using-breakpoints.html) · [求值与观察表达式](https://www.jetbrains.com/help/pycharm/evaluating-expressions.html) · [Python 的 UTF-8 与 BOM](https://docs.python.org/zh-cn/3.12/library/codecs.html#encodings.utf_8_sig)
