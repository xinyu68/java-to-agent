# 条件、循环与真值

批量导入时跳过空标题，保留原始行号，只取前两份有效文档。这个任务可以一次练习条件判断、遍历和提前退出。

## 先判断一条记录

```python
title = "  草稿  ".strip()
if not title:
    print("空标题")
elif title == "草稿":
    print("暂不发布")
else:
    print("可以检索")
```

`elif` 相当于 Java 的 `else if`，三条分支只执行第一个命中的。这里输出“暂不发布”。逻辑与、或、非分别写成 `and`、`or`、`not`，比较范围可以直接写 `1 <= limit <= 50`。

集合已知时用 `for item in items` 逐项取值。重复次数要由运行结果决定时用 `while`。试着在脚本里追加以下代码，观察为何不会陷入死循环。

```python
pages = 3
while pages > 0:
    print("剩余页数", pages)
    pages -= 1
```

`pages` 从 3 降到 0，最后一次判断失败，输出依次为 3、2、1。调试时可以把断点打在 `while` 行，这个条件总共会判断四次。

## 从集合直接拿元素

<<< @/../examples/basics/b05_flow.py [basics/b05_flow.py]

用一张表追踪循环。行号来自原始数据，收录数量只统计有效标题。

| 行号 | 清理后的标题 | 动作 | 已收录的行号 |
|---|---|---|---|
| 1 | 入门 | 追加 | 1 |
| 2 | 空串 | `continue` | 1 |
| 3 | 接口 | 追加，达到上限，`break` | 1、3 |
| 4 | 部署 | 没进入本轮 | 1、3 |

签名里的 `list[tuple[int, str]]` 可以从内往外读。每条结果是一对“数字行号、字符串标题”，外面再用列表保持顺序。

`enumerate(titles, start=1)` 每次给出行号和元素。循环头直接把二元组拆给两个名字。跳过第二行时，第三行还能保留原始行号。结果为 `[(1, '入门'), (3, '接口')]`。

`continue` 结束本轮，`break` 退出当前循环，`return` 离开整个函数。需要循环固定次数时可用 `range(3)`，它只产生 0、1、2。与切片一样，右端点不包含在内。

## 空值并不都表示缺省

Python 在 `if` 中会把 `None`、数值零、空字符串、空容器判断为假。`"   "` 和 `"false"` 都是非空字符串，判断为真，前者需要先 `strip()`。

```python
limit = 0
print(limit or 10)                         # 10
print(10 if limit is None else limit)      # 0
```

当 0 的业务含义是“本次不返回文档”时，`or 10` 会悄悄把它改掉。另一个常用写法是 `raw is not None and raw.strip()`，短路机制能避免给 `None` 调字符串方法。

::: details 自测 · 如果先做 titles[:2] 再过滤，结果是否相同？
不同。切片先拿到“入门”和空白行，过滤后只剩一条。要取两条有效标题，应在追加成功后判断数量。这个顺序也影响接口分页。
:::

## 自己动手

在 `basics/b05_flow.py` 的 `rows.append` 和 `break` 处打断点，比较两处的命中次数和 `line` 的值。

增加一个过滤规则，标题以 `#` 开头时视为注释。用 `[" #略", "A", "", "B"]` 验证。

::: details 展开参考解法与验收结果
将判断改成 `if not title or title.startswith("#"):`。先清理空格。限制为 2 时应得到 `[(2, 'A'), (4, 'B')]`，限制为 0 时应得到空列表。
:::

延伸阅读 · [流程控制](https://docs.python.org/zh-cn/3.12/tutorial/controlflow.html)
