# 推导式与数据转换

一份目录里有三个标题，前后都夹着空格。原始标题需要保留，页面上想显示一份清理后的新列表。用前面学过的循环，把每个标题取出来，清理好，再一个个放进新列表就行。

## 先写循环，再缩短

`names` 保存原文，`titles` 从空列表开始。[`strip()`](./string-methods) 返回去掉两端空白的文字，[`append`](./lists) 把这段文字加到新列表末尾。

<<< @/../examples/basics/b13_conversions.py#loop [basics/b13_conversions.py]

```text
['入门', '检索', '部署']
```

“从已有数据中依次取值、处理、放进新列表”是个很常见的过程。Python 给它提供了一种更短的写法，叫作**列表推导式**。

方括号里先写每一项想得到什么，再写 `for name in names` 说明数据从哪里来。这里每一项都要去掉两端的空格，所以最左边写 `name.strip()`。

<<< @/../examples/basics/b13_conversions.py#convert [basics/b13_conversions.py]

```text
['入门', '检索', '部署']
[' 入门 ', '检索 ', ' 部署']
```

第一次读 `[name.strip() for name in names]`，从中间的 `for` 开始更容易。

| 对照刚才的循环 | 在推导式中看哪里 |
|---|---|
| `titles = []` | 最外面的方括号，表示创建新列表 |
| `for name in names:` | `for name in names`，按原来的顺序每次取一项 |
| `titles.append(name.strip())` | 最左边的 `name.strip()`，它的结果就是要放进去的值 |

虽然 `name.strip()` 写在前面，执行时仍然是先拿到 `name`，才能清理它。第一行输出的是新列表，第二行里原来的空格还在。

## if 写在 for 后面，决定保留哪几项

有四份文档，页数依次是 4、0、7、0。这里用 0 表示页数还没确定。要统计已经确定的页数，可以在 `for` 后面跟上条件 `if p > 0`。只有条件为真，才把左边的值放进新列表。

<<< @/../examples/basics/b13_conversions.py#filter [basics/b13_conversions.py]

```text
[4, 7]
['4 页', '7 页']
```

`[p for p in pages if p > 0]` 里有三个 `p`，都指向这一轮取到的页数。

1. `for p in pages` 逐个取出页数。
2. `if p > 0` 决定这一项要不要留下。0 在这里被跳过。
3. 最左边的 `p` 指定要放进新列表的值。这里保留页数本身。

第二个推导式再把筛过的两个数字变成文字。两步也可以合成 `[f"{p} 页" for p in pages if p > 0]`。

## if 写在 for 前面，决定每项显示什么

如果页面上必须保留四份文档的位置，未知的页数可以显示为“待定”。这时需要在两个值中选一个。

Python 用 `A if 条件 else B` 表示这种选择，叫作**条件表达式**。先看中间的条件，成立就得到左边的 `A`，否则得到右边的 `B`。熟悉 Java 的话，它对应 `条件 ? A : B`。

```python
p = 0
label = f"{p} 页" if p > 0 else "待定"
print(label)
```

```text
待定
```

把这段表达式放到推导式的 `for` 前面，每个页数就都会生成一个结果。

<<< @/../examples/basics/b13_conversions.py#choose [basics/b13_conversions.py]

```text
['4 页', '待定', '7 页', '待定']
```

| 原页数 | 后面用 `if p > 0` 过滤 | 前面用 `if ... else ...` 选择文字 |
|---|---|---|
| 4 | 保留 4 | `'4 页'` |
| 0 | 跳过 | `'待定'` |
| 7 | 保留 7 | `'7 页'` |
| 0 | 跳过 | `'待定'` |

一个容易记住的区别是，过滤可能让列表变短。只做条件选择时，输入有几项，结果就有几项。

## 筛选已发布的文档，什么时候才读取标题

一条文档用一个[字典](./dicts)表示。`published` 表示是否已发布，`title` 保存标题。第二条是草稿，连 `title` 都没有。下面用普通循环和推导式分别生成一份标题列表。

<<< @/../examples/basics/b13_conversions.py#published [basics/b13_conversions.py]

```text
['检索', '部署']
['检索', '部署']
True
```

第二条记录没有引发 `KeyError`。两种写法都会先判断 `doc["published"]`，只有通过筛选才会读取标题。这个先后顺序决定了哪些字段必须存在。

| 记录 | 先读 `published` | 再读 `title` |
|---|---|---|
| 已发布，有标题 | `True` | 取出标题 |
| 草稿，没有标题 | `False` | 跳过，读取不到这里 |
| 已发布，没有标题 | `True` | 缺少 `title`，报 `KeyError` |
| 缺少 `published` | 在判断时就报 `KeyError` | 没有执行到这一步 |

现在多一个条件，只展示已发布、标题里又包含“检”的文档。两个条件用 `and` 连接。方括号里允许分行，`#` 后面是给读者看的注释。

