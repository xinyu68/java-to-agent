# 从零实现最小 RAG

用三条合成规则写一个最小问答程序。先不装数据库，也不用 API Key。用户输入规则编号时能够给出原文，输入同义问法时故意让它失败，看看第一版究竟缺了什么。

## 先约定接口

`search` 返回按匹配得到的证据。`build_context` 只负责给片段加上来源。`ask` 在无依据时退出，有依据时交给一个可替换的生成函数。这里用摘录替身模拟最后一步，这样可以分别测试前两步。

## 运行两个意思接近的问题

<<< @/../examples/rag_labs/r04_first.py#basic [rag_labs/r04_first.py]

```text
[A4] R04 退款审核通过后三个工作日内原路退回。
资料不足
```

第一轮 `v.split()[0]` 取出 R04，再检查它是否出现在问题里。第二轮没有编号，根本没有执行生成函数。给模型增加“你是优秀客服”这样的提示词无法修复这个问题。

## 从摘录替身走向真实生成

先停在 `build_context`。如果把编号和句子拼成字符串，模型返回 `A4` 时还要拆字符串才能核对原文。保留两列，生成器就能把候选原样交给引用校验器。用下面这个入口替换 `ask`，旧版 `excerpt` 只认识字符串，请同时换掉生成器。

<<< @/../examples/rag_labs/r04_first.py#sources [rag_labs/r04_first.py]

输入 `R04 退款多久？` 时，`search` 只返回一个二元组。列表推导式将它变成 `[{"key":"A4","quote":"R04 退款审核通过后三个工作日内原路退回。"}]`。这里的 `quote` 是候选全文，生成结果里的 `quote` 可以只引用其中一句。校验规则是同一条候选同时满足编号相同、引文非空且原文包含引文。两条候选各满足一半也要拒绝。

在 PyCharm 运行 `tests/test_rag_practice.py` 里的 `test_cited`。先手写一个只返回固定答案的回调，在调用前记下入参。把编号故意写错，保持引文不动。`Cited` 是 Pydantic 结构，`check` 来自[综合实战](./workshop)的 `try_rag.py`。这里只导入校验逻辑，离线运行。

::: details 对照调用记录与错号用例
<<< @/../examples/tests/test_rag_practice.py#cited [tests/test_rag_practice.py]

`Mock(side_effect=excerpt)` 会记录谁调用了它，再执行本地摘录器，类似 Mockito 的 spy。`R040` 时记录为零，`E10086` 只取 A6，`R04` 恰好调用一次且只传 A4。错写 A6 仍可通过类型校验，随后 `check` 抛出带 502 状态的异常。此处直接调用 Python 函数，没有发 HTTP 请求。若故意把答案改成「两个工作日」并保留正确引文，这层检查仍可能通过，后面还要检查事实是否与引文一致。
:::

## 这段小程序还有哪些错误

一张表里出现 R04 和 R040 时，子串判断容易误命中。两条规则一起命中时，摘录函数只返回第一条。它还没有处理身份、版本和删除。先给这些情况写失败样例，下一步逐一解决。这里的静态字典只装同一个人可读的资料。

可以把 search 看作 Java 的检索接口，把 generate 看作策略对象。替换查询方式时保留问题和输出契约，才容易对照新旧版本。

::: details 自测 · 第二条资料不足能说明模型不懂退款吗？
不能。执行路径在检索阶段就返回了。给 excerpt 打断点可以看到第二次根本不会进入。
:::

::: details 面试追问 · 怎么让生成步骤可单独测试？
使用固定问句和固定候选调用生成函数，再用故意缺少条款的候选检查是否凭空作答。最后保留一次完整链路测试，避免局部正确、拼装错误。
:::

## 把三个「没有答案」分开

先让编号匹配更准确。直接写 `"R04" in question` 会把 R040 当成 R04。中文问句里编号常常紧贴汉字，普通正则的 `\b` 也可能不符合业务边界。假设编号只能是大写 R 加两位 ASCII 数字，并禁止与英文字母、数字或下划线连写。

<<< @/../examples/page_lab/snapshot.py#codes [page_lab/snapshot.py]

先 `import re`。左右两个括号只检查相邻字符，不把它们包含在结果中。`codes("看R04和R02，另有 R040 XR04")` 得到包含 R04、R02 的集合。这是只处理 R 类编号的简化版。本章开头的 `search` 用 `(?:R[0-9]{2}|E[0-9]{5})` 同时接受两类编号，进入循环前已把集合算好。

接下来故意让检索超时，用下面的小程序观察控制流。这里只展示分类，服务端还要定义返回码和对外文案。

```python
def diagnose(retrieve, generate):
    try:
        hits = retrieve()
    except TimeoutError:
        return "检索超时"
    if not hits:
        return "没有可用证据"
    try:
        return generate(hits)
    except TimeoutError:
        return "生成超时"


def timeout(*args):
    raise TimeoutError


print(diagnose(timeout, timeout))
print(diagnose(lambda: [], timeout))
print(diagnose(lambda: ["A4"], timeout))
```

输出依次是「检索超时」「没有可用证据」「生成超时」。第二次即使生成器必然抛错，仍走不到它。生产里由适配器把库特有的超时映射到统一异常，保留原始异常链。正常空结果可以提示补充资料，服务故障应单独记入可用性指标。不要在对外响应里透露被别人的权限过滤掉的文档名。

## 自己动手

在 PyCharm 中运行 `rag_labs/r04_first.py`。给 R04 增加“退款”和“退的钱”两个别名，再试“退的钱什么时候回来？”和“不想退款怎么取消？”。

::: details 展开参考解法与验收结果
用 `any(term in question for term in ("退款","退的钱"))` 作为额外条件，只把 A4 加入一次。第二题仍可能匹配到时间条款，它没有说明取消方式。把这个反例留给后面的拒答实验。
:::

**RAG 核心原理** · [本篇目录](../catalog#rag) · [实验环境与复现](../reference#rag)

延伸阅读 · [RAG 原论文](https://arxiv.org/abs/2005.11401) · [LangChain 检索架构](https://docs.langchain.com/oss/python/langchain/retrieval) · [提示词与上下文](https://developers.openai.com/api/docs/guides/prompt-engineering)
