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
