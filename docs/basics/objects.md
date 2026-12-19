# 变量、对象与类型

把一份草稿交给两个函数，第二个函数突然看到了第一个添加的标签。先弄清赋值究竟改变了什么。

## 名字绑定到对象

<<< @/../examples/basics/b04_objects.py [basics/b04_objects.py]

按行看，前两次打印比较的是同一组变量在不同时间的值。

```text
['Java', 'API'] True
['Java', 'API'] ['新建']
True False
13
```

| 操作之后 | tags 指向 | alias 指向 |
|---|---|---|
| `alias = tags` | 列表 A | 列表 A |
| `alias.append("API")` | A，已有两个元素 | A，也看见两个元素 |
| `alias = ["新建"]` | 仍是 A | 新列表 B |

`append` 改变已有对象，给变量重新赋值则改变这个名字指向谁。Java 中两个引用指向同一个 `ArrayList` 时也会出现这种现象。第三行又创建了列表 C，它与 A 的元素及顺序相同，所以比较值为真，比较身份为假。

## 相等、同一与缺失

| 表达式 | 判断什么 | 服务里的例子 |
|---|---|---|
| `a == b` | 值相等 | 比较两个标题 |
| `a is b` | 是同一个对象 | 判断两处是否引用同一列表 |
| `value is None` | 缺失标记 | 还没有分配文档 ID |
| `isinstance(value, str)` | 是否为字符串或子类 | 标题能否调用字符串方法 |

字符串和整数不可变。`count += 1` 会把名字绑定到计算结果。列表的 `+=` 通常会原地扩展，所以要结合对象类型看运算效果。

## 外部输入需要转换

文本 `"12"` 和整数 `12` 并不相等。需要计算页数时可调用 `int("12")`，输入 `"12页"` 会引发 `ValueError`。如果它是带前导零的业务编号，就保留字符串，例如 `"0012"`。

## 删除一个名字，对象什么时候消失

调试文档缓存时，常见现象是函数已经结束，列表仍留在内存里。画出谁还引用它比数变量更有用。下面的 `cache` 是一个字典，`"tags"` 这项保存了对列表的引用。

```python
tags = ["草稿"]
cache = {"tags": tags}
alias = tags
del tags
alias += ["校对"]
print(cache["tags"], alias is cache["tags"])
alias = alias + ["已发"]
print(cache["tags"], alias, alias is cache["tags"])
```

```text
['草稿', '校对'] True
['草稿', '校对'] ['草稿', '校对', '已发'] False
```

1. 刚开始，`tags`、`alias` 和字典中的那一项都引用列表 A。`del tags` 移除一个名字。A 仍能从另外两条路径访问。
2. 列表的 `+=` 就地扩展 A。随后 `+` 创建列表 B，赋值后 `alias` 改指 B，缓存仍指向 A。即使再执行 `del alias`，A 也仍在缓存里。
3. 这能解释共享对象的生命周期。某个请求结束后，若模块级缓存仍持有它，请求产生的数据就可能一直存活。定位这类问题先找长时间存活的容器，并规定何时淘汰条目。

Python 语言保证对象存活期间身份稳定，`id(obj)` 是代表该身份的整数。对象销毁后，编号可能重用。不要把它写进数据库当业务主键。相同字面量也可能共享一个不可变对象，所以即使一次实验发现两段文本 `is` 为真，业务判断仍应写 `==`。

常见的 CPython 3.12 主要使用引用计数，还会检测不可达的引用环。例如在空列表 `loop = []` 上执行 `loop.append(loop)` 再 `del loop`，它对自身的引用还存在。垃圾回收可以处理这类环，具体回收时间不适合充当业务约定。文件和连接要用 [with](./context) 确保及时释放。

::: details 自测 · 把第一处 += 改写成 alias = alias + ["校对"]，两次打印的缓存会如何变化？
两次缓存都只包含 `['草稿']`，身份比较两次都是 `False`。可在 PyCharm 新建文件逐行运行，用 `id(alias)` 和 `id(cache["tags"])` 观察同一时刻的对象关系。
:::

[Python 3.12 数据模型中的对象、值和类型](https://docs.python.org/zh-cn/3.12/reference/datamodel.html#objects-values-and-types)

::: details 自测 · 把重新赋值换成 alias.clear()，tags 还剩什么？
`tags` 也变成 `[]`。`clear()` 清空的是两者共享的 A，两个名字仍然指向它。换成 `alias = []` 才会让 alias 单独指向另一个空列表。
:::

## 自己动手

在 `basics/b04_objects.py` 的 `alias.append` 处打断点，使用 **Debug** 和 **Step Over** 对照上表。

把 `alias = tags` 改成 `alias = tags.copy()`，预测前两行。

::: details 展开参考解法与验收结果
第一行是 `['Java'] False`，第二行是 `['Java'] ['新建']`。这里的元素是字符串，浅拷贝足够。遇到嵌套列表时，到[可变对象与拷贝](./copies)再看。
:::

延伸阅读 · [内置类型](https://docs.python.org/zh-cn/3.12/library/stdtypes.html)
