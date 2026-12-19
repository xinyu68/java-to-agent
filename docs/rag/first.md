# 从零实现最小 RAG

用三条合成规则写一个最小问答程序。先不装数据库，也不用 API Key。用户输入规则编号时能够给出原文，输入同义问法时故意让它失败，看看第一版究竟缺了什么。

## 先约定接口

`search` 返回按匹配得到的证据。`build_context` 只负责给片段加上来源。`ask` 在无依据时退出，有依据时交给一个可替换的生成函数。这里用摘录替身模拟最后一步，这样可以分别测试前两步。

## 运行两个意思接近的问题

<<< @/../examples/rag_labs/r04_first.py [rag_labs/r04_first.py]

```text
[A4] R04 退款审核通过后三个工作日内原路退回。
资料不足
```

第一轮 `v.split()[0]` 取出 R04，再检查它是否出现在问题里。第二轮没有编号，根本没有执行生成函数。给模型增加“你是优秀客服”这样的提示词无法修复这个问题。

## 从摘录替身走向真实生成

若已学过第四篇，`generate` 可以作为模型适配器的接口。真实实现要把问题与资料分开，限制模型使用已有证据，遇到资料不足允许拒答，返回后用候选集合校验引用。最后的[综合实战](./workshop)会用 `try_rag.py` 展示同一个接口如何替换生成步骤。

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

先 `import re`。左右两个括号只检查相邻字符，不把它们包含在结果中。`codes("看R04和R02，另有 R040 XR04")` 得到包含 R04、R02 的集合。原程序的 `search` 可以使用 `v.split()[0] in codes(question)`，实际循环前把集合算一次。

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
