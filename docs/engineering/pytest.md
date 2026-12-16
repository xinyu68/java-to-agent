# pytest、夹具与参数化

每次改解析器都靠 Run 面板肉眼比较，很容易漏掉只有空格的标题和 Windows 换行符。把这些边界保存为可重复执行的例子。

## 两个函数为什么会运行五次

解析器要求第一行以 `# ` 开头且标题去掉空白后非空。它返回标题和正文组成的元组，非法输入抛出 `ValueError("首行需要一级标题")`。熟悉 JUnit 参数化测试的话，可以把装饰器中的每个值看成一次独立调用。

::: details 查看本页用到的 parse 实现
<<< @/../examples/engineering/importer/parser.py [importer/parser.py]
:::

<<< @/../examples/engineering/test_e12_parser.py [engineering/test_e12_parser.py]

| 用例输入 | 通过条件 |
|---|---|
| 空字符串、普通正文、`"#   "` | 分别抛出带“一级标题”的 ValueError |
| 标题和正文用 `\n` 分隔 | 返回 `("指南", "说明")` |
| 两行用 `\r\n` 分隔 | 读文件时换行被统一，返回同一元组 |

第一组 3 条，第二组 2 条，整份文件的预期结果是 `5 passed`。表里前三条抛异常正是测试通过的条件。

## 为什么每个用例彼此独立

`parametrize` 把多组输入展开为独立用例。`pytest.raises` 围住预期会出错的那一行，`match` 检查异常说明。`tmp_path` 是 pytest 按函数参数名注入的夹具，每个测试得到独立临时目录。可以把夹具理解为准备测试资源的工厂。

假设有人把解析器改成只检查 `# ` 前缀。此时第三个输入会被接受，报告中出现 `DID NOT RAISE`，表示预期抛出的异常没有出现。另四个用例仍然可以通过。

::: details 自测 · 如果异常类型对了，消息改成“无法解析”，测试会通过吗？
前三条都会失败。`match="一级标题"` 会对异常说明做正则匹配。若调用方只关心类型，就不必把提示文案也固定在断言里。
:::

## 自己动手

在 PyCharm 的 Settings 搜索 **Default test runner**，选 pytest。安装好 pytest 后，右键 `test_e12_parser.py` 选 **Run pytest**，展开每个参数化用例。要查看传入值，用函数左侧的绿色三角选择 Debug。

为只有标题、正文为空的输入加一条测试。预期返回空字符串还是抛异常？

::: details 展开参考解法与验收结果
```python
def test_only_heading():
    assert parse("# 指南") == ("指南", "")
```

本章解析器允许先录入标题。补上用例后应有 6 个测试结果。如果发布时要求正文，单独在发布环节校验。
:::

延伸阅读 · [pytest 参数化](https://docs.pytest.org/en/stable/how-to/parametrize.html)
