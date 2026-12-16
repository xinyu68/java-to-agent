# 推导式与数据转换

接口返回三条文档，需要筛掉草稿、提取标题，再建立按编号查询的映射。Java Stream 中的 `filter`、`map`、`collect`，在 Python 中经常能用一个推导式表达。

## 先写循环，再缩短

假设接口返回三条记录，按顺序分别是已发布的“检索”、未发布的“草稿”、已发布的“部署”。下面先按 Java 增强 for 循环的思路写出筛选过程。

```python
docs = [
    {"title": "检索", "published": True},
    {"title": "草稿", "published": False},
    {"title": "部署", "published": True},
]
titles = []
for doc in docs:
    if doc["published"]:
        titles.append(doc["title"])

print(titles)
```

列表依次变成 `["检索"]`、`["检索"]`、`["检索", "部署"]`。把 `append` 的实参放到左边，后面依次写循环和条件，就得到下面的 `titles` 那一行。示例还为每条记录增加了编号。

::: code-group

<<< @/../examples/basics/b13_comprehensions.py [basics/b13_comprehensions.py]

```java [Java 8 · 筛选标题]
List<String> titles = docs.stream()
    .filter(Document::isPublished)
    .map(Document::getTitle)
    .collect(Collectors.toList());
```

:::

把列表推导式读成“对每个 doc，若已发布，就取标题”。方括号生成列表，花括号里有键值对就生成字典，只有表达式则生成集合。圆括号包裹的生成器表达式可以交给 `sum` 逐个消费。

```text
['检索', '部署'] {1: '检索', 3: '部署'}
4
```

编号 2 的记录没通过判断，所以没有读取它的标题来构造结果。`sum` 收到的是两个标题各自的长度 2 和 2。这里的 4 表示总字符数，记录数是 2。

## 什么时候保留循环

同一编号遇到两次时，字典推导式会保留最后一次的值。如果必须报告冲突，保留 `for` 并检查重复更清楚。涉及文件写入、日志、多个异常分支时也优先用显式循环。

一个容易漏掉的错误是 `[[]] * 3`。三项引用同一个列表，对其中一项 `append` 会影响另外两项。改成 `[[] for _ in range(3)]` 才会创建三个独立容器。

::: details 自测 · 如果未发布的第 2 条没有 title 键，推导式会抛 KeyError 吗？
不会。每轮先执行 `if doc["published"]`，条件为真时才求左侧的 `doc["title"]`。如果缺的是 `published`，条件本身就会报错。
:::

## 自己动手

打开 `basics/b13_comprehensions.py`。把普通循环放到推导式旁边，给两份结果起不同的名字，用 `assert` 比对。

只保留已发布且标题包含“检”的记录。随后用普通循环复写，检查两者结果相同。

::: details 展开参考解法与验收结果
条件写作 `if doc["published"] and "检" in doc["title"]`。普通循环先建空列表，每次条件成立就追加标题。最后用 `assert result == ["检索"]` 验证。
:::

延伸阅读 · [列表推导式](https://docs.python.org/zh-cn/3.12/tutorial/datastructures.html#list-comprehensions)
