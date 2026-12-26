# 字符串常用方法与格式化

屏幕上两个标题都像“接口说明”，程序比较时却得到 `False`。有时原因很简单，复制过来的标题前面多了一个空格。怎样看出差别，又怎样把空格去掉？

## 点号和括号怎么读

前面用过 `len(title)`，把标题交给 `len`，得到长度。去掉两端空白的写法是 `title.strip()`。这里的 `strip` 是字符串提供的**方法**。

从左往右读，`title` 是要处理的文字，点号表示找它身上的方法，`strip` 是方法名，最后的 `()` 表示调用。括号里没写东西，说明这次不用再提供其他信息。

<<< @/../examples/basics/b06_methods.py#strip [basics/b06_methods.py]

```text
[  接口  说明  ]
[接口  说明]
```

方括号是打印时加上去的。第一行里，括号和文字之间各有两个空格。第二行里，两端的空格消失了，“接口”和“说明”之间仍有两个空格。

**字符串的内容不能原地修改。** `title.strip()` 返回处理后的值，赋值让 `clean` 记住它。原来的 `title` 依然指向带空格的文字。

```python
title = " 目录 "
title.strip()
print(title == "目录")
title = title.strip()
print(title == "目录")
```

```text
False
True
```

第二行也做了清理，只是结果没被保存。第四行先用旧值算出 `"目录"`，再让名字 `title` 指向这个结果。Java 的 `String` 也有这个特点。

### 只清理左边或右边

`lstrip()` 只去左边的空白，`rstrip()` 只去右边的空白。为了看清字符串的边界，这次用 Python 自带的 `repr`。`repr(文字)` 会给出适合检查内容的写法，打印时连引号也能看到。

<<< @/../examples/basics/b06_methods.py#sides [basics/b06_methods.py]

```text
'目录  '
'  目录'
'目录'
```

第一行的两个空格在右引号前，第二行在左引号后。这里的单引号是 `repr` 显示的边界。默认清理的空白还包括制表符、换行等，下一节例子里会用到的 `#` 并不在其中。

## 去掉固定前缀和后缀

标题 `"# 目录 #"` 的两端各有一个标记。`removeprefix("# ")` 检查开头是否恰好是井号加一个空格，匹配时删掉这整段一次。`removesuffix(" #")` 对末尾做同样的事。

`strip("# ")` 的含义不同。它从两端往里看，只要遇到井号或空格就继续去掉，遇到别的字符就停。

<<< @/../examples/basics/b06_methods.py#prefix [basics/b06_methods.py]

```text
目录 #
# 目录
目录
 目录
```

前三行都从同一个原始标题开始。第四行的原文只有一个前导空格，开头没有井号，`removeprefix` 就把原值返回。**需要判断标记是否真的出现过**时，可以用下面的 `startswith`。

## 找到关键词之后，需要知道什么

只关心有没有“接口”，直接写 `"接口" in title`。需要知道它出现在开头还是结尾，可以用 `startswith` 和 `endswith`。这三种写法返回的都是布尔值。

要知道出现了几次，用 `count`。它只计算互不重叠的匹配，所以 `"aaa".count("aa")` 的结果是 `1`。要知道第一次从哪里开始，用 `find`。括号里还能多放一个起始位置，和要找的文字之间用逗号分隔。

<<< @/../examples/basics/b06_methods.py#search [basics/b06_methods.py]

```text
True
True
True
2
0
5
-1
```

| 字符 | 接 | 口 | 设 | 计 | 与 | 接 | 口 | 测 | 试 |
|---|---|---|---|---|---|---|---|---|---|
| 下标 | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |

`find("接口")` 在第一个位置就找到了，结果是 `0`。`find("接口", 1)` 跳过下标 0，从“口”开始找，第二个“接”在原文的下标 5。找不到“缓存”时返回 `-1`。

### 找到第一个字，条件却没成立

在 `if` 里，数字 `0` 会当成假，`-1` 会当成真。直接把 `find` 返回的位置当条件，正好会看错这两种情况。下面两种写法都能判断标题是否包含“接口”，即使它恰好位于下标 0。只判断开头用 `startswith`。

```python
title = "接口设计"
if "接口" in title:
    print("包含接口")
position = title.find("接口")
if position != -1:
    print("起始位置", position)
```

```text
包含接口
起始位置 0
```

还有个写法 `title.index("接口")`，找到时也返回位置。没有匹配时，`index` 会抛出 `ValueError`，程序会在这里中断，除非另有代码处理这个错误。允许查不到时，`in` 或 `find` 更方便。

## 替换全部，还是只替换一次

`replace` 的前两个参数依次是旧文字、新文字。第三个参数可省略，写上时表示从左往右最多替换几次。

<<< @/../examples/basics/b06_methods.py#replace [basics/b06_methods.py]

```text
API设计与API测试
API设计与接口测试
接口设计与接口测试
```

第一行替换了两处，第二行只替换了标题开头那一处。第三行再次看到原始标题，这和前面 `strip` 的行为一致。

## 忽略文件名的大小写

`Guide.MD` 与 `guide.md` 的结尾大小写不同。检查文件扩展名时，可以先用 `lower()` 得到小写版本，再用 `endswith` 判断。对应的大写方法叫 `upper()`。

<<< @/../examples/basics/b06_methods.py#case [basics/b06_methods.py]

```text
False
guide.md
True
GUIDE.MD
Guide.MD
```

这里保留了原文件名用于显示，只有比较时用小写版本。两步也可以连着写成 `name.lower().endswith(".md")`。先得到 `"guide.md"`，再对这段文字调用 `endswith`。

::: details 还有一个相似的方法 casefold()
做跨语言的大小写无关比较时，可以对两边都用 `casefold()`。例如 `"Straße".lower()` 得到 `"straße"`，而 `"Straße".casefold()` 得到 `"strasse"`，能与 `"STRASSE".casefold()` 匹配。只处理英文扩展名时，`lower()` 已经够用。
:::

## 用 f 字符串把值放进句子

标题和页数通常来自不同的变量。引号前加上字母 `f`，就可以在文字中间写 `{变量名}`。执行到这一行时，Python 会把花括号里的值放到这个位置。这样的写法叫 **f 字符串**。

<<< @/../examples/basics/b06_methods.py#format [basics/b06_methods.py]

```text
《接口设计》共 5 页
还有 3 页
```

第一句里，`title` 是字符串，`pages` 是整数，放进句子时都能直接显示。第二句先计算 `5 - 2`，再把 `3` 放在“还有”和“页”之间。省掉前面的 `f`，`"{pages}"` 就只是一段包含花括号的普通文字。

### 想显示两位小数

打印了 3 页中的 2 页，百分数有许多位小数。`{percent:.2f}` 中，冒号左边是要显示的值，右边是显示格式。`.2f` 表示按固定小数格式显示两位小数，`.0f` 表示显示到整数位。

<<< @/../examples/basics/b06_methods.py#progress [basics/b06_methods.py]

```text
进度 66.67%
进度 67%
66.66666666666666
```

百分数由 `done / total * 100` 算出。花括号外面的 `%` 是普通文字。前两行按各自的格式舍入，最后一行直接打印变量，仍然能看到原来的精度。

一段文字还可以拆成多个部分。下一页先认识能按顺序装下多个值的[列表](./lists)，再用它理解[拆分与拼接](./encoding)。

延伸查阅 · [Python 3.12 字符串方法](https://docs.python.org/zh-cn/3.12/library/stdtypes.html#string-methods) · [格式化字符串字面值](https://docs.python.org/zh-cn/3.12/tutorial/inputoutput.html#formatted-string-literals)
