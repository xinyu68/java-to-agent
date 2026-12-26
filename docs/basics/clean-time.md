# 正则表达式与文本清洗

一条历史记录里有编号 `DOC-007`。现在要解决两个很像的问题。

- 一段留言里提到了哪些文档？
- 用户填写的整个编号合格吗？

`"请看 DOC-007"` 中确实提到了文档，但把这句话填进编号栏，应该判为不合格。两种场景可以用同一条规则，区别在于**到哪里去匹配**。

## 从固定文字到一条规则

如果只找已经知道的 `"DOC-007"`，用 `in` 就够了。要找所有以 `DOC-` 开头、后面正好三位数字的编号，就需要描述一类文字的共同形状。这样的描述叫作**正则表达式**。Python 标准库里负责处理它的模块叫 `re`。

先读懂 `"DOC-[0-9]{3}"` 的三个部分。

| 写法 | 含义 | `DOC-007` 中对应的部分 |
|---|---|---|
| `DOC-` | 四个普通字符，逐个匹配 | `DOC-` |
| `[0-9]` | 从字符 `0` 到 `9` 中匹配一个 | 第一个 `0` |
| `{3}` | 紧挨着的前一项恰好出现三次 | 三位连起来是 `007` |

`re.fullmatch(规则, 文字)` 检查整段文字。成功时拿到一个记录了匹配内容的对象，失败时拿到 `None`。所以 `result is not None` 可以回答“整个编号是否合格”。

```python
import re

pattern = "DOC-[0-9]{3}"
codes = ["DOC-007", "DOC-7", "DOC-007x", "DOC-0070"]
for code in codes:
    result = re.fullmatch(pattern, code)
    print(code, result is not None)
```

```text
DOC-007 True
DOC-7 False
DOC-007x False
DOC-0070 False
```

第二个编号少了两位，第三个多了一个字母，第四个多了一位数字。虽然最后两个的开头都能读出 `DOC-007`，整段匹配仍然失败。

## 从一段话提取，还是校验整个字段

`re.search` 从左到右寻找第一个能匹配的片段。找到之后，`group()` 取出匹配的文字，`span()` 给出它在原文里的起止位置。这里的结束位置和[切片](./strings)一样不包含在结果中。

```python
import re

note = "见 DOC-007 和 DOC-010"
pattern = "DOC-[0-9]{3}"
found = re.search(pattern, note)
if found is not None:
    print(found.group())
    print(found.span())
    print(note[2:9])
```

```text
DOC-007
(2, 9)
DOC-007
```

“见”和后面的空格分别在位置 0、1，第一个编号从位置 2 开始，占 7 个字符。`group()` 和 `note[2:9]` 给出了同一段文字。如果留言里没有编号，`found` 是 `None`，条件分支会跳过，避免在空值上调用方法。

| 需求 | 方法 | 对 `"见 DOC-007 和 DOC-010"` 的结果 |
|---|---|---|
| 开头能否匹配 | `re.match` | 开头是“见”，得到 `None` |
| 第一个匹配在哪里 | `re.search` | 找到 `DOC-007` |
| 整个字段是否合格 | `re.fullmatch` | 还有别的文字，得到 `None` |
| 所有不重叠的匹配 | `re.findall` | 这条规则得到 `['DOC-007', 'DOC-010']` |

还有一个值得注意的边界。直接在 `"DOC-0070"` 里搜索同一条规则，前七个字符就能匹配。若业务要求编号必须单独成词，可以约定前后都要有单词边界，下一节就能看到这种写法。

## 为什么反斜杠前常有 r

普通字符串会先处理转义。`"\n"` 里只有一个换行符。引号前写 `r`，表示按原始字符串的方式读取，`r"\n"` 会保留反斜杠和字母 `n`。正则表达式经常需要把反斜杠交给 `re` 处理。

正则里的 `\b` 表示单词边界。在本例中，空格和英文字母之间有边界，连续两个数字之间没有。`findall` 会把符合要求的编号放进列表。

```python
import re

print(len("\n"), len(r"\n"))
text = "DOC-0070 DOC-008"
print(re.findall("DOC-[0-9]{3}", text))
print(re.findall(r"\bDOC-[0-9]{3}\b", text))
```

