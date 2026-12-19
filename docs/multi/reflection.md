# 反思、评审与结果优化

P40 在 10:00 付款，10:20 仍查不到发放记录。助手写道“根据 A1，已超过普通订单 15 分钟宽限期，建议转人工复核”。句子很通顺，时间差也算对了。问题藏在商品类型里，P40 是预售商品，适用条款是 A2。

## 让反馈指向可以修正的地方

Reflection 通常指让模型回看先前工作、提出问题并改进。Evaluator 负责给出评审结论，它可以是另一轮模型调用，也可以是一段独立的校验代码。核对编号、时间和权限时，程序通常更容易给出可复现的结果。主观可读性可以交给模型辅助检查。

| 检查项 | 示例反馈 | 允许的下一步 |
|---|---|---|
| 是否同一笔订单 | wrong_order | 隔离结果，检查请求关联 |
| 是否有依据 | unsupported、insufficient | 停止发布，回到调查环节 |
| 条款是否适用 | check_citation | 根据已核准证据修正引用 |
| 处理建议是否符合条款 | check_status | 重新生成建议 |
| 所有检查通过 | pass | 进入下一步，还没有执行写操作 |

如果只让写作者“再仔细想想”，它可能把同一条错误规则解释得更详细。这里把事实和草稿分开放，评审依据来自上一轮服务端核实的快照，改稿动作不能改写事实。

## 一次只修一个错误

下面只评审两类情形，即已扣款后成功查空，或发放查询超时。已发放、未付款等状态需要另外定义评审条件。示例假定调查时间为 10:20，规则检索已经按商品类型和生效时间完成。

<<< @/../examples/multi_labs/u12_reflection.py [multi_labs/u12_reflection.py]

```text
['check_citation', 'check_status', 'pass'] presale
['check_citation', 'check_status'] hold
['unsupported'] hold
['pass'] unknown
```

第一行有三次评审，只发生两次修改。`dataclasses.replace` 每次生成一个新对象，类似于 Java 创建一份只改了部分字段的不可变 DTO。

| 轮次 | 条款 | 建议 | 评审结果 |
|---|---|---|---|
| 初稿 | A1 | review | 条款与核准的 A2 不一致 |
| 第一次修改后 | A2 | review | 引用已正确，结论仍按普通订单处理 |
| 第二次修改后 | A2 | presale | 提醒核对约定发货日，检查通过 |

第二行只允许改一次，系统把不完整的草稿留在 hold。第三行即使还剩两次修改机会，也无法从 T30 的超时中推导出发放查空。第四行只陈述“未知”，没有凭空引用条款，反而可以通过检查。

## 接入真实模型时怎样分工

前面的脚本按反馈修字段，完全没有验证模型的反思能力。接入模型时，把原问题、核准事实、上一版草稿和失败编号作为修订输入，要求它返回结构化草稿。对每一版重新执行同一套校验，另外记录修订次数、耗时和人工抽查结果。若需要补证，就回到[调查阶段](./replan)，不要开放给改稿器修改原证据的权限。

::: details 自测 · 既然两次改稿都能成功，为什么还要限制次数？
真实生成器可能重复给出同样的错稿。可以给同一任务设置修改上限，并记录连续相同的失败原因，达到上限后转人工或请求补证。
:::

::: details 面试追问 · 能不能用评审通过率衡量系统准确率？
评审器和生成器可能共享错误假设。要用独立标注的样本检查错误放行与错误拦截。尤其应包含旧版规则、订单串号和下游超时等反例。还应比较修订前后的正确率与费用。
:::

## 自己动手

在 PyCharm 运行 `multi_labs/u12_reflection.py`。给首份草稿换一个订单号，再模拟 P40 缺少有效条款。观察两种情况下的修改次数。

::: details 展开参考解法与验收结果
在入口最后追加两次调用。

```py
print(*review(replace(initial, order="A17"), "P40", "empty", "A2"))
print(*review(initial, "P40", "empty", None))
```

结果依次为 `['wrong_order'] hold` 和 `['insufficient'] hold`。两份草稿均执行一次评审，没有进入自动改稿。
:::

**任务规划与自主执行** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangGraph 评审与优化循环](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [LangChain 反思模式](https://www.langchain.com/blog/reflection-agents) · [Python 数据类](https://docs.python.org/zh-cn/3.12/library/dataclasses.html)
