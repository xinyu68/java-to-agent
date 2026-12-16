# 用 PyCharm 定位导入故障

一份看起来以 `#` 开头的文档被导入器拒绝了。下面的实验固定复现这一次故障，目标是找出输入进入解析器时到底发生了什么。

## 两个看起来相同的开头

解析器只检查首行是否以 `"# "` 开头，以及标题去掉空白后是否还有内容。第二份样本在 `#` 前多了三个字节，它们会解码成一个肉眼不容易看见的字符。

::: details 查看本页用到的 parse 实现
<<< @/../examples/engineering/importer/parser.py [importer/parser.py]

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
:::

<<< @/../examples/engineering/e14_debug.py [engineering/e14_debug.py]

1. 先 Run。你会看到第 2 行失败和两个成功标题。现在到 `title, _ = parse(text)` 那行打断点。
2. 右键断点，Condition 填 `line == 2`。Debug 后只在第 2 份输入停下，使用 Evaluate Expression 分别求值 `repr(text)`、`len(text)` 和 `ord(text[0])`。
3. 用 Step Into 进入 `parse`，看 `first.startswith("# ")`。按 Step Out 回到调用方，检查异常来自哪里。
4. 第一个字符应为 65279，即 `U+FEFF`。这是有些 UTF-8 文件开头的字节顺序标记 BOM。它占据了原本应该属于 `#` 的位置。

## 修复放在数据进入的地方

对已知 UTF-8 的文件，`raw.decode("utf-8-sig")` 能处理有或没有开头 BOM 的输入。只用 `strip()` 不能保证去除 BOM。不要用 `errors="ignore"` 跳过未知字节，否则破损输入可能悄悄变成另一份内容。

::: details 自测 · 如果在解码后写 text.lstrip()，第二份一定能通过吗？
这份样本仍会失败。`U+FEFF` 不属于 Python 默认清理的空白字符。按文件约定在解码时处理 BOM，就能让解析器继续专注于标题语法。
:::

## 自己动手

在 PyCharm 打开 `e14_debug.py` 的副本，先按上面的条件断点记录一次 `repr(text)`，改完后用相同表达式复查。

在自己的练习副本中修改一处解码逻辑，使三份样本都通过。再追加 `b"\xff"`，判断错误发生在解析前还是解析后。

::: details 展开参考解法与验收结果
用 `text = raw.decode("utf-8-sig")`。原先三个标题依次为 API、SQL、SDK。追加的字节在解码时引发 `UnicodeDecodeError`，还没有进入 `parse`。批处理时把读取也包含在每份文件的异常处理范围内。
:::

延伸阅读 · [PyCharm 断点](https://www.jetbrains.com/help/pycharm/using-breakpoints.html)
