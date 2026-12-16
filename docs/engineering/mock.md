# Mock 与外部依赖

模型服务有配额，测试环境也需要稳定重现网络超时。把外部调用作为参数传入，测试就能自己决定上游返回什么。

## 用替身验证交互

<<< @/../examples/engineering/test_e13_mock.py [engineering/test_e13_mock.py]

`return_value` 指定成功值。`side_effect` 可以让调用直接抛错，也可以按顺序提供多次结果。`assert_called_once_with` 同时约束调用次数和参数，能发现重试逻辑意外重复执行。

## 只看返回值会漏掉什么

| 替身收到 `lookup(7)` | `enrich` 的返回值 |
|---|---|
| 返回 `"指南"` | `{"state": "ok", "title": "指南"}` |
| 抛出 `TimeoutError` | `{"state": "retry"}` |
| 返回 `None` | `{"state": "missing"}` |

示例覆盖前两行，预期 `2 passed`。假设函数把 `lookup(7)` 调了两次，且都得到“指南”，返回值断言依然成立。调用次数断言会指出期望一次、实际两次。对按次计费的模型服务，这个差异直接影响成本。

## 挑对替换位置

这个例子把依赖作为参数传给函数，所以测试不用修改全局变量。若生产模块里写了 `from remote import lookup`，应在**使用该名字的模块**替换绑定，例如 `patch("service.lookup")`。真正走一遍请求编码和状态检查时，用[HTTPX 的 MockTransport](./httpx)更合适。

超时只代表暂时没有结果。将它和“查无此文档”合并可能触发错误的新增流程，返回值需要表达不同状态。

::: details 自测 · 上游返回空字符串，当前代码会把状态设为 missing 吗？
不会。`title is None` 只识别 `None`，空字符串会走到 `ok`。需要先约定空标题是数据异常还是文档缺失，再决定要不要修改这个条件。
:::

## 自己动手

在 PyCharm 右键 `test_e13_mock.py` 选择 **Run pytest**。在成功用例中临时多调用一次 `lookup(7)`，查看失败信息里的调用记录，再恢复。

增加一个测试，让上游明确返回 `None`。断言它只被调用一次，并且状态不同于超时。

::: details 展开参考解法与验收结果
```python
def test_missing():
    lookup = Mock(return_value=None)
    assert enrich(7, lookup) == {"state": "missing"}
    lookup.assert_called_once_with(7)
```

如果生产函数捕获所有异常都返回 retry，拼写错误和编程错误也会被当成网络故障。只捕获边界协议中确实可恢复的异常。
:::

延伸阅读 · [unittest.mock](https://docs.python.org/zh-cn/3.12/library/unittest.mock.html)
