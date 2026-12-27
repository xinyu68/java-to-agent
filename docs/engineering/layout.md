# 包结构与职责划分

[上一篇的文档索引](../basics/document-index)要从文件里取出标题。后来又有个需求，用户粘贴一段 Markdown，也要预览标题。预览时手里已经有文字了，还需要先把它存成文件吗？

两条路径在“拿到一段字符串”这一步相遇。把这一步之后的工作交给同一个函数，文件和粘贴框就能按同一套规则识别标题。这一章先在一个文件里看懂函数，再看它搬到另一个文件后，调用方怎么找到它。全章只用 Python 3.12 自带的功能。

## 先定义模块的输入输出

我们只支持一种简单的文档格式。首行以 `# ` 开头，井号后有一个空格，去掉这个标记后还得有标题。余下的文字是正文，允许还没写。比如下面这份文档。

```text [示例文档]
# 接口规范

返回 JSON。
```

字符串里用 `\n` 表示换行。`partition("\n")` 只在**第一个**换行符处切一次，返回三个值。中间那个值就是分隔符。没有换行时，整段原文都在第一项。

```python
text = "# 接口规范\n\n返回 JSON。"
print(text.partition("\n"))
print("# 草稿".partition("\n"))
```

```text
('# 接口规范', '\n', '\n返回 JSON。')
('# 草稿', '', '')
```

第一行输出的第三项还带着一个换行。接下来用 `strip()` 清理正文两端的空白。`first, _, body` 把三个值分别交给三个变量，`_` 也是变量名，表示这里不关心分隔符本身。

## 一份可以直接读完的程序

`text: str` 表示函数接收字符串，`-> tuple[str, str]` 表示正常返回时会得到一对字符串，顺序是标题、正文。格式不对时，`raise` 抛出异常，调用方自己决定如何向用户展示。

```python
def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


for text in ("# 接口规范\n\n返回 JSON。", "# 草稿", "接口规范", "#   "):
    try:
        print(parse(text))
    except ValueError as error:
        print(error)
```

```text
('接口规范', '返回 JSON。')
('草稿', '')
首行需要一级标题
首行需要一级标题
```

最后两次看起来一样，失败的原因却不同。

| 首行 | 去前缀再清理空白 | 判断过程 |
| --- | --- | --- |
| `# 接口规范` | `'接口规范'` | 标记和标题都在 |
| `# 草稿` | `'草稿'` | 没有正文也可以 |
| `接口规范` | `'接口规范'` | `removeprefix` 找不到前缀会原样返回，所以还得用 `startswith` 检查 |
| 井号后全是空格 | `''` | 有标记，标题为空，`not title` 成立 |

这里的 `strip()` 会去掉正文开头的缩进。如果后续要原样保留代码片段，就应该约定保留原始 `body`。这也是把解析规则集中在一处的好处，两个入口会同时遵守同一份约定。

## 从一个空目录开始

Python 里，一个能被导入的 `.py` 文件就是一种**模块**。把相关模块放进同一目录，可以组成**包**。这里用带 `__init__.py` 的普通包，这个文件留空即可。

```text [同一个项目里的两个源文件和一个空文件]
demo/
├── batch.py
└── importer/
    ├── __init__.py
    └── parser.py
```

上面的单文件例子已经能独立运行。下面这两段合起来是另一份完整的例子，文件名对应上图。PyCharm 的运行入口是最外面的 `batch.py`。

**第一份文件 `importer/parser.py`** 只留下函数定义。被别的文件导入时，Python 会执行模块顶层的语句。把刚才的打印循环留在这里，每个首次导入它的程序都会意外打印那四行。

<<< @/../examples/engineering/importer/parser.py [importer/parser.py]

**第二份文件 `batch.py`** 负责准备输入和展示结果。`from importer.parser import parse` 从左往右读，先找到包 `importer`，再找到模块 `parser`，最后把函数名 `parse` 引入当前文件。函数名后面加上括号才是调用。

```python [batch.py]
from importer.parser import parse


def main():
    title, body = parse("# 接口规范\n返回 JSON。")
    print(title)
    print(body)


if __name__ == "__main__":
    main()
```

```text
接口规范
返回 JSON。
```

