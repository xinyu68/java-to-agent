# 类型注解与静态检查

一个函数返回“找到的文档或者没找到”。只写 `dict` 会让调用方猜键名。给结构命名，PyCharm 就能在使用处提示哪些字段可以读取。

## 从返回值读起

<<< @/../examples/basics/b17_typing.py [basics/b17_typing.py]

`TypedDict` 描述字典里有哪些键和对应值。`NotRequired[str]` 表示该键可以缺失，和一个必须存在、值允许为 `None` 的键不同。`Document | None` 迫使调用方考虑没找到的分支。写完 `if item is not None` 后，IDE 可以把类型缩窄为 `Document`。

- `list[Document]` 表示具体的可变列表。只遍历时可以像示例接受 `Iterable[Document]`，它还允许传入生成器。
- `Callable[[Document], bool]` 说明调用方必须提供接收一篇文档并返回布尔值的函数。
- `-> None` 代表调用方不用接收有意义的返回值。

## 注解能防住错误请求吗

把 `"id": 7` 改为 `"id": "7"`，留意 PyCharm 的检查提示。再运行，它仍然可能正常执行，字符串与整数的比较却悄悄失败。Python 默认不会在函数入口执行 Java 编译器式的强制检查。对未经验证的 JSON，要在运行时解析并检查，见[工程化篇的数据模型](../engineering/models)。

## 自己动手

按标题“部署”查找，并让函数调用方在未命中时显示“无结果”。增加可缺失的 `tags` 键。

::: details 展开参考解法与验收结果
新增 `tags: NotRequired[list[str]]`。选择条件换为 `lambda doc: doc["title"] == "部署"`。在外层 `if` 对齐的 `else` 中打印“无结果”。先判断再访问字段，避免对 `None` 取下标。
:::

延伸阅读 · [typing 类型注解](https://docs.python.org/zh-cn/3.12/library/typing.html)
