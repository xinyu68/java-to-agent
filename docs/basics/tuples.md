# 元组与解包

[上一章](./lists)筛掉了空白标题，留下 `["入门", "接口", "部署"]`。“接口”现在排第二，可原文里第二行是空的，“接口”在第三行。假如点击标题要跳回原文，光靠筛选后的顺序就找不到正确的行了。

一种简单的做法是连同行号一起保存。用 `(3, "接口")` 表示一条记录，第一项放原行号，第二项放清理好的标题。这样的一组值叫作**元组**（`tuple`）。

## 用位置读一条记录

元组可以像列表一样用 `len` 取长度，用方括号取某个位置的值。创建时通常用圆括号把各项围起来，项与项之间用英文逗号隔开。

<<< @/../examples/basics/b07_tuples.py#pair [basics/b07_tuples.py]

```text
(3, '接口')
2
3
接口
```

这里有两个容易混在一起的数字。`row[0]` 里的 0 是**元组里第一个位置的索引**，取出来的 3 是**标题在原文中的行号**。下一个位置 `row[1]` 放的是标题本身。

列表能追加、删除、替换元素，元组创建后就不能再做这几件事。比如 `row[1] = "接口说明"` 会报 `TypeError`。如果要用新标题表示这条记录，可以写 `row = (3, "接口说明")`，让 `row` 指向新元组。

## 只有一个元素，逗号写在哪里

数学表达式里的圆括号也能用来分组，例如 `(1 + 2) * 3`。Python 怎么知道 `(3)` 表示一个数，还是一个只有一项的元组？关键在逗号。

<<< @/../examples/basics/b07_tuples.py#comma [basics/b07_tuples.py]

```text
(3, '接口')
3
(3,)
()
```

- `point = 3, "接口"` 把两个值组成一个元组。写成 `point = (3, "接口")` 更容易看清它们属于一组。
- `(3)` 只是把数字 3 括了起来，结果仍然是整数。
- `(3,)` 才是只有一项的元组。末尾的逗号不能省。
- `()` 表示空元组，里面没有元素。

`print((3,))` 有两层圆括号。外层属于 `print`，里面的 `(3,)` 才是要打印的值。

## 给每个位置起个名字

如果一段代码反复写 `row[0]` 和 `row[1]`，读到后面还得倒回去看哪个位置是行号。Python 可以在一次赋值中把各项按顺序交给不同的变量，这叫作**解包**。

<<< @/../examples/basics/b07_tuples.py#unpack [basics/b07_tuples.py]

```text
3
接口
```

在这个例子里，`line, title = row` 的效果和先写 `line = row[0]` 再写 `title = row[1]` 一样。Python 只按顺序分配值。如果左边写成 `title, line`，`title` 就会拿到数字 3。

普通解包要求左右两边数量相同。列表也能解包，规则一样。

| 写法 | 结果 |
|---|---|
| `line, title = [3, "接口"]` | 正好两项，分别交给 `line` 和 `title` |
| `line, title = (3,)` | 少了一项，报 `ValueError: not enough values to unpack` |
| `line, title = (3, "接口", "草稿")` | 多了一项，报 `ValueError: too many values to unpack` |

### 为什么一行就能交换两个值

有时左右两边都写了逗号。读这行代码时，先看等号右边。

<<< @/../examples/basics/b07_tuples.py#swap [basics/b07_tuples.py]

```text
接口 入门
```

执行 `left, right = right, left` 时，先把右边两个旧值按顺序取出来，得到 `"接口"` 和 `"入门"`。随后左边的 `left` 接收“接口”，`right` 接收“入门”。如果分成 `left = right` 和 `right = left` 两次赋值，第一步就会覆盖原来的“入门”，最后两边都会是“接口”。

## 在 for 循环里逐条解包

现在有两条记录，可以用外层列表保存它们。列表决定有几条记录，每个元组保存其中一条的行号和标题。

