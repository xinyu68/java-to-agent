# pytest、夹具与参数化

每次改解析器都靠 Run 面板肉眼比较，很容易漏掉只有空格的标题和 Windows 换行符。把这些边界保存为可重复执行的例子。

## 在 PyCharm 看到第一组绿勾

先确认安装了 `pytest`。在 Settings 搜索 **Default test runner**，选 pytest。打开下面的文件，在测试函数左侧点绿色三角可运行单个测试，右键文件选 **Run pytest** 可以运行整个文件。要查看失败输入，右键绿色三角选 Debug。

<<< @/../examples/engineering/test_e12_parser.py [engineering/test_e12_parser.py]

## 为什么每个用例彼此独立

`parametrize` 把多组输入展开为独立用例。`pytest.raises` 围住预期会出错的那一行，`match` 检查异常说明。`tmp_path` 是 pytest 按函数参数名注入的夹具，每个测试得到独立临时目录。可以把夹具理解为准备测试资源的工厂。

这里有五个测试结果。把解析器改成只检查开头的 `# `，去掉标题为空的判断。空白标题一项会提示 `DID NOT RAISE`，说明错误输入被接受了。恢复逻辑再运行。

## 自己动手

为只有标题、正文为空的输入加一条测试。预期返回空字符串还是抛异常？

::: details 展开参考解法与验收结果
```python
def test_only_heading():
    assert parse("# 指南") == ("指南", "")
```

本章解析器允许先录入标题。补上用例后应有 6 个测试结果。如果发布时要求正文，单独在发布环节校验。
:::

延伸阅读 · [pytest 参数化](https://docs.pytest.org/en/stable/how-to/parametrize.html)