```text
1 2
['DOC-007', 'DOC-008']
['DOC-008']
```

第一条规则在 `007` 后就完成了匹配。第二条要求第三位数字后面存在边界，下一位仍是数字，因而跳过了它。对 Python 的普通 Unicode 字符串，汉字也属于单词字符，所以紧贴汉字的 `"见DOC-007"` 不符合这里的开头边界。边界规则要符合数据来源。

## 给想取出的部分起名字

现在只想取出 `007`。在正则里用圆括号圈出要保留的部分，叫作**捕获组**。`(?P<number>...)` 给这组取名 `number`，中间的内容仍然是刚才的三位数字规则。

同一条规则要用很多次时，`re.compile` 可以先把它编译成一个可重复使用的模式对象。之后写 `code.search(note)`，就不必每次都传规则了。

<<< @/../examples/basics/b12_codes.py [basics/b12_codes.py]

```text
None
DOC-007
007
['007', '010']
None
```

`group(0)` 取整段匹配，`group("number")` 只取那组三位数字。`found["number"]` 也是取同一组的写法。编号需要保留前导零，这里一直把它当成字符串处理。

为什么这次 `findall` 的结果里没有 `DOC-` 了？返回列表里的每一项取决于捕获组的个数。

| 模式 | 对 `"DOC-007"` 的 `findall` 结果 |
|---|---|
| `DOC-[0-9]{3}` | `['DOC-007']` |
| `DOC-([0-9]{3})` | `['007']` |
| `(DOC)-([0-9]{3})` | `[('DOC', '007')]` |

::: details 全角数字看起来也有三位，为什么用 [0-9]？
正则里的 `\d` 默认能匹配 Unicode 十进制数字，包括全角数字。这里与旧系统约定只接收半角数字，明确写 `[0-9]` 更准确。

```python
import re

code = "DOC-００７"
print(re.fullmatch(r"DOC-\d{3}", code) is not None)
print(re.fullmatch("DOC-[0-9]{3}", code) is not None)
```

```text
True
False
```
:::

## 只清理允许变化的字段

一批旧记录用竖线分出编号、标题和日期。标题里可能有连续空格或制表符，希望显示时只留一个空格。`re.sub(规则, 替换文字, 原文)` 会把匹配到的部分替换掉。

`\s` 表示空白字符，`+` 让前面的规则匹配连续的一次或多次。所以 `r"\s+"` 既能处理多个空格，也能处理制表符和换行符。

```python
import re

title = "  操作  指南\tFAQ "
merged = re.sub(r"\s+", " ", title)
print(repr(merged))
print(merged.strip())
print(" ".join(title.split()))
```

```text
' 操作 指南 FAQ '
操作 指南 FAQ
操作 指南 FAQ
```

`sub` 会把首尾的空白也各替换成一个空格，所以还要用 `strip()` 去掉两端的空格。如果只是把单词之间的空白压成一个空格，之前学过的 `split` 和 `join` 就能完成。

### 两条记录为什么变成了一条

```python
import re

text = "DOC-007|操作  指南\nDOC-008|索引"
print(re.sub(r"\s+", " ", text))
for line in text.splitlines():
    code, title = line.split("|")
    clean = re.sub(r"\s+", " ", title)
    print(code, clean.strip())
```

```text
DOC-007|操作 指南 DOC-008|索引
DOC-007 操作 指南
DOC-008 索引
```

第一行直接处理整批文字，把记录之间的换行也吃掉了。后面的循环先按行区分记录，再按竖线拆出两个字段，最后只清理标题。这里假设每条记录恰好有两列，字段内部没有竖线。遇到带引号、逗号和跨行内容的表格，应该按 [CSV 规则](./csv) 读取。

<a id="把时间点与日历日期分开"></a>
<a id="保留坏行的位置-继续导入"></a>

编号和标题已经能处理了。下一章给记录加上保存时间，看看[同一时刻为什么能落在两个不同日期](./dates)，以及怎样[保留出错的行号](./dates#history)。

延伸查阅 · [Python 3.12 正则表达式](https://docs.python.org/zh-cn/3.12/library/re.html) · [匹配对象](https://docs.python.org/zh-cn/3.12/library/re.html#match-objects)