在 `for line, title in rows` 里，`for` 每次从 `rows` 取出一个元组，随后立即把它解包给 `line` 和 `title`。

<<< @/../examples/basics/b07_tuples.py#rows [basics/b07_tuples.py]

```text
(3, '接口')
第 1 行 入门
第 3 行 接口
```

第一行输出来自 `print(rows[1])`，外层索引 1 取出整条记录。循环从头开始，第一轮取出 `(1, "入门")`，第二轮取出 `(3, "接口")`。每次进入循环体，两个变量都已经有了这一轮的值。

## 原始数据只有标题，行号从哪里来

Python 内置的 `enumerate` 可以在遍历时给每一项附上一个编号。先用一个变量 `pair` 接收每一轮的完整结果，就能看清它交给 `for` 的是什么。

<<< @/../examples/basics/b07_tuples.py#numbered [basics/b07_tuples.py]

```text
(0, '入门')
(1, '接口')
```

每次得到的恰好是一个二元组，第一项是编号，第二项是原来的值。默认从 0 编号，和列表索引一致。

原文的行号通常从 1 开始。调用 `enumerate` 时可以写 `start=1`，把 1 传给名叫 `start` 的参数。这种写法叫作**关键字参数**。它只指定起始编号，依然从第一个标题开始读。

<<< @/../examples/basics/b07_tuples.py#start [basics/b07_tuples.py]

```text
1 入门
2 接口
```

现在第一轮产生 `(1, "入门")`，再由 `line, title` 解包。`line` 直接拿到了行号，省去了另外维护计数变量的步骤。

## 保留前两条有效标题和原行号

原始列表有四行，第二行只有空格。这里需要区分两种数量。

- `line` 表示已经读到了原文的第几行，空白行也占一个行号。
- `len(rows)` 表示已经收下多少条有效记录，空白行不算。

`rows.append((line, title))` 也有两层括号。里面先组成一条记录 `(line, title)`，外面的 `append(...)` 再把这**一条**记录加入列表。

<<< @/../examples/basics/b07_tuples.py#kept [basics/b07_tuples.py]

```text
[(1, '入门'), (3, '接口')]
```

| 原行号 | `raw.strip()` 得到的标题 | 这一轮做了什么 | 已收下几条 |
|---|---|---|---|
| 1 | `"入门"` | 加入 `(1, "入门")` | 1 |
| 2 | `""` | `if not title` 成立，`continue` 跳到下一轮 | 1 |
| 3 | `"接口"` | 加入 `(3, "接口")`，数量达到 2，`break` 结束循环 | 2 |
| 4 | 没有读到 | 循环已经结束 | 2 |

如果一开始就用 `titles[:2]`，拿到的只有“入门”和一个空格，清理后只剩一条。如果先筛掉空行再用 `enumerate`，“接口”就会被重新编号为 2。这里先给原文编号，收够两条才停，所以“接口”保留了行号 3。

::: details 元组不能替换元素，里面的列表还能追加吗？
一条记录也可以保存行号和一组标签。`row[1]` 取出第二项，得到的是一个列表。随后 `append` 在这个列表上增加一个标签。

<<< @/../examples/basics/b07_tuples.py#mutable [basics/b07_tuples.py]

```text
(3, ['Java', 'API'])
```

元组的第二个位置一直指向同一个列表，变化发生在列表内部。若写 `row[1] = ["Java", "API"]`，就等于要把这个位置换成另一个列表，会报 `TypeError`。
:::

如果原文是一整段文字，怎样把它拆成一行行标题？[下一章](./encoding)会用字符串的 `split`、`join` 和 `partition` 介绍拆分与拼接，前面学到的列表和元组都会派上用场。

延伸阅读 · [Python 3.12 元组和序列](https://docs.python.org/zh-cn/3.12/tutorial/datastructures.html#tuples-and-sequences) · [内置函数 enumerate](https://docs.python.org/zh-cn/3.12/library/functions.html#enumerate)
