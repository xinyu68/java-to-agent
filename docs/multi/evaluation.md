# 多智能体效果评测

两套方案都回答“A17 待人工复核”。一套引用普通订单条款 A1，另一套却引用了预售条款 A2。如果评分器只对比最后一句，两套都会得满分。上线后一旦换一种商品，原来被掩盖的问题就可能出现。

## 先做一道会暴露误判的题

输入为 Alice 在 10:20 查询 A17 和 T30。A17 超过普通商品的 15 分钟宽限期且发放查空，T30 的发放查询超时。我们分别验证结论和关键依据，并要求不多报、不漏报、不重复报。这个小练习只检查内容，不限制呈现顺序。

<<< @/../examples/multi_labs/u22_evaluation.py [multi_labs/u22_evaluation.py]

```text
结论 True 依据 True 通过 True
结论 True 依据 True 通过 True
结论 True 依据 False 通过 False
结论 False 依据 False 通过 False
```

第二行故意反转两笔结果，判分仍然通过。第三行把 A1 换成 A2，只有依据失败。第四行直接漏报 T30，整题失败。如果用户还要求按原始顺序显示，应该在报告接口另加顺序检查。

## 从两笔订单扩大到 30 个请求

综合项目把[第六篇的八个案例](../agent/evaluation)保留为起点，补充恰好第 15 分钟、刚过第 15 分钟、同单重复、混合可见范围和预售例外等输入。每道题可以包含多笔订单。某一笔没有达到预期，整题就不通过。

| 组别 | 请求数 | 怎么使用 |
|---|---:|---|
| DEV 开发题 | 20 | 调试策略，定位某条规则为什么被跳过 |
| HOLDOUT 预留题 | 10 | 固定策略后检查不同的组合与边界，不据此反复调参 |

两组共用少量合成订单，全部标签公开。这里的预留用于演示评测流程，不能拿它宣称对真实业务有相同的准确率。自行做研究时，另留一组没参与调试、按业务来源或时间隔离的题。

### 如何比较不同的调用轨迹

第七篇对照同一套脚本迁移前后的动作顺序。现在改了策略，就应该检查必须满足的依赖关系。支付和发放在权限确认后可以交换顺序，查规则时必须已经有前面的证据。无权访问只允许一次可见性检查。生成报告时再按首次输入顺序排列。

评分器还检查角色能否调用该工具、有没有重复查询和错误事件，以及引文能否对上本次固定的教学原文。通过率的分母是请求数，工具读取总数按实际事件累加。

::: details 展开完整题集与评分器
<<< @/../examples/multi_case/bench.py [multi_case/bench.py]
:::

### 一次真实的标注修正

最初给 Bob 的 B01 也标上了等待 15 分钟的答案。检查可见文档才发现，Bob 的课堂服务找不到已核准的 A1。此时返回的 `search_rules` 是空对象，业务结论应是 `no_evidence`。这与 A17 的发放结果 empty 有本质区别。前者缺少判定依据，后者是一次成功的查询。

这个错误提醒我们，评分前要先审查标准答案。修改标注时留下修订理由，然后重新运行所有候选方案。

::: details 自测 · 30 道题都通过，能证明没有越权吗？
不能。只说明这些输入通过了已实现的断言。还要主动构造其他用户的订单、伪造身份、错误关联号、无权工具和表面正确却混入额外字段的回包。
:::

::: details 面试追问 · 实际模型每次顺序不同，如何判分？
把硬约束、必要证据和允许的变化分别定义。硬约束失败单独报告。对相同样本重复运行，保留每次结果、运行条件和失败轨迹，不挑最好的一次。从系统日志取工具事件，不依赖模型自述。
:::

## 让一个本来通过的样本故意退化

从“两个角色都答对”很难看出评审是否发挥作用。先固定材料和所有读取步骤，只让最后一名评审员选择 hold，观察证据分与结果分如何变化。把下方程序保存到配套工程顶层运行，复用已有的本地 MCP 服务。

```python [在 PyCharm 新建 review_probe.py]
import asyncio
from mcp import Client
from mcp_workshop.server import make_server
from multi_case.bench import score
from multi_case.team import inspect_order

async def pause(role, options, context):
    return "hold" if role == "reviewer" else options[0]

async def main():
    async with Client(make_server("alice")) as client:
        for chooser in ({}, {"pick": pause}):
            row = await inspect_order(client, "A17", 20, "team", **chooser)
            print(row["status"], score([row], ["A17"], ["review"]))

asyncio.run(main())
```

```text
review (True, True)
hold (False, True)
```

两个布尔值分别检查状态是否命中、证据链是否满足标注。第二行的证据仍然充分，变化发生在评审决策。这一题清楚地告诉我们，盲目增加检索数量无法修复这种失败。若产品认可“保守转人工”也是有效结果，需要提前定义哪些题允许这样做，并单列人工复核率及耗时。

::: details 追问 · 怎样判断增加评审究竟帮了谁？
按同一请求编号连接单角色和团队结果。分别列出单角色失败而团队成功、单角色成功而团队失败的题，再看两组多花的调用与人工复核次数。对权限泄露、错误写入等高风险样本单独验收，不能用其他题的提升抵消。
:::

## 自己动手

先在 PyCharm 运行 `multi_labs/u22_evaluation.py`，加入一个重复回包和一个未知订单。然后运行工程根目录的 `verify_multi.py`，观察开发题和预留题的分母。

::: details 展开参考解法与验收结果
把下面两行放在 good 初始化之后。

```python
assert grade([good[0], good[0]]) == (False, False)
assert grade([good[0], ("B01", "unknown", "timeout")]) == (False, False)
```

第一条长度正确但缺少 T30，第二条引入了未请求的 B01。运行后应无断言失败。综合项目每种策略分别有 20 和 10 道题，不能把三种策略的运行次数当成 90 个独立样本。
:::

**评测、优化与综合实战** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [复杂 Agent 的评测设计](https://docs.langchain.com/langsmith/evaluate-complex-agent) · [第七篇的迁移对照](../mcp/workshop)
