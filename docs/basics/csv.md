# CSV 表格、引号与换行

下面是两份文档的编号和标题。第一份叫“用户,指南”，第二份的标题分成上下两行。明明只有两条数据，打开文件却能看到四行文字。

```text [docs.csv]
id,title
007,"用户,指南"
008,"上篇
下篇"
```

CSV 是逗号分隔值（Comma-Separated Values）的缩写。这里第一行是**表头**，列名分别为 `id` 和 `title`。下面每份文档占一条**记录**。一条记录有两个**字段**，分别保存编号和标题。

电子表格软件显示的两条记录，其实是这样的。

| id | title |
|---|---|
| 007 | 用户,指南 |
| 008 | 上篇<br>下篇 |

## 标题里也有逗号，怎么知道在哪里分列

这份文件使用 CSV 常见的默认格式。字段之间用英文逗号分开，双引号围起来的字段里可以包含逗号和换行。作为字段边界的双引号不会成为标题的一部分。

直接用字符串的 `split(",")`，每个逗号都会切一次。Python 标准库的 `csv.reader` 理解上面的引号规则，它按记录读取，每条记录给出一个列表。

这里用 [StringIO](./files) 把一段文字当成可读取的文件。`newline=""` 让文本流保留原来的换行符，交给 CSV 解析器处理。外层用单引号写 Python 字符串，里面的双引号就是 CSV 原文的一部分。

```python
import csv
from io import StringIO

line = '007,"用户,指南"'
print(line.split(","))

with StringIO(line, newline="") as f:
    for fields in csv.reader(f):
        print(fields)
```

```text
['007', '"用户', '指南"']
['007', '用户,指南']
```

第一行是三个字符串，连两边的双引号也保留了。第二行只有两项。解析器读到第一个逗号时结束编号，读到第二个逗号时仍然在引号里面，于是把它留在标题里。

默认情况下，读到的 `"007"` 是字符串，前面的零还在。只有需要计算时才值得转成数字。像文档编号这样的标识，一旦转成 `7` 就看不出原来有几个零了。

## DictReader，按列名读取数据

`csv.reader` 按位置给出列表。文件有表头时，`csv.DictReader` 可以按列名给出[字典](./dicts)。没有另传列名时，它把第一条记录当作表头，后续每条数据都可以通过 `row["title"]` 取得标题。

```python
import csv
from io import StringIO

data = "id,title\n007,接口\n008,检索\n"
with StringIO(data, newline="") as f:
    reader = csv.DictReader(f)
    print(reader.fieldnames)
    for row in reader:
        print(row)
        print(row["title"])
```

```text
['id', 'title']
{'id': '007', 'title': '接口'}
接口
{'id': '008', 'title': '检索'}
检索
```

`reader.fieldnames` 给出列名列表。第一次读取这个属性时，解析器已经读了表头，所以循环里只看见两条数据。若文件本身没有表头，可以在创建读取器时明确写 `csv.DictReader(f, fieldnames=["id", "title"])`，这样第一条记录也会作为数据读入。

## DictWriter，标题里有双引号怎么写

反过来，把字典写成 CSV 可以用 `csv.DictWriter`。它需要一份 `fieldnames` 指定输出列的顺序。`writeheader()` 写一行表头，`writerow(...)` 写入一条数据。

下面用空的 `StringIO` 保存写入的文字。`getvalue()` 可以在关闭前取出完整内容。用 `repr` 显示它，就能分清记录末尾的换行和标题内部的换行。

```python
import csv
from io import StringIO

columns = ["id", "title"]
with StringIO(newline="") as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerow({"id": "007", "title": '看"这里"'})
    writer.writerow({"id": "008", "title": "上篇\n下篇"})
    data = f.getvalue()

print(repr(data))
with StringIO(data, newline="") as f:
    for row in csv.DictReader(f):
        print(row["id"], repr(row["title"]))
```

```text
'id,title\r\n007,"看""这里"""\r\n008,"上篇\n下篇"\r\n'
007 '看"这里"'
008 '上篇\n下篇'
```

标题 `看"这里"` 中有两个需要保留的双引号。写入时，每个双引号都写两次，整个字段外面再加一对双引号，所以最后会连着出现三个双引号。读回时，解析器把成对的双引号还原成一个。

这里默认用 `\r\n` 结束一条记录，而第二条标题里原有的 `\n` 仍在字段内部。写磁盘文件时也用 `newline=""`，可以避免文本层又对写出的换行做一次转换。

::: details 字典缺少字段或多了字段时，写入端怎样处理
`DictWriter` 默认把缺少的字段写成空字段。如果字典里多出了未在 `fieldnames` 声明的键，会抛出 `ValueError`。写入的值是 `None` 时，默认也会写成空字段。这样读回来就很难区分“没有提供值”和“本来就是空字符串”。需要保留这个区别时，写入和读取双方要提前约定表示方法。
:::

## 第一列明明叫 id，为什么拿不到

