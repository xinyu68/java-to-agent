# 字符串、编码与切片

一份 Markdown 从上传接口进来时是字节，检索需要文本，返回列表时又需要摘要。这里完成第一次真实的文档转换。

## 字节到文本

`str` 表示 Unicode 文本，`bytes` 表示原始字节。`encode("utf-8")` 把文本编码为字节，`decode("utf-8")` 做反向转换。例如 `len("中")` 为 1，`len("中".encode("utf-8"))` 为 3。上传大小限制通常按字节，摘要长度可以按字符。对字节直接切片可能截断一个汉字。

<<< @/../examples/basics/b06_strings.py [basics/b06_strings.py]

```text
接口规范 · 支持分页查询
17 43
```

第二行分别是文本长度和 UTF-8 字节数。原文有 13 个汉字，加上井号、空格、回车、换行 4 个字符。13 × 3 + 4 = 43 字节。读入时还没删除标题和换行，所以计数包括它们。

`partition("\n")` 把输入从第一个换行处分成三段。下面用 `repr` 的表示法把不可见字符标出来。

```text [变量值]
heading   = '# 接口规范\r'
separator = '\n'
body      = '支持分页查询与排序'
```

移除前缀并清理首尾空白后，标题末尾的回车也消失了。正文取前六个字符，停在“询”。

## 三个容易出错的边界

- `partition("\n")` 无论找到与否都返回三个值。只有一行时，后两项都是空串。用 `split("\n")` 解包到两个变量，行数变化就会报错。
- `removeprefix("# ")` 精确移除前缀一次。`strip("# ")` 会从两端连续去掉参数中的任意字符，可能破坏正文中的标记。
- `body[:6]` 从第 0 项取到第 6 项之前。长度不足时取到末尾，`body[6]` 则可能触发 `IndexError`。负索引 `-1` 表示最后一项。

`f"{title} · {preview}"` 会把表达式的值插入字符串。运行后应看到标题“接口规范”和预览“支持分页查询”。如果标题末尾残留 `\r`，检查输入换行符和 `strip` 的顺序。

::: details 自测 · "中A" 的前两个字符和它的 UTF-8 前两个字节一样吗？
`"中A"[:2]` 是完整的“中A”。UTF-8 中第一个汉字就需要 3 个字节，只取前两个字节再按 UTF-8 解码会触发 `UnicodeDecodeError`。
:::

## 自己动手

用 PyCharm 打开 `basics/b06_strings.py`，在 `partition` 后检查 `repr(heading)`。把换行从 `\r\n` 改成 `\n` 再运行，第二行会变成 `16 42`。

仅当正文超过 6 个字符时才追加省略号，分别用空正文、6 个字和 7 个字验证。

::: details 展开参考解法与验收结果
```python
content = body.strip()
preview = content[:6] + ("…" if len(content) > 6 else "")
```

试一下 `"1234567"`，得到 `123456…`。截取发生在解码之后。如果收到带 BOM 的 UTF-8 文件，可在边界使用 `utf-8-sig` 解码。
:::

延伸阅读 · [文本序列](https://docs.python.org/zh-cn/3.12/library/stdtypes.html#text-sequence-type-str)
