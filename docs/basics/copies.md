# 可变对象、拷贝与文档索引

基础篇的收尾任务是把示例目录中的 Markdown 建成一个可查询的索引。查询层给命中结果加上标签时，原始文档不能跟着改变。

## 复现修改串到原记录的问题

```python
original = {"title": "手册", "tags": ["技术"]}
view = original.copy()
view["tags"].append("命中")
print(original["tags"])  # ['技术', '命中']
```

浅拷贝创建了外层字典，`tags` 仍指向同一列表。`copy.deepcopy` 会递归复制对象图，但复制整篇文档可能很重。知道只有标签会修改时，可以只重建这一项。

## 只复制要改的那一层

```python
doc = {"title": "手册", "tags": ["技术"]}
hit = {**doc, "tags": [*doc["tags"], "匹配"]}
hit["tags"].append("已读")
print(doc["tags"])
print(hit["tags"])
```

```text
['技术']
['技术', '匹配', '已读']
```

`**doc` 先把现有键值铺到新字典里。后面的 `"tags"` 覆盖同名键。`[*doc["tags"], "匹配"]` 从原列表取出各元素，再放进新的列表。这些标签都是不可变字符串，已经足够。若标签本身是可变字典，修改内部字段时还要检查共享关系。

完整例子用两个文件作为输入。把下表看成读取完成后的索引，后面的查询就可以直接用它来推演。

| 文件名 | 标题 | 正文 | 初始标签 |
|---|---|---|---|
| guide.md | 接口规范 | 使用 HTTP 传输 JSON。接口查询支持分页。 | `[]` |
| index.md | 数据库索引 | 检索文档前先确认索引已经构建。 | `[]` |

## 组装可查询的文档索引

<<< @/../examples/basics/b18_copies.py [basics/b18_copies.py]

```text
[{'title': '接口规范', 'body': '使用 HTTP 传输 JSON。接口查询支持分页。', 'tags': ['匹配']}]
[]
```

查询“接口”只命中第一行。若改查“分页”，两个标题都不含这两个字，当前版本会返回 `[]`。这和关键词为空时抛出 `ValueError` 是两种不同的结果。

打印原始标签仍是空列表，这正是查询没有改写索引的证据。`sorted` 保证遍历顺序稳定，`path.name` 在单层目录里充当键。把 `glob` 改成递归查找时，两个目录可能都有 `guide.md`，要改用相对路径当键。

`{**doc, "tags": ...}` 先展开已有记录，再用同名键替换标签。这里只复制当前要写的容器。下一篇会给这些未校验的字典加上明确的字段约束。

## 字典里还有字典时，应该复制到哪一层

文档标签变成了带来源和分数的对象。一个列表里的元素可能还被别的字段引用。先对照浅拷贝和深拷贝的结果。

```python
from copy import deepcopy

tag = {"name": "AI", "score": 0}
doc = {"tags": [tag], "primary": tag}
shallow = {**doc, "tags": doc["tags"].copy()}
deep = deepcopy(doc)

shallow["tags"][0]["score"] = 1
print(doc["primary"]["score"], deep["primary"]["score"])
deep["tags"][0]["score"] = 2
print(deep["primary"]["score"], doc["primary"]["score"])
print(deep["primary"] is deep["tags"][0])
```

```text
1 0
2 1
True
```

`shallow` 有自己的外层字典和标签列表，但第一个标签仍是原字典。通过列表写入分数，`doc["primary"]` 也能看到。`deepcopy` 在这次复制中记下已经复制过的对象，再遇到同一标签时复用副本。于是新文档与原文档分离，新文档内部的两个引用仍指向同一份标签。

如果评分只属于本次搜索结果，把分数存为单独的命中信息，会比在缓存标签里反复写入更容易控制。若确实需要两个独立的标签对象，就在创建结果时分别构造它们。深拷贝大型对象有成本，文件句柄和网络连接等资源也不能靠复制文档获得独立的生命周期。

## 另一种共享状态来自初始化

```python
groups = dict.fromkeys(["a", "b"], [])
groups["a"].append(7)
print(groups)
separate = {key: [] for key in ("a", "b")}
separate["a"].append(7)
print(separate)
```

```text
{'a': [7], 'b': [7]}
{'a': [7], 'b': []}
```

`fromkeys` 接收已经算好的一个列表，两个键拿到相同对象。字典推导式每轮都创建新列表。类似地，`[[]] * 3` 只是重复同一个内部列表的引用。

::: details 自测 · 怎样验证一次修改既没有污染原文档，也没有影响另一次查询？
从相同的 `doc` 独立执行两次 `deepcopy(doc)` 得到 `a`、`b`。记录 `before = doc["primary"]["score"]`，将 `a["tags"][0]["score"]` 改成 99。断言 `doc["primary"]["score"] == b["primary"]["score"] == before`。再断言 `a["primary"]["score"] == 99`，确认副本内部仍保留预期关联。
:::

::: details 自测 · 连续搜索两次“接口”，第二次会有两个“匹配”吗？
只有一个。每次从原始的空列表展开并追加一次。若改成先浅拷贝整条记录再原地 `append`，第二次就可能出现两个“匹配”。
:::

## 离开基础篇前做一次独立复写

关闭参考代码。从空文件开始，用自己写的函数读两篇文档，查询“接口”，再查询一个不存在的关键字。能说明为什么读取和查询分开、为什么查询不改变索引，并能在断点中检查输入和结果，就可以进入工程化篇。

## 自己动手

用 `basics/b18_copies.py` 中的 `search` 作为改动起点。保留原始的两个 Markdown 样本，以便区分标题命中与正文命中。

增加 `include_body` 开关。默认仅查标题，打开后还查正文。用“分页”检查，并连续调用两次。

::: details 展开参考解法与验收结果
```python
def search(index: dict, query: str, *, include_body: bool = False) -> list:
    word = query.strip().casefold()
    if not word:
        raise ValueError("关键词为空")
    hits = []
    for doc in index.values():
        text = doc["title"]
        if include_body:
            text += "\n" + doc["body"]
        if word in text.casefold():
            hits.append({**doc, "tags": [*doc["tags"], "匹配"]})
    return hits
```

默认返回 `[]`。打开开关时只命中“接口规范”。每次返回的标签都只有一项，原记录的标签仍为空。
:::

延伸阅读 · [浅拷贝与深拷贝](https://docs.python.org/zh-cn/3.12/library/copy.html)
