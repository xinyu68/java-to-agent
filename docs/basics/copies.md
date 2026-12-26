# 可变对象、拷贝与文档索引

基础篇的收尾任务是做一个可以重复查询的文档索引。先读两篇 Markdown，再换成同一编号有多个版本的历史记录。两种输入共用一套查询逻辑。查询结果要显示“匹配”，但清空搜索框后，原文档的标签仍应保持原样。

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

### 第一步 · 从文件得到一致的记录

<<< @/../examples/basics/b18_copies.py#build [basics/b18_copies.py]

这里的输入约定与[下一篇的通用解析器](../engineering/layout)一致。`"# 说明"` 是合法的空正文文档，`"说明\n正文"` 缺少一级标题标记，`"#   \n正文"` 缺少标题内容。后两种都会带着文件名抛出异常，整次构建失败，避免悄悄漏掉文件。[规则库的标题解析示例](./collections#rule)还要求正文有内容，两个场景的约束不同。

### 第二步 · 只给返回结果加标签

在 PyCharm 新建 `lookup.py`。不下载工程也能做实验，先把表格中的两条记录写在同一文件里。

```python
data = {
    "guide.md": {"title": "接口规范", "body": "使用 HTTP 传输 JSON。接口查询支持分页。", "tags": []},
    "index.md": {"title": "数据库索引", "body": "检索文档前先确认索引已经构建。", "tags": []},
}
```

自己写一个 `search(index, query)`。关键词去除首尾空白后不能为空，忽略大小写，默认只查标题。试着增加一个只能按名称传递的 `include_body` 参数，传入 `True` 时同时查正文。检索两次“分页”，原文档的标签应保持为空。

::: details 对照实现与开关验收
<<< @/../examples/basics/b18_copies.py#search [basics/b18_copies.py]

```python
print(search(data, "分页"))
first = search(data, "分页", include_body=True)
second = search(data, "分页", include_body=True)
print(first[0]["title"], first[0]["tags"] is second[0]["tags"])
print(data["guide.md"]["tags"])
```

```text
[]
接口规范 False
[]
```

在 `hits.append` 处停下，查看 `text` 和 `doc["title"]`。连接正文产生了新字符串，`doc["title"]` 仍保持原值。改成 `hits.append(doc)` 然后给命中项原地追加标签，会把变化带回索引。
:::

### 第三步 · 把两个函数接起来

准备好 `data/guide.md` 和 `data/index.md` 后，把下面的入口放在两个函数后面，或者直接运行 `basics/b18_copies.py`。这里的 `data` 来自真实文件，内存练习到这里可以去掉手写字典。

<<< @/../examples/basics/b18_copies.py#example [basics/b18_copies.py]

```text
[{'title': '接口规范', 'body': '使用 HTTP 传输 JSON。接口查询支持分页。', 'tags': ['匹配']}]
[]
```

查询“接口”只命中第一行。若改查“分页”，两个标题都不含这两个字，当前版本会返回 `[]`。这和关键词为空时抛出 `ValueError` 是两种不同的结果。

打印原始标签仍是空列表，这正是查询没有改写索引的证据。`sorted` 保证遍历顺序稳定，`path.name` 在单层目录里充当键。把 `glob` 改成递归查找时，两个目录可能都有 `guide.md`，要改用相对路径当键。

`{**doc, "tags": ...}` 先展开已有记录，再用同名键替换标签。这里只复制当前要写的容器。下一篇会给这些字典加上更明确的字段约束。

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

关闭参考代码。从空文件开始，用自己写的函数读两篇文档，查询“接口”，再查询一个不存在的关键字。加一份没有标题标记的测试文件，能从异常中指出哪份输入有问题。最后把读取部分换成下面的历史导入，尽量保留已有的查询函数。

## 自己动手 · 把历史记录归档成索引

同一个用户先后保存过多次文档。每一行依次是编号、标题、保存时间。编号只在这个用户的范围内唯一。现在要保留**时间最新的有效版本**，时间相同则保留先出现的那条，坏行记录原因后继续。与上面的文件构建不同，这次允许导入其他有效记录。

```text [历史输入]
DOC-007|旧指南|2026-03-01T00:30:00+08:00
DOC-007|新指南|2026-02-28T17:00:00Z
DOC-007|待核对|2026-03-02T10:00:00
```

先遮住下面的表，判断哪一行应该留下。这里可以复用[时间清洗](./clean-time)的 `import_history`，它检查编号、标题、时区并统一到 UTC，返回有效记录列表与错误列表。读到错误时记的是原始行号。

| 行号 | 清洗结果 | 索引动作 |
|---|---|---|
| 1 | 2 月 28 日 16:30 UTC | 建立键 `"007"`，标题“旧指南” |
| 2 | 2 月 28 日 17:00 UTC | 比已存时间晚 30 分钟，更新为“新指南” |
| 3 | 缺少时区 | 错误列表追加 `(3, "缺少时区")`，保留已存版本 |

### 第一遍 · 从清洗后的记录开始

即使手边只有空文件，也可以用这份中间结果写出 `latest_by_number(rows)`。保留编号前导零。历史记录没有正文，统一补空串。每个编号都要有独立的空标签列表，以便沿用前面的 `search`。

```python
accepted = [
    {"number": "007", "title": "旧指南", "utc": "2026-02-28T16:30:00+00:00"},
    {"number": "007", "title": "新指南", "utc": "2026-02-28T17:00:00+00:00"},
]
errors = [(3, "缺少时区")]
```

尝试把第二行移到第一行前面。无条件执行 `index[number] = row` 会让最后出现的旧版本覆盖新版本。调试时在决定是否覆盖前，看一眼当前行和已存版本的时间。

::: details 展开版本选择逻辑
<<< @/../examples/basics/b18_archive.py#latest [basics/b18_archive.py]

在 `if current_time <= saved_time:` 处打断点，同一编号已出现过一次才能进入这里。等于时也跳过，所以相同时刻保留先出现的那一条。`{**row, ...}` 创建新字典，给它补字段不会改变 `accepted`。

在上面的手写输入和函数之后运行这段检查。

```python
print(latest_by_number(accepted)["007"]["title"])
print(latest_by_number(accepted[::-1])["007"]["title"])
```

两行都应输出“新指南”。`accepted[::-1]` 用负步长反向取出记录。如果把两条时间都设成 16:30 UTC，两个顺序就会分别输出“旧指南”和“新指南”。
:::

### 第二遍 · 从原始输入一直跑到查询

在同一文件里补上 `import_history` 和 `search` 两个函数，或者用配套的三个脚本。使用自己写的单文件版本时略去下面两行 `from b...` 导入。配套版右键运行 `basics/b18_archive.py`，读取、索引和搜索都在内存里完成。

::: details 展开完整入口与预期结果
<<< @/../examples/basics/b18_archive.py#example [basics/b18_archive.py]

```text
1 新指南 [(3, '缺少时区')]
['匹配'] ['匹配'] []
```

如果第一行显示“旧指南”，检查时区换算和比较方向。如果最后显示三个 `['匹配', '匹配']`，检查两次查询和原文档是否指向同一列表。可以在最后一行对照 `first[0]["tags"] is second[0]["tags"]`，期望为 `False`。
:::

::: details 最后换一次需求 · 把第三行的时间补成 UTC 会怎样？
在末尾追加 `Z` 再运行。错误列表应清空，只剩“待核对”。此时“指南”命中零条，直接读取 `first[0]` 会越界。把最后一行换成 `print(first, second, data["007"]["tags"])` 应得到 `[] [] []`，把关键词改为“核对”后才有命中。这同时检验旧版本是否真的退出索引。
:::

延伸阅读 · [浅拷贝与深拷贝](https://docs.python.org/zh-cn/3.12/library/copy.html)
