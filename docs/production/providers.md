# 统一模型接口与多模型适配

同一份 A17 调查报告，东区供应商返回 reply，西区供应商返回 content。更麻烦的是，西区某个版本把输出用量从整数 6 改成了字符串 "6"。业务代码只读取正文，几天后财务对账才发现少记了一批请求。

## 先定义应用需要的响应

这里仅处理非流式文本。两套格式均为虚构协议，目的是练习在边界处转换数据。

| 应用视角 | east | west |
|---|---|---|
| 输入文本 | `{"message":"A17"}` | `{"parts":["A17"]}` |
| 正文 text | reply | content |
| 输入量 input_tokens | in | prompt_count |
| 输出量 output_tokens | out | completion_count |

把生成报告需要的最小字段放入 Answer。供应商有额外诊断字段时，适配器只挑出必要值。没有用量时，本例明确触发校验失败。若业务允许先展示正文，可以设计一个“待补用量”的状态，但不能直接填零并结算。

## 真实走一遍 HTTP 序列化

在 PyCharm 打开配套工程，按[实验环境](../reference#production)安装默认依赖。程序使用 HTTPX 和 Pydantic。`MockTransport` 在进程内拦住请求，交给 fixture 检查实际发送的 JSON，再返回模拟响应。无需启动服务器或配置密钥。

<<< @/../examples/production_labs/p10_providers.py [production_labs/p10_providers.py]

```text
east 等待复核 80 6
west 等待复核 90 6
west output_tokens int_type
```

第一行和第二行的正文相同，输入 Token 却分别是 80 和 90。这是人为设置的两个样本。实际供应商可能使用不同分词方式或计算额外提示开销，不能根据正文相同就复制用量。

第三次调用返回 HTTP 200，`raise_for_status()` 正常通过。随后模型校验发现 output_tokens 是字符串。`strict=True` 阻止隐式转换，报出 int_type。这里只打印出错位置和错误类型，避免直接把供应商完整回包写进日志。

## 三个边界要分开处理

| 失败层 | 例子 | 如何处理 |
|---|---|---|
| 传输 | 连接超时、响应中断 | 保留请求编号和已经发出的内容，核对能否重试 |
| HTTP | 401、429、503 | 根据状态、错误类别与剩余时间选择策略 |
| 内容契约 | 丢字段、类型错误、无法解析 JSON | 标记解析异常，检查供应商版本及适配器映射 |

Java 中可以先把上游响应解成专用 DTO，再映射为内部统一对象。Python 也可以把 east 和 west 拆成两个实现相同方法的类。这一章仅有两个分支，用函数便于看清字段转换。`extra="forbid"` 约束的是构造出来的 Answer，原始回包中没有传给 Answer 的字段不会自动被它检查。

### 工具调用和流式输出如何兼容

文本适配成功不代表其他能力也兼容。带工具的请求还要核对参数结构、调用编号和终止原因。流式响应要能识别文本增量、工具参数片段、结束和异常。若备用部署缺少必需能力，发送前就应拒绝切换。不能静默丢弃业务要求的工具定义。

::: details 自测 · 输出用量为整数 0 与供应商没有返回用量相同吗？
不同。前者是明确报告的数值，后者是未知。示例允许 0，字段缺失时 `get` 返回 None，会触发整数校验错误。
:::

::: details 面试追问 · 升级模型 SDK 时优先回归哪些样本？
保留经过脱敏的成功、空响应、用量缺失、限流、工具调用和流中断样本。既检查请求发出的字段，也检查归一化结果、错误分类和费用状态。使用离线样本做回归，另用获准的真实接口检查实际兼容性。
:::

## 自己动手

在 PyCharm 运行 `production_labs/p10_providers.py`。把 west 坏样本中的字符串 "6" 改成整数 -1。接着删除 completion_count 字段，预测两次报错有什么不同。

::: details 展开参考解法与验收结果
第一次将 count 赋值改为下式。

```python
count = -1 if payload["parts"] == ["坏样本"] else 6
```

负数类型合法，但不满足大于等于 0 的范围约束，最后一行变成 `west output_tokens greater_than_equal`。第二次只让坏样本缺字段，可在 west 的 return 前加以下判断。

```python
if payload["parts"] == ["坏样本"]:
    return httpx.Response(200, json={"content": "等待复核", "prompt_count": 90})
```

最后一行改为 `west output_tokens int_type`。因为本例主动传入了 None，而非省略 Answer 的构造参数。前两条正常结果应始终一致。
:::

**大模型网关与模型治理** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [HTTPX 的模拟传输](https://www.python-httpx.org/advanced/transports/) · [Pydantic 模型校验](https://docs.pydantic.dev/latest/concepts/models/) · [第四篇的流式事件](../llm/stream)