有些工具会在 UTF-8 文件开头增加三个标记字节，称为 BOM。按普通 UTF-8 解码时，开头会留下一个看不见的字符。下面用 `utf-8-sig` 编码模拟这种文件，再对比两种[解码方式](./encoding#bytes)。

```python
import csv
from io import StringIO

data = "id,title\n007,接口".encode("utf-8-sig")
print(data[:3])
for encoding in ["utf-8", "utf-8-sig"]:
    text = data.decode(encoding)
    with StringIO(text, newline="") as f:
        reader = csv.DictReader(f)
        print(repr(reader.fieldnames[0]))
        for row in reader:
            print(row.get("id", "缺少 id"))
```

```text
b'\xef\xbb\xbf'
'\ufeffid'
缺少 id
'id'
007
```

第一次得到的键是 `'\ufeffid'`，它和 `'id'` 不相等，直接访问 `row["id"]` 会报 `KeyError`。第二次读取跳过了文件开头的标记，原来的编号就能按名字取到了。

`utf-8-sig` 也能读取不带 BOM 的 UTF-8，但不能猜出其他编码。来源约定 GB18030 时，仍要按约定解码。忽略解码错误可能会悄悄丢失编号里的字符，让两条不同的编号变得相同。

## 大文件按记录处理

回到页面开头的两份文档。现在把它们写入[临时目录](./files)，然后打开刚写出的文件。这个例子不依赖已有的 `docs.csv`，离开最外层 `with` 后临时目录会自动清理。

这里有两个新名字。`strict=True` 让解析器遇到某些不符合格式的输入时直接报告错误，例如文件结束时双引号还没闭合。`reader.line_num` 表示读取当前记录时已经消耗的**物理行数**，可以定位这条记录结束在哪一行。

<<< @/../examples/basics/b12_table.py [basics/b12_table.py]

```text
['id', 'title']
2 007 '用户,指南'
4 008 '上篇\n下篇'
```

| 文件里的物理行 | 解析器看到的内容 | 读到行尾时能交出什么 |
|---|---|---|
| 1 | `id,title` | 取得两个列名 |
| 2 | `007,"用户,指南"` | 第一条记录，结束行号 2 |
| 3 | `008,"上篇` | 引号还没闭合，继续读下一行 |
| 4 | `下篇"` | 第二条记录，结束行号 4 |

第二个标题里面有一个真实的换行符。`repr` 把它显示成 `\n`，所以控制台里仍然能一行显示一条记录。

大文件可以直接用 `for row in reader` 边读边处理。直接遍历文件只会按物理行取文字，遇到跨行标题就会把原本的一条数据分成两段。先调用 `read_text()`、`readlines()` 或 `list(reader)` 又会一次收集全部内容。需要批量保存时，可以每次只累计固定条数，同时限制单条记录的大小。

## 表头重复、少一列、多一列和空字符串

如果导入格式约定只有 `id`、`title` 两列，而且顺序固定，就可以在处理第一条数据前直接比较 `reader.fieldnames` 和预期列表。表头里的重名尤其容易漏掉。字典的两个键同名时，后一个值会覆盖前一个。

```python
import csv
from io import StringIO

data = "id,title,title\n007,初稿,终稿"
with StringIO(data, newline="") as f:
    reader = csv.DictReader(f)
    print(reader.fieldnames)
    print(reader.fieldnames == ["id", "title"])
    for row in reader:
        print(row)
```

```text
['id', 'title', 'title']
False
{'id': '007', 'title': '终稿'}
```

这里为了显示覆盖结果，在比较之后继续读了一条。实际导入可以在发现表头与约定不符时停止整个文件，避免悄悄丢失“初稿”。

即使表头正确，每一条记录的字段数量也可能不同。默认的 `DictReader` 会为缺少的字段补 `None`，把多出来的字段收进一个列表，用 `None` 作为这个列表的键。两个 `None` 出现在不同的位置。

```python
import csv
from io import StringIO

data = "id,title\n007\n008,\n009,草稿,旧版\n"
with StringIO(data, newline="") as f:
    reader = csv.DictReader(f, strict=True)
    for row in reader:
        print(row)
        if None in row:
            print("多列")
        elif None in row.values():
            print("缺列")
        elif not row["title"].strip():
            print("标题为空")
```

```text
{'id': '007', 'title': None}
缺列
{'id': '008', 'title': ''}
标题为空
{'id': '009', 'title': '草稿', None: ['旧版']}
多列
```

`007` 后面没有逗号，只有一个字段。`008,` 后面虽然没有文字，逗号却分出了第二个字段，所以得到空字符串。`009` 有三个字段，第三个放在 `row[None]` 里。

这三条都成功进入了循环。`strict=True` 主要检查 CSV 格式。列数是否与表头一致、标题能不能留空，是数据接收方另外规定的要求。

## 双引号没有闭合，为什么后面一条也不见了

如果标题的起始引号一直找不到配对的结束引号，下一行也可能被当成标题的内容。文件结束时，严格模式会抛出 `csv.Error`。错误发生在读取器**取下一条记录**的过程中，所以这里把 [try 和 except](./errors) 放在整个循环外面。

```python
import csv
from io import StringIO

data = 'id,title\n007,接口\n008,"上篇\n009,草稿\n'
with StringIO(data, newline="") as f:
    reader = csv.DictReader(f, strict=True)
    try:
        for row in reader:
            print(row["id"], row["title"])
    except csv.Error:
        print("CSV 格式错误，停止读取")
```

```text
007 接口
CSV 格式错误，停止读取
```

文件第 3 行开始的标题没有闭合，第 4 行的 `009,草稿` 仍然处在引号里面。解析器无法确定新记录的边界，循环体根本没拿到编号 008 或 009。只在循环体里面捕获 `ValueError` 就处理不到这个错误。此时可以记下文件名和解析错误，停止导入这一份文件。

如果解析器已经交出了完整记录，只是某一列的内容不合格，通常可以记下这条记录的结束行号，再继续读取。下一页会用[正则表达式和文本清洗](./clean-time)检查字段内容。包含时间列的[三列 CSV 导入示例](./dates#csv-check)会进一步区分日期问题和文件格式错误。

延伸查阅 · [Python 3.12 CSV 文件读写](https://docs.python.org/zh-cn/3.12/library/csv.html) · [DictReader](https://docs.python.org/zh-cn/3.12/library/csv.html#csv.DictReader) · [DictWriter](https://docs.python.org/zh-cn/3.12/library/csv.html#csv.DictWriter)
