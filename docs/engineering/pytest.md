# pytest、夹具与参数化

每次改解析器都靠 Run 面板肉眼比较，很容易漏掉只有空格的标题和 Windows 换行符。把这些边界保存为可重复执行的例子。

## 两个函数为什么会运行五次

解析器要求第一行以 `# ` 开头且标题去掉空白后非空。它返回标题和正文组成的元组，非法输入抛出 `ValueError("首行需要一级标题")`。熟悉 JUnit 参数化测试的话，可以把装饰器中的每个值看成一次独立调用。

::: details 查看本页用到的 parse 实现
<<< @/../examples/engineering/importer/parser.py [importer/parser.py]
:::

在 PyCharm 创建一个空目录，按[包结构](./layout)将上面几行放到 `importer/parser.py`，在 `importer` 旁边建 `test_parser.py`。确认当前解释器已安装 pytest。在 **Settings** 搜索 **Default test runner** 选择 pytest，右键测试文件选择 **Run pytest**。

<<< @/../examples/engineering/test_e12_parser.py#basic [engineering/test_e12_parser.py]

| 用例输入 | 通过条件 |
|---|---|
| 空字符串、普通正文、`"#   "` | 分别抛出带“一级标题”的 ValueError |
| 标题和正文用 `\n` 分隔 | 返回 `("指南", "说明")` |
| 两行用 `\r\n` 分隔 | 读文件时换行被统一，返回同一元组 |

第一组 3 条，第二组 2 条，目前这两组的预期结果是 `5 passed`。表里前三条抛异常正是测试通过的条件。

## 为什么每个用例彼此独立

`parametrize` 把多组输入展开为独立用例。`pytest.raises` 围住预期会出错的那一行，`match` 检查异常说明。`tmp_path` 是 pytest 按函数参数名注入的夹具，每个测试得到独立临时目录。可以把夹具理解为准备测试资源的工厂。

假设有人把解析器改成只检查 `# ` 前缀。此时第三个输入会被接受，报告中出现 `DID NOT RAISE`，表示预期抛出的异常没有出现。另四个用例仍然可以通过。

## 五条都通过，正文里的换行还在吗

先只看 `"# 指南\r\n说明"`。标题和正文之间的分隔符在解析时就被取走了。无论文件读取时是否转换了换行，正文都只有两个字。这个例子无法回答“多行代码上传后，正文内部是否仍有原来的换行”。

把输入改成 `"# A\r\n甲\r\n乙"`，按以下约定设计一条测试。① 直接传字符串要保留正文内部的字符。② 作为文本文件读取时接受统一换行。③ 需要保留内部 CRLF 时，先按字节读出再解码。三次都要验证标题为 A。

先在自己的 `test_parser.py` 里写断言。文件用 `write_bytes` 写入，避免平台对写入的换行再做一次转换。

::: details 参考测试 · 把第一处差异固定下来
<<< @/../examples/engineering/test_e12_parser.py#newline [engineering/test_e12_parser.py]
:::

| 输入途径 | 刚传给 `parse` 的值 | 返回的正文 | 字符数 |
|---|---|---|---|
| 原始字符串 | `'# A\r\n甲\r\n乙'` | `'甲\r\n乙'` | 4 |
| `read_text` | `'# A\n甲\n乙'` | `'甲\n乙'` | 3 |
| `read_bytes` 后 `decode` | `'# A\r\n甲\r\n乙'` | `'甲\r\n乙'` | 4 |

`read_text` 默认按通用换行规则读取，先把 `\r\n` 和单独的 `\r` 转成 `\n`。原始字符串那一路，`partition("\n")` 切出的首段是 `"# A\r"`，标题清理时去掉了末尾的 `\r`。`body.strip()` 只清理两端，内部的 `\r\n` 仍在。三种输入都能提取正确标题，正文却不同。

### 练一次从失败报告回到代码

1. 把练习里的 `assert from_text == ("A", "甲\n乙")` 暂改为 `assert from_text == direct`。右键 Debug 这个测试，停在断言前。
2. 观察 `repr(from_text[1])` 和 `repr(direct[1])`，失败报告里的 `At index 1 diff` 指向元组的第二个元素。进一步比较 `repr(source.read_text(encoding="utf-8"))` 和 `repr(raw)`，能看到调用 `parse` 前差异已出现。
3. 恢复预期。整份配套 `test_e12_parser.py` 现在应显示 `6 passed`。

这项测试只涉及正文内部换行。若要求下载后每个字节都和上传时一致，应另存原始字节。解析会丢掉标题标记和首尾空白，无法从解析结果可靠地还原完整文件。[解码实战](./debug)还会检查正文看起来一样、首字节却不同的输入。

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

本章解析器允许先录入标题。在六条配套用例后补上这一条应有 7 个测试结果。如果发布时要求正文，单独在发布环节校验。
:::

延伸阅读 · [pytest 参数化](https://docs.pytest.org/en/stable/how-to/parametrize.html) · [tmp_path 夹具](https://docs.pytest.org/en/stable/how-to/tmp_path.html) · [文本读取中的 newline](https://docs.python.org/zh-cn/3.12/library/functions.html#open)
