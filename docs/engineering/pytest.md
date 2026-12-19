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

## 用异步测试证明只有失败项被重放

把导入流程分成三层来测。底层解析函数直接传字符串，验证标题和异常。中间层[批处理器](./queue)需要调度和重放，替换昂贵的网络请求。最外层只选少量样例启动[回环 HTTP 服务](./network)，检查真实字节和连接行为。每一层失败时指向的问题都不同。

在 PyCharm 运行 `test_e12a_async.py` 中的 `test_replay_only_failure`。文件使用 `asyncio`、`from unittest.mock import AsyncMock, call` 和 `from e11a_pipeline import Report, run_batch`。

<<< @/../examples/engineering/test_e12a_async.py#replay [test_e12a_async.py]

| 输入 | 模拟结果 | 断言重点 |
|---|---|---|
| 第一次发出 1、2、3 | 标题 A、超时、标题 C | 1 和 3 成功，2 单独进入失败集合 |
| 只重放失败集合 | 标题 B | 新报告仅含 2，失败集合为空 |
| 汇总等待记录 | 1、2、3、2 | 成功项没有再次产生调用 |

外层是普通测试函数，`asyncio.run` 在单个测试中管理一个事件循环，两个批次共享同一个异步场景。每个测试重新建事件、连接等资源，避免复用绑定到已关闭循环的对象。这个写法不需要安装异步测试插件。

::: details 如果漏写 await，为什么只断言调用次数不够？
调用 AsyncMock 会生成一个可等待的对象。调用次数增加时，异步结果可能还没有被消费。检查 `await_args_list` 和最终报告能同时验证交互与结果。这里限定一个 worker 使按顺序提供的故障可重复。多 worker 测试可以按文档编号决定失败，改用逐项计数和集合断言。
:::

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
