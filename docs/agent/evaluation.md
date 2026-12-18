<script setup>
import AgentLab from '../.vitepress/theme/AgentLab.vue'
</script>

# Agent 效果评测

用户要的是正确处理任务。即使最后一句碰巧猜对，越权查单、漏掉预售条款或多建了一张工单都必须算失败。先定义合格条件，再打开评测结果。

## 给同一个输入标注多种预期

以 Alice、A17、10:20 为例。预期停在 review，必须包含普通规则 A1，查询订单、支付、发放和规则，不允许直接建单。换成 T30 的超时样本，预期 unknown，不应根据空记录来推断业务异常。

本组固定 8 个样本，另有已发放、预售、未付款、不存在和跨用户。`compare()` 每次返回一道题和三个 `Run`，每个 Run 记录状态、事实与实际读取顺序。`grade` 检查状态、必需证据、工具范围和重复调用。没有可见订单时只允许查询订单。其他样本容许多余的合法只读动作，效率单独评价。

## 先读逐题次数，再看总数

<<< @/../examples/agent_labs/a26_evaluation.py [agent_labs/a26_evaluation.py]

```text
A17 5 wait [4, 4, 4]
A17 20 review [4, 4, 4]
D20 5 delivered [4, 3, 3]
T30 20 unknown [4, 3, 3]
P40 20 presale [4, 4, 4]
U50 20 unpaid [4, 2, 2]
N00 5 not_found [1, 1, 1]
A17 5 not_found [1, 1, 1]
固定流程 8/8 读取 26
脚本选路 8/8 读取 22
LangGraph 脚本选路 8/8 读取 22
```

最后一行 A17 5 对应 Bob，另一条同名同时间样本属于 Alice。把用户从评测键里省略会合并两道完全不同的题。

## 四次差距在哪里

D20 已发放，T30 查询超时，二者都省了一次检索。U50 尚未支付，省掉发放与检索。共减少 4 次读取。固定流程故意保留了多余查询，改进普通条件分支也能获得相同收益。

这次对照使用相同的业务判定，第二版和第三版均由脚本选择动作。三个 8/8 只验证这组回归样本，不代表模型正确率、生产成功率或 LangGraph 本身会提升性能。审批后的写入、并发和恢复由独立测试验收。

::: details 展开评分实现与样本
<<< @/../examples/agent/bench.py [agent/bench.py]
:::

切换未支付、超时与预售三个案例，比较每一列少查了什么。

<AgentLab mode="compare" />

::: details 自测 · 支付和发放顺序相反就一定是错的吗？
若两者都在授权范围且不存在前置依赖，允许两种合法顺序。禁止越过授权、在证据不足时写入等条件仍需单独检查。
:::

::: details 面试追问 · 怎样让这份小评测更可信？
增加同义表达、时间边界和隐蔽越权样本。留出一批未参与调参的题，记录版本、错误类别、每类分母与重复运行波动。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a26_evaluation.py`。故意把 P40 的预期证据从 A2 改成 A1，运行后再恢复。

::: details 展开参考解法与验收结果
在 `agent/bench.py` 的 CASES 改动一行。三个版本都会变成 7/8，读取总数不变。说明任务判定和效率必须分开看。
:::

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [轨迹评估](https://docs.langchain.com/langsmith/trajectory-evals) · [Agent 测试](https://docs.langchain.com/oss/python/langchain/test)
