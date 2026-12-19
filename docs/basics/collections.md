# 列表、字典、元组和集合

文档列表要保持排序，按编号查询要够快，标签要去重。这三件事适合用不同容器表示。先写清楚访问方式，选择会很自然。

| Python | Java 中的相近用法 | 选用理由 |
|---|---|---|
| `list` | ArrayList | 顺序、切片、重复值 |
| `dict` | LinkedHashMap | 按键读写，保留插入顺序 |
| `set` | HashSet | 唯一性、交集、成员判断 |
| `tuple` | 固定的一组值 | 可解包，元素位置不能重新赋值 |

## 先练创建、取值和修改

```python
titles = ["索引", "检索"]
titles.append("问答")
print(titles[0], titles[-1], len(titles))

doc = {"id": 7, "title": titles[0]}
doc["title"] = "索引说明"
print("title" in doc, doc.get("owner", "未分配"))

key = ("alice", doc["id"])
owner, number = key
tags = {"Java", "DB", "Java"}
print(owner, number, sorted(tags))
```

三行结果是 `索引 问答 3`、`True 未分配`、`alice 7 ['DB', 'Java']`。列表按从零开始的下标取值，字典按键取值，`in` 用在字典上默认查键。`key` 是二元组，右侧两个元素按位置给左侧的两个变量赋值，这叫解包。

`{}` 创建空字典，空集合要用 `set()`。单元素元组要保留逗号，例如 `(7,)`。元组里的值都可哈希时，它可以作为字典键。这正适合后面用“用户和文档编号”一起定位一条记录。

## 把行记录建成索引

<<< @/../examples/basics/b07_collections.py [basics/b07_collections.py]

```text
索引 检索
['AI', 'DB', 'Java']
None
```

第一次循环时，字典只认识 7 号文档，集合里有 DB、Java。第二次加入 9 号，集合再次收到 DB，但最终只保留一个。最后调用 `by_id.get(10)` 查不到记录，所以第三行是 `None`。

`by_id[doc_id] = row` 写入键值对。相同 ID 再写一次会覆盖，所以先检查重复。`tags.update(...)` 逐个加入标签，换成 `add` 会试图把整个列表当作一个元素，导致 `unhashable type: 'list'`。展示前排序可获得可重复的结果。

## 从模型返回值取数据

取必填字段用 `row["title"]`，键缺失时的 `KeyError` 能尽早暴露契约问题。可选字段用 `row.get("tags", [])`。键存在但值为 `None` 时默认值不会生效，应决定拒绝还是专门兼容。遍历映射的键值对可用 `for key, value in by_id.items():`。

列表原地排序用 `rows.sort(key=...)`，返回值是 `None`。需要保留输入顺序就用 `sorted(rows, key=...)` 接收新列表。

## 为重复查询付一次建索引成本

假设文档编号只在租户内唯一。同一批文档会被多次查询，每次按“租户、编号”取所有版本，并保留每个编号下的导入顺序。

```python
rows = [("a", 7, "初稿"), ("b", 7, "独立版本"), ("a", 7, "修订")]
versions = {}
for tenant, number, title in rows:
    key = (tenant, number)
    versions.setdefault(key, []).append(title)

print(versions[("a", 7)])
print(versions.get(("c", 7), []))
print(len(versions))
```

```text
['初稿', '修订']
[]
2
```

第一次遇到 `("a", 7)` 时，`setdefault` 插入空列表并返回它，再由 `append` 加入标题。第二次返回已有列表。只用编号作键，会把两个租户的数据混在一起。查询不存在的编号时，`get` 使用默认值但不插入键，所以始终只有两组。实际系统还要验证请求方的租户权限。

在 CPython 中，以固定长度、哈希分布正常的键估算，`n` 是现有元素个数。

| 操作 | 常用时间估算 | 为什么 |
|---|---|---|
| `items[i]`、`items.append(x)` | O(1)、摊销 O(1) | 下标直接定位，偶尔扩容 |
| `x in items`，其中 items 是列表 | 最坏 O(n) | 缺失时要检查所有项 |
| `items.pop(0)`，其中 items 是列表 | O(n) | 后面的元素向前移动 |
| `key in versions`、`x in tags_set` | 平均 O(1) | 用哈希值定位候选位置，冲突多时会退化 |
| `sorted(items)` | 最坏 O(n log n) | 返回新的有序列表 |

若要查 `q` 次，每次扫描所有行需 O(n × q) 次比较量级的工作。一次分组后定位各组平均 O(n + q)，代价是额外存储索引。这里没有计入遍历结果的时间。一次性只读第一条匹配时，扫描也可能更合适。

## 为什么元组有时也不能当键

```python
print(hash(("a", 7)) == hash(("a", 7)))
try:
    hash(("a", [7]))
except TypeError as exc:
    print(exc)
print(len({1: "整数", True: "布尔值"}))
```

```text
True
unhashable type: 'list'
1
```

键的哈希值在存活期间必须稳定，相等的键必须有相等的哈希值。哈希相同仍需比较是否相等。元组固定的是各位置引用的对象，内部的列表仍能修改，也不能被哈希。标签集合如果无顺序、重复次数无意义，可用 `frozenset` 表示。第三行说明 `1 == True` 且两者哈希相等，后写入的值覆盖前一个。外部编号要先校验类型，布尔值混进整数也会出错。

::: details 自测 · 两条记录的标签顺序不同，能否直接把标签列表转成 tuple 后去重？
如果顺序有意义，`tuple(["DB", "AI"])` 和 `tuple(["AI", "DB"])` 是两个键。如果表示同一组标签，`frozenset(["DB", "AI"]) == frozenset(["AI", "DB"])` 为真。它也会丢弃重复标签，保留次数的场景需要另行计数。
:::

::: details 自测 · tags.update("DB") 和 tags.add("DB") 会得到一样的结果吗？
从空集合开始，`update` 遍历字符串，会得到两个元素 `"D"`、`"B"`。`add` 把字符串当成一个值，得到一个 `"DB"`。同理，API 返回单个标签时，要先核实它到底是字符串还是数组。
:::

## 自己动手

用 `basics/b07_collections.py` 中的两条记录做输入，在 `tags.update` 后观察集合。再把第二条记录的 `tags` 改成空列表，确认索引中仍有它。

查出所有带 `DB` 标签的标题，按输入顺序输出。再把第二条记录的编号改为 7。

::: details 展开参考解法与验收结果
```python
print([row["title"] for row in rows if "DB" in row.get("tags", [])])
```

开始得到 `['索引', '检索']`。改编号后在建索引时抛出 `ValueError: 重复编号 7`，旧记录没有被静默覆盖。
:::

延伸阅读 · [数据结构](https://docs.python.org/zh-cn/3.12/tutorial/datastructures.html)