当 PyCharm 直接运行 `batch.py`，Python 会把这个文件里的 `__name__` 设成 `"__main__"`，所以最后一行会执行。别的文件执行 `import batch` 时，名字通常是 `"batch"`，可以取到 `batch.main`，却不会自动开始处理文档。只运行 `parser.py` 没有输出也正常，里面只有定义。

## 用入口组装流程

上面两份文件已经说明了怎样导入函数。真实入口还要做一件事，先从文件读出字符串，然后照旧交给 `parse`。配套工程里的输出是 `guide.md 接口规范 25`。最后一项是正文的字符数，空格和标点也各占一位，标题和文件名都不参与计数。

::: details 配套工程版 · 输入文件、导入位置和完整入口

下面的入口需要两份相邻的材料。`parser.py` 与上面展示的解析器相同，`guide.md` 是文档原文。配套工程已按下图放好，PyCharm 运行的是 `engineering/e01_layout.py`。单独复制入口会缺少解析模块和文档。

```text [配套工程里的相对位置]
examples/
├── basics/data/guide.md
└── engineering/
    ├── e01_layout.py
    └── importer/
        ├── __init__.py
        └── parser.py
```

```text [guide.md 的内容]
# 接口规范

使用 HTTP 传输 JSON。接口查询支持分页。
```

`__file__` 是当前脚本的文件名。`Path(__file__).resolve()` 得到它的完整位置，`parents[0]` 是所在目录 `engineering`，`parents[1]` 再向上一层到 `examples`。`/` 用来拼接路径。因此无论从哪个工作目录启动，入口都按脚本位置找同一份文档。

<<< @/../examples/engineering/e01_layout.py [engineering/e01_layout.py]

```text
guide.md 接口规范 25
```

`path.name` 只取最后的文件名。`read_text` 打开文件、解码并关闭文件，然后把字符串交给 `parse`。如果漏掉 `guide.md`，程序会停在读取那一步，解析器还没有接到任何文本。
:::

## 应当在哪一层处理错误

| 现象 | 走到了哪一步 | 从哪里查起 |
| --- | --- | --- |
| `ModuleNotFoundError: No module named 'importer'` | 连入口的第一条导入都没通过 | 看 `batch.py` 和 `importer` 是否同级，PyCharm 运行的是哪个文件 |
| `ImportError: cannot import name 'parse'` | 已经在找模块内的名字 | 看模块里有没有同名函数，是否发生了相互导入 |
| `FileNotFoundError` | 路径已拼好，没读到原文 | 对照数据文件的位置与 `parents` 的层级 |
| `ValueError: 首行需要一级标题` | 原文已交给函数 | 读取成功，入口可提示哪份文档格式不对 |

解析函数不知道文件名，这恰好让它能接受粘贴的文本。入口知道名字、来源以及失败后是否继续，适合在这里补充上下文。Java 项目里也可以把一个只接收 `String` 的解析方法同时交给 Controller 和定时任务使用。

::: details 选修 · 从平铺脚本到 src 布局

小项目可以像上面那样把包和脚本放在同一层。项目准备用作别人的依赖时，也常见下面这种布局。

```text [可安装项目的一种组织方式]
demo/
├── pyproject.toml
├── src/
│   └── importer/
│       ├── __init__.py
│       └── parser.py
└── tests/
    └── test_parser.py
```

这里 `src` 是源码根目录。项目配置好打包规则并安装到当前解释器后，使用方依然写 `from importer.parser import parse`。把文件搬到 `src` 里并不会自动完成安装。IDE 额外加入的搜索路径有时会掩盖这个问题，发布前还应确认安装后的包能被导入。

业务增多后，可以让 `service.py` 组织多个解析步骤，让 `adapters` 中的模块各自处理磁盘或网络。只要一个函数就够用时，直接像本页这样调用即可。
:::

<a id="用一个小接口倒过来控制依赖"></a>
<a id="给每个来源保留一次处理结果"></a>

入口现在只读一份文件。如果有十份文档，第三份读取失败，第十份还能不能得到结果？下一章用[读取接口与批处理](./sources)顺着四份输入看清这个选择。

延伸查阅 · [Python 3.12 的模块与包](https://docs.python.org/zh-cn/3.12/tutorial/modules.html#packages) · [PyPA 对两种布局的比较](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)
