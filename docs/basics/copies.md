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

## 组装可查询的文档索引

<<< @/../examples/basics/b18_copies.py [basics/b18_copies.py]

在 PyCharm 运行，第一行命中 `guide.md` 中的“接口规范”，标签含“匹配”，第二行原始标签仍为空。`sorted` 保证遍历顺序稳定，`path.name` 在单层目录里充当键。把 `glob` 改成递归查找时，两个目录可能都有 `guide.md`，要改用相对路径当键。

`{**doc, "tags": ...}` 先展开已有记录，再用同名键替换标签。这里只复制当前要写的容器。下一篇会给这些未校验的字典加上明确的字段约束。

## 离开基础篇前做一次独立复写

关闭参考代码。从空文件开始，用自己写的函数读两篇文档，查询“接口”，再查询一个不存在的关键字。能说明为什么读取和查询分开、为什么查询不改变索引，并能在断点中检查输入和结果，就可以进入工程化篇。

## 自己动手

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
