# 使用 AI Coding 完成一次需求迭代

值班同事反馈「系统上有很多正常订单。我想一页只看一笔金额不符的单子，翻页时别把正常单也算进去」。我们把这个需求交给编程助手试一次。最终工程已经支持它，练习时从下面的旧实现开始。

## 先写明什么不能变

在 10:20 导入 `reconcile/sample.csv` 后，REC-018 和 REC-102 都为 `amount`，分差分别为 1000 和 500。按订单号升序返回。未传状态时维持原来的完整列表，筛选没有命中时返回空数组。不得因为增加查询条件而改变已授权的数据范围。

```python
def old_page(rows, offset, limit):
    return rows[offset:offset + limit]
```

如果只说「帮我加状态筛选」，很容易得到这样一段看似合理的代码。

```python
def candidate(rows, offset, limit, status=""):
    page = rows[offset:offset + limit]
    return [x for x in page if not status or x["status"] == status]
```

先手算下面三个输入。第一页 1 条、第二页 1 条、第一页 10 条，哪一个最能暴露问题？

| 订单 | 状态 | 在完整列表中的位置 |
|---|---|---:|
| REC-017 | matched | 0 |
| REC-018 | amount | 1 |
| REC-102 | amount | 2 |

`limit=10` 的测试可能通过。`limit=1` 的第一页为空，第二页返回本该在第一页的订单。候选实现在全量列表中定位，再丢弃不匹配的元素。业务需要的是先缩小结果集，再确定页的位置。

## 交给 Codex 的最小任务说明

```text [任务单]
只修改练习副本的分页函数及对应测试。
输入已按订单编号升序排列，且已按当前身份过滤。保留原顺序。
新增可选 status，默认空字符串与旧调用等价。
offset 表示筛选结果中要跳过的条数，limit 表示最多返回条数。
请先给出能证明旧实现失败的测试，再修改实现。
不可更改扣减金额、排查状态、身份过滤或已存在的断言。
交付时说明验证了哪些输入，哪些情况尚未执行。
```

这里明确了排序、过滤、分页三者的关系。原始参数保持位置兼容，新增的可选参数放到最后。一旦改变参数顺序，之前的调用即使还能执行，也可能返回不同数据。

## PyCharm 动手 · 先跑红，再改绿

把 `candidate` 和下方测试放到一个独立文件。右键运行，确认第一条筛选断言失败后再交给助手。自己保管最后一条反例，等收到补丁再补上。

```python
data = [{"id": "017", "status": "matched"},
        {"id": "018", "status": "amount"},
        {"id": "102", "status": "amount"}]
assert candidate(data, 0, 1) == data[:1]
assert candidate(data, 0, 1, "amount") == data[1:2]
assert candidate(data, 1, 1, "amount") == data[2:]
assert candidate(data, 2, 1, "amount") == []
assert candidate(data, 0, 1, "duplicate") == []
```

::: details 参考实现和实际接口
```python
def candidate(rows, offset, limit, status=""):
    selected = [r for r in rows if not status or r["status"] == status]
    return selected[offset:offset + limit]
```

以下接口对 `offset`、`limit` 另做输入范围校验。自己写的函数不负责这一层。

<<< @/../examples/reconcile/app.py#query [reconcile/app.py]

在 `tests/test_reconcile_api.py` 中右键运行 `test_import_and_filter`，验证重复导入不增加行数、第二页只返回 500 分差额的 REC-102。测试还要检查其他租户的订单没有出现在数据源中。
:::

## 把审查结论留给下一个人

记录原始错误、最小反例、改动位置和仍有的限制。当前实现每次读出可见流水，按订单分组后再筛选，适合小型课堂数据。若扩大到百万行，分页不会自动减少分组的成本。可把已核对状态做成带批次号的投影，再按租户、批次、状态、订单号建立查询路径。

::: details 自测 · 用 SQL 下推筛选时能先过滤业务侧流水吗
不能。订单状态来自两侧共同核对。先把没匹配的业务行删掉会改变原本的分差。可以下推可信的租户与时间条件，再基于核对结果过滤状态。用老版本测试和一组反例检查优化前后是否语义等价。
:::

**项目交付与独立开发验收 · 30 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
