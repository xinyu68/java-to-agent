# 用 PyCharm 定位导入故障

一份看起来以 `#` 开头的文档被导入器拒绝了。下面的实验固定复现这一次故障，目标是找出输入进入解析器时到底发生了什么。

## 两个看起来相同的开头

解析器只检查首行是否以 `"# "` 开头，以及标题去掉空白后是否还有内容。三份样本的标题分别是 API、SQL、SDK。先在 PyCharm 运行 `engineering/e14_debug.py`，观察第一组实验为什么只有第二份失败。

::: details 查看本页用到的 parse 实现
<<< @/../examples/engineering/importer/parser.py [importer/parser.py]
:::

没有配套工程时，新建一个 `debug_import.py`，把上方的 `parse` 放在最前面，然后加上这个函数和一行 `reproduce()` 调用。配套文件通过 `from importer.parser import parse` 引入同一个解析器。

<<< @/../examples/engineering/e14_debug.py#reproduce [engineering/e14_debug.py]

```text
API
失败 2 首行需要一级标题
SDK
```

用 `repr` 把不可见字符显示成转义序列，就能比较两份输入的第一个字符。

| 表达式 | 第 1 份 | 第 2 份 |
|---|---|---|
| `repr(text)` | `'# API'` | `'\ufeff# SQL'` |
| `len(text)` | 5 | 6 |
| `ord(text[0])` | 35 | 65279 |
| `text.startswith("# ")` | True | False |

失败信息里的 2 来自 `enumerate(samples, 1)`，表示第二份样本。异常被捕获后循环继续，所以还能看到 SDK。

## 用条件断点验证推断

1. 在 `reproduce` 内的 `title, _ = parse(text)` 那行打断点。这里的 `line` 表示样本序号。
2. 右键断点，Condition 填 `line == 2`。Debug 后只在第 2 份输入停下，使用 Evaluate Expression 分别求值 `repr(text)`、`len(text)` 和 `ord(text[0])`。
3. 用 Step Into 进入 `parse`，看 `first.startswith("# ")`。按 Step Out 回到调用方，检查异常来自哪里。
4. 第一个字符应为 65279，即 `U+FEFF`。这是有些 UTF-8 文件开头的字节顺序标记 BOM。它占据了原本应该属于 `#` 的位置。

再向前检查一层。停在第二份样本时求值 `raw[:3].hex(" ")`，结果为 `'ef bb bf'`。`text` 已经是 Unicode 字符串，它的第一个字符是 `'\ufeff'`。前者是三个字节，后者是一个字符。只看编辑器里显示出来的标题，很容易忽略这个差别。

## 修复放在数据进入的地方

对已知 UTF-8 的文件，`raw.decode("utf-8-sig")` 能处理有或没有开头 BOM 的输入。只用 `strip()` 不能保证去除 BOM。不要用 `errors="ignore"` 跳过未知字节，否则破损输入可能悄悄变成另一份内容。

::: details 自测 · 如果在解码后写 text.lstrip()，第二份一定能通过吗？
这份样本仍会失败。`U+FEFF` 不属于 Python 默认清理的空白字符。按文件约定在解码时处理 BOM，就能让解析器继续专注于标题语法。
:::

## 一个修复，两个独立的故障

先把 `reproduce` 的解码改成 `utf-8-sig`，原来的三个标题都应通过。再用一段非法字节替换中间那份样本。此时即使解码方式正确，`decode` 仍会在进入旧版 `try` **之前**抛出异常，第三份样本没有机会运行。

练习题换一组数据，第一份带 BOM，第二份是非法字节，第三份不带 BOM。把“解码失败”和“标题错误”分别记录，只让成功解码的字符串进入 `parse`。下面这行是验收输入。

```python
samples = [b"\xef\xbb\xbf# A", b"\xff", b"# B"]
```

::: details 参考实现 · 在每份输入内部处理错误
<<< @/../examples/engineering/e14_debug.py#fixed [engineering/e14_debug.py]

独立脚本再追加 `print(read_titles(samples))`。下载包中同一文件的最后一行已包含这次调用。
:::

```text
[(1, 'A'), (2, '解码失败'), (3, 'B')]
```

在 `read_titles` 的 `parse(text)` 调用处设置普通断点，记录每次停下的 `line` 和 `repr(text)`。应该只看到 `1, '# A'` 和 `3, '# B'`。若误用了 `errors="ignore"`，第二份可能被吞成空字符串，解析器就会多执行一次，错误原因也会变成标题错误。停在 `continue` 时不要依赖旧的 `text`，解码抛错导致这一轮根本没有完成赋值。

这里用元组方便观察。真正统计时需要将成功标题和失败原因分开存放，防止把标题恰好为“解码失败”的正常文件算错。下一章的[批量文档导入](./quality)会用两个集合分别保存。

## 自己动手

在 PyCharm 打开 `e14_debug.py` 的副本，先按上面的条件断点记录一次 `repr(text)`，改完后用相同表达式复查。

用 `read_titles` 处理 `[b"body", b"# C"]`。如果把第一份换成 `b"\xff"`，两次结果和解析器调用次数分别怎么变化？

::: details 展开参考解法与验收结果
第一次得到 `[(1, "标题错误"), (2, "C")]`，命中两次。第二次得到 `[(1, "解码失败"), (2, "C")]`，仅命中一次。两组成功数相同，但应修复的输入完全不同。
:::

延伸阅读 · [PyCharm 断点](https://www.jetbrains.com/help/pycharm/using-breakpoints.html) · [Python 的 UTF-8 签名处理](https://docs.python.org/zh-cn/3.12/library/codecs.html#encodings.utf_8_sig)
