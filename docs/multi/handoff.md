# Handoff 与智能体交接

P40 是预售订单。交易专员确认已付款、发放记录为空，还要向用户询问商品页承诺的发货日期。用户下一条消息可能只有“下周五”。谁应该接收这句话，怎样知道它是在回答哪一个问题？

## 交出去的是下一轮处理权

上一章的子智能体会把调查结果返回给主智能体。Handoff 则要更新会话状态，让接手的角色处理下一轮消息。实现时既可以切到独立的 Agent，也可以在同一 Agent 内根据当前步骤切换指令和工具。关键是状态变化必须能影响后续处理。

考虑这个只允许单向交接的客服流程。

| 当前角色 | 允许转给谁 | 条件 |
|---|---|---|
| support 受理 | trade 交易调查 | 订单可见 |
| trade 交易调查 | policy 规则专员 | 已付款，发放查询成功且为空 |
| policy 规则专员 | 本例不再转交 | 询问缺失信息，等待用户补充 |

如果收到 T30 的发放超时，第一位调查员不能把它当作普通查空问题交给规则专员。需要保留未知状态和请求编号，再决定何时补查。

## 建立最小交接记录

示例用不可变数据类保存订单、接待角色、交接版本和已核实的事实。`revision` 只计交接次数。`transfer` 验证完毕后返回新记录，调用方必须保存返回值。`reply` 重新读取服务端的商品类型，再按当前角色决定如何答复。为了便于观察状态变化，这里用函数模拟各角色。

<<< @/../examples/multi_labs/u16_handoff.py [multi_labs/u16_handoff.py]

```text
trade 1
policy 2 按 A2 核对约定发货日
stale
invalid_transition
```

第一行完成受理到交易的交接。课堂入口用 `replace` 放入已核实的付款和发放状态。第二次交接成功后，规则专员查到 A2，可以继续追问承诺日期。最后两次调用分别模拟迟到的旧交接请求和未经允许的回退。两次都没有改变当前角色。

## 多轮对话里容易漏掉什么

**把问题一起保存。** 生产系统还需要保存任务编号、会话归属、待答问题和证据时间。例如把“下周五”关联到 P40 的约定发货日，再结合提问日期与时区确认具体日期。如果有两笔预售订单都在等日期，先请用户指明是哪一笔。

**原子更新角色。** 这里的版本判断只能验证顺序执行。两个进程可能同时读到版本 1。可以借用 Java 服务中乐观锁的做法，在同一条更新中核对会话、负责人和版本。

```sql
UPDATE support_session
SET active = 'policy', revision = revision + 1
WHERE tenant_id = :tenant_id AND session_id = :session_id
  AND active = 'trade' AND revision = :expected_revision;
```

这是参数化 SQL 示意，不要求建表。执行前仍需核实用户范围和证据。只有影响一行时才算本次交接成功。影响零行时重新读取状态，不能继续拿旧角色生成答复。若证据也会并发更新，需要把证据版本纳入条件或在同一事务里检查。

**补齐成对消息。** 如果使用模型的工具调用触发交接，而且把该调用写入后续消息历史，要保留带对应 `tool_call_id` 的工具响应。只传一个悬空的调用给下一个模型，可能导致消息序列校验失败。交接摘要应单独列出已核实事实与待办，避免复制整段对话。

::: details 自测 · 用户说“把我转给管理员”，能否直接写入 active？
不能。用户表达的是意愿，服务端还要检查允许的转移、当前处理阶段与身份范围。进入新的接待角色也不改变用户原本的业务权限。
:::

::: details 面试追问 · 流程允许回到上一位专员时，如何防止互相转交？
记录交接原因、缺失项和当前证据版本。同一问题没有新证据时不再转回，并设置全局交接次数上限。用尽预算后暂停并说明缺少的材料。
:::

## 两个窗口同时转交，单次判断为什么不够

假设两个请求都读到 trade、revision=1，随后分别调用上面的 transfer。它们在各自的内存里都能产生 policy、revision=2。若两个调用方都给规则服务发起请求，就可能创建两份远端待办。即使最后只保留一个最新 Session，也无法撤回已经发出的消息。

把“验证旧版本”和“更新所有权”变成同一条数据库语句。下面是[A2A 实验](./a2a)的实际代码。row 记录任务编号、服务端主体、当前阶段和版本。交接方先争夺 inflight，再在事务之外发送 HTTP。

<<< @/../examples/a2a_lab/ledger.py#claim [a2a_lab/ledger.py · 带条件的状态变更]

| 时刻 | 窗口甲 | 窗口乙 |
|---|---|---|
| ① | 读取 confirm、版本 0 | 读取 confirm、版本 0 |
| ② | 条件更新命中 1 行，提交 | 等待写入机会 |
| ③ | 开始向规则服务发请求 | 条件更新命中 0 行，停止 |
| ④ | 保存子任务，阶段变为 date | 刷新父任务，显示已有追问 |

甲、乙都有可能获胜。Java 用 MyBatis 也可以根据 update 返回的行数做相同判断。再做一次独立核对，确认规则服务只有一条记录。

::: details 同时按下按钮的实验怎么跑
在 PyCharm 运行 `verify_a2a.py`。下方代码通过屏障把两个 HTTP 客户端放到同一起点。即使网络调度恰好将两次请求排成先后，另一个 test_stale_copy 仍会固定使用同一个旧版本验证条件更新。

<<< @/../examples/verify_a2a.py#compete [verify_a2a.py · 两个请求争抢一次委派]
:::

应用若在提交后、发 HTTP 前停机，状态就可能停在 inflight。必须有持久化的待发记录、超时核查与接收方去重策略，才能安全恢复。这一步不能从“只有一次本地更新成功”直接推导。

## 自己动手

在 PyCharm 打开 `multi_labs/u16_handoff.py`，把已核实的发放状态换成 timeout。检查交接失败后，谁仍然持有处理权。

::: details 展开参考解法与验收结果
保留第一次转交给 trade 的调用和第一行打印。把它们之后的入口代码替换为以下内容，保持入口内缩进。

```py
session = replace(session, evidence=("paid", "timeout"))
try:
    session = transfer(session, "policy", 1)
except ValueError as error:
    print(error, session.active, session.revision)
```

应看到 `missing_evidence trade 1`。由于等号右侧抛出异常，原 session 仍是交易角色，交接版本没有增加。
:::

**多智能体协作模式** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [LangChain 智能体交接与消息历史](https://docs.langchain.com/oss/python/langchain/multi-agent/handoffs) · [LangGraph 工作流与智能体](https://docs.langchain.com/oss/python/langgraph/workflows-agents)
