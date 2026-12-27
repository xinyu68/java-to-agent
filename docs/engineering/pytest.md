# pytest、夹具与参数化

文档导入时，第一行 `# 指南` 是标题，下面的文字是正文。只写了标题、还没写正文的草稿，也应该能导入。今天看到程序打印 `('指南', '')` 很放心。过几天有人收紧了校验，悄悄把这类草稿也挡住了，谁会提醒我们？

可以把期望结果也写进 Python，让程序每次运行时自己比较。先看最小的一次比较。

## 一条 assert 在检查什么

`assert` 读作“断言”。后面跟一个条件。正常运行 Python 时，条件成立就继续，条件不成立就在这一行抛出 `AssertionError`。所以通过时，`assert` 自己不会打印任何东西。

```python
title = "# 指南".removeprefix("# ")
assert title == "指南"
print("标题通过检查")
```

```text
标题通过检查
```

这段检查有个缺口。`"指南".removeprefix("# ")` 也会得到 `"指南"`。原文根本没有标题标记，结果仍能通过。测试得同时说明哪些文档需要接受、哪些需要拒绝。

下面用一个短函数代表实际解析器。`partition("\n")` 按第一个换行符拆成三段，分别是换行前的部分、分隔符、剩余内容。中间那段用 `_` 接住，表示以后用不到。找不到换行时，后两段都是空字符串。`strip()` 清理两端的空白，正文内部保持原样。

```python
def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


print(parse("# 指南\n说明"))
print(parse("# 指南"))
try:
    parse("指南")
except ValueError as exc:
    print(exc)
```

```text
('指南', '说明')
('指南', '')
首行需要一级标题
```

函数里用 `raise ValueError` 拒绝坏输入。测试里用 `assert` 检查函数兑现了约定。两者用途不同。Python 在优化模式下可能省略 `assert`，所以不能靠它拦截真实上传的非法文档。

## 谁来调用测试函数

**pytest** 是一个测试工具。它会寻找符合命名规则的文件和函数，逐个调用，再把通过和失败的情况列出来。例如 `test_draft.py` 里的 `test_only_title`，文件名和函数名都以 `test_` 开头。

下面是整份 `test_draft.py`。这里关心的是解析草稿，测试直接比较返回的整个元组。少拆出一个字段、两项顺序反了，或者正文从空字符串变成 `None`，比较都会失败。

```python
def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


def test_only_title():
    assert parse("# 指南") == ("指南", "")
```

```text
1 passed
```

明明没有调用 `test_only_title()`，怎么有一条结果？pytest 负责调用。直接把它当普通脚本运行，只会定义两个函数，什么也不会打印。后面每份测试文件都独立运行，展示的是 pytest 的结果摘要，省去了进度和耗时。

::: details 在 PyCharm 里运行单份测试文件
当前项目解释器的 **Python Packages** 里需要有 `pytest`。在 **Settings** 搜索 **Default test runner**，选择 **pytest**。用测试文件左侧的运行图标或右键文件选 **Run pytest**，就能在结果树看到测试名字。文件名用 `test_draft.py` 这类名字，`pytest.py` 会和安装的包重名。

选中单个函数运行，结果只包含这一个函数对应的用例。下一节起有些函数会对应多个用例。整页的测试文件互不依赖，不需要拼在一起。
:::

## pytest.raises 与参数化，抛了异常为什么测试通过

空字符串、没有标记的普通正文、只有空格的标题都应该被拒绝。这里出现两个 pytest 写法。

- `with pytest.raises(ValueError, match="一级标题")` 表示期待缩进块抛出 `ValueError`，消息还要匹配“一级标题”这个正则表达式。这里用普通文字，包含这几个字就满足条件。只有调用解析器的那一行放在块里，可以确定异常来自哪里。
- `@pytest.mark.parametrize("text", [...])` 是个装饰器，告诉 pytest 把列表里的值依次传给紧跟着的函数。引号里的 `"text"` 和函数参数 `text` 对应。pytest 会给每个值单独记一条结果。

完整的 `test_titles.py` 如下。

```python
import pytest


def parse(text: str) -> tuple[str, str]:
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


@pytest.mark.parametrize("text", ["", "普通正文", "#   "])
def test_bad_title(text):
    with pytest.raises(ValueError, match="一级标题"):
        parse(text)
```

```text
3 passed
```

前两个输入连 `# ` 前缀都没有。第三个有前缀，去掉前缀和两端空白后却只剩空字符串。这个例子专门检查 `or not title` 这一半条件。