<<< @/../examples/basics/b13_conversions.py#keyword [basics/b13_conversions.py]

```text
['检索']
```

`and` 左边已经为假时，右边就不用再算了。这叫作**短路求值**。草稿先被 `published` 拦下，右边的 `doc["title"]` 得以跳过。若把两个条件交换，程序就会先向草稿索取它没有的标题。

## 方括号、大括号，分别生成什么

三条记录分别保存编号和标签。`for key, tag in rows` 会把每个[元组](./tuples)里的两个值拆开。只改推导式外层的括号和左边的内容，就可以回答三个不同的问题。

- `[tag ...]` 生成列表，保留原顺序和重复标签。
- `{tag ...}` 生成集合，只保留不同的标签。下面用 `sorted` 排序后再显示。
- `{key: tag ...}` 生成字典，冒号左边提供键，右边提供值。

<<< @/../examples/basics/b13_conversions.py#kinds [basics/b13_conversions.py]

```text
['DB', 'AI', 'DB']
['AI', 'DB']
{1: 'DB', 2: 'AI', 3: 'DB'}
```

第一行有三个标签，第二行只有两种。第三行用编号当键，两个 `'DB'` 对应不同的编号，所以都保留了下来。

## 什么时候保留循环

字典里的同一个键只能对应一个值。编号 7 的初稿和终稿先后出现，用字典推导式直接建立索引，后面的值会覆盖前面的值。若要保留第一份，同时记下冲突编号，普通循环能把两件事写清楚。

<<< @/../examples/basics/b13_conversions.py#conflict [basics/b13_conversions.py]

```text
{7: '终稿', 8: '目录'}
{7: '初稿', 8: '目录'}
[7]
```

第三次循环遇到 7 时，`first` 里已经有这个键。`duplicates.append(key)` 先记下 7，`continue` 再跳过这次赋值，所以“初稿”留下来了。原来[文档索引里的拒绝记录](./collections#index)也是这样收集的。

如果每一行还得写文件、记录失败原因或更新多个结果，保留普通循环更容易追踪。推导式最适合目标单一、从已有数据得到一个新容器的场景。

## 一行里有两个 for

有些标签已经按文档分成了几组，现在要把各组标签按顺序排成一列。普通循环先遍历每组，再进入这一组取标签。写成推导式时，两个 `for` 仍然按外层到内层的顺序排列。

<<< @/../examples/basics/b13_conversions.py#nested [basics/b13_conversions.py]

```text
['DB', 'AI', 'API']
['DB', 'AI', 'API']
```

第一组产生 `'DB'`、`'AI'`。第二组是空列表，内层循环一次也没有执行。第三组产生 `'API'`。最终列表里是三个标签，原来的分组边界已经消失了。

### 三个空列表，为什么加一次会出现三次

`[[]]` 是只有一项的列表，里面那一项是空列表。列表乘以 3 会把已有的元素重复三遍。如果想得到三个独立的空列表，可以让推导式每一轮都执行一次 `[]`。`_` 是一个普通变量名，习惯上用它表示这里用不到循环的编号。

<<< @/../examples/basics/b13_conversions.py#fresh [basics/b13_conversions.py]

```text
[['A'], ['A'], ['A']]
[['A'], [], []]
```

`shared` 里三个位置指向同一个内部列表。`separate` 里的三个内部列表各自创建，所以追加只影响第一个。这个区别也会出现在文档的[共享引用与拷贝](./copies)中。

## 从一批记录得到标题、索引和总字数

这次假定编号唯一。先把发布状态筛好，再分别生成列表和字典，两处都用同一批数据。内置函数 `sum` 把一组数字相加，这里用它统计所有标题的总字数。

<<< @/../examples/basics/b13_conversions.py#index [basics/b13_conversions.py]

```text
['检索', '部署']
{1: '检索', 3: '部署'}
[2, 2]
4
```

过滤后留有两条记录，原编号仍然是 1 和 3。标题各有两个字，`len(titles)` 得到标题数量 2，`sum(lengths)` 得到总字数 4。

Java Stream 里常用 `filter` 选记录、`map` 取字段，再收集结果。这里每个列表推导式执行完就已经生成了一份列表。配套工程 `basics/b13_comprehensions.py` 最后一行还用了另一种按需提供长度的写法，[生成器](./generators)会解释什么时候才计算下一项。

如果希望按照标题长度排序，`sorted` 需要知道“每一项按什么比较”。下一章会把[函数交给另一个函数](./closures)，也会讲到常见的 `lambda`。

延伸查阅 · [Python 3.12 列表推导式](https://docs.python.org/zh-cn/3.12/tutorial/datastructures.html#list-comprehensions) · [条件表达式](https://docs.python.org/zh-cn/3.12/reference/expressions.html#conditional-expressions) · [重复的列表元素](https://docs.python.org/zh-cn/3.12/library/stdtypes.html#common-sequence-operations)
