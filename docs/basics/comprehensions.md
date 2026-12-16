# 推导式与数据转换

接口返回三条文档，需要筛掉草稿、提取标题，再建立按编号查询的映射。Java Stream 中的 `filter`、`map`、`collect`，在 Python 中经常能用一个推导式表达。

## 先写循环，再缩短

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

## 什么时候保留循环

同一编号遇到两次时，字典推导式会保留最后一次的值。如果必须报告冲突，保留 `for` 并检查重复更清楚。涉及文件写入、日志、多个异常分支时也优先用显式循环。

一个容易漏掉的错误是 `[[]] * 3`。三项引用同一个列表，对其中一项 `append` 会影响另外两项。改成 `[[] for _ in range(3)]` 才会创建三个独立容器。

## 自己动手

只保留已发布且标题包含“检”的记录。随后用普通循环复写，检查两者结果相同。

::: details 展开参考解法与验收结果
条件写作 `if doc["published"] and "检" in doc["title"]`。普通循环先建空列表，每次条件成立就追加标题。最后用 `assert result == ["检索"]` 验证。
:::

延伸阅读 · [列表推导式](https://docs.python.org/zh-cn/3.12/tutorial/datastructures.html#list-comprehensions)