如果解析器只检查前缀，前两条仍会通过，第三条会报告 `DID NOT RAISE`。意思是本来应该抛出异常，结果函数正常返回了。如果仍然抛出 `ValueError`，消息却变成“无法解析”，就会在 `match` 那一步失败。只有提示文字也属于约定时，才值得把它写进断言。

## tmp_path 夹具怎样隔离文件

还有两类文档内容相同，换行方式不同。`\n` 是一个换行字符，`\r\n` 是回车和换行两个字符。文件读进 Python 后，两者会有什么区别？

pytest 可以在调用测试前准备好需要的资源。这种安排叫**夹具**（fixture）。内置的 `tmp_path` 夹具提供一个临时目录，类型是 `pathlib.Path`。测试函数的参数写成 `tmp_path`，pytest 就会按名字把目录传进来。每条用例各有自己的目录，所以都写 `guide.md` 也不会互相覆盖。

`test_files.py` 中的另一个参数 `separator` 来自装饰器。先把字符串用 `encode` 编成字节，再用 `write_bytes` 原样写入，避免写入时平台又替换换行。接着才按文本读取。

```python
import pytest


@pytest.mark.parametrize("separator", ["\n", "\r\n"])
def test_read_file(tmp_path, separator):
    source = tmp_path / "guide.md"
    raw = "# 指南" + separator + "说明"
    source.write_bytes(raw.encode("utf-8"))

    assert source.read_text(encoding="utf-8") == "# 指南\n说明"
```

```text
2 passed
```

两条输入都读到了同一个字符串。默认的 `read_text` 会把 `\r\n` 和单独的 `\r` 统一读成 `\n`。如果直接调用函数传字符串，就没有经过这个步骤。

## 五条都通过，正文里的换行还在吗

把前三条坏标题和两条文件用例放在一起，一共有五条。但“指南”和“说明”之间的换行会被 `partition` 拆走，正文只剩两个字。无论中间有没有转换换行，拿到的正文都是“说明”。要看清差异，正文里还需要**第二处换行**。

下面是一份完整的 `test_e12_reading.py`。前两个测试函数检查五种输入，文件用例还把读出的内容交给了解析器。第三个函数把同一份两行正文沿三条路径送进去。

<<< @/../examples/engineering/test_e12_reading.py [engineering/test_e12_reading.py]

```text
6 passed
```

最后一个函数只有一条用例，里面有三个断言。第一个断言失败时，这条用例就停在第一行，后两条断言不会执行。pytest 统计的是用例数，不能靠数 `assert` 得出通过数。

| 传给解析器的来源 | 解析前的字符串 | 返回的正文 | 正文字符数 |
|---|---|---|---|
| 原始字符串 | `'# A\r\n甲\r\n乙'` | `'甲\r\n乙'` | 4 |
| 文件按文本读 | `'# A\n甲\n乙'` | `'甲\n乙'` | 3 |
| 读字节再解码 | `'# A\r\n甲\r\n乙'` | `'甲\r\n乙'` | 4 |

第一条路径中，`partition("\n")` 切出的首段其实是 `"# A\r"`，`strip()` 清除了标题末尾的回车。正文里夹在甲乙之间的回车则保留了下来。

如果误以为三次结果完全相同，pytest 比较元组时可能提示 `At index 1 diff`。下标从 0 开始，1 指向正文。先看 `repr` 展示的控制字符，再沿着表格向左找，差异在进入解析器之前就已经出现了。要让用户下载原文件，还得另存原始字节，解析后的标题和正文已经不包含最初的标记和首尾空白。

## 同样的结果，过程也正确吗

假设用[上一章的队列](./queue)读三份新文档，只有编号 2 首次读取超时。最后三份都成功，仍有两种可能。程序只重读了 2，或者把全部文档又读了一遍。光断言结果字典无法发现多余请求。这里需要能记录调用过程的工具。

下一章的 [Mock 与外部依赖](./mock)会用一份完整的异步测试展示如何同时验证结果和调用次数。实际工程里，文本规则可以直接传字符串，文件行为交给临时目录，调度行为用可控的读取函数，只有需要验证连接和真实字节流时才启动[回环服务](./network)。

延伸阅读 · [pytest 断言和预期异常](https://docs.pytest.org/en/stable/how-to/assert.html) · [参数化](https://docs.pytest.org/en/stable/how-to/parametrize.html) · [tmp_path](https://docs.pytest.org/en/stable/how-to/tmp_path.html) · [Python 文本换行](https://docs.python.org/zh-cn/3.12/library/functions.html#open) · [PyCharm 的 pytest 支持](https://www.jetbrains.com/help/pycharm/pytest.html)
