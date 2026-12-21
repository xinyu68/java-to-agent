# Dify 与代码式 Agent 开发对照（选修）

运营同学经常调整排查文案，后端团队负责订单授权与审批。要不要把整套服务拖进可视化工作流？先用同一笔付款、同一份结果契约做小实验。把付款判断、模型选择、服务授权分开，才容易看出哪些环节适合交给平台。

本章可以只读，也可以在 PyCharm 跑完全部本地回放。练习不需要注册 Dify、搭服务器或配置模型。平台画布部分按 Dify Cloud 官方文档说明，自托管版请先对照实际版本。这里没有在真实 Dify 实例上发布流程。

## 两个实现做同一道题

Java 服务已经鉴权并读出可信的支付状态。下一步应该查询发放、结束，还是交给人工？业务端约定下表。

| 输入 payment | 允许的 route | 理由 |
|---|---|---|
| paid | check_delivery | 付款成功，可以核对发放 |
| unpaid | finish_unpaid | 尚未扣款，无需再查 |
| 其他 | review | 当前事实不足，不触发动作 |

`route` 是候选动作名。调用发放服务前，业务端仍要重新验证订单、授权和当前状态。输入固定以后，这段决策使用确定性规则就足够。

```python [PyCharm 可独立运行]
def local(payment):
    table = {"paid": "check_delivery", "unpaid": "finish_unpaid"}
    return table.get(payment, "review")

for value in ("paid", "unpaid", "timeout"):
    print(value, local(value))
```

```text
paid check_delivery
unpaid finish_unpaid
timeout review
```

## 对照画布，先走一条没有模型的路径

在已有练习环境里打开 Workflow 类型的草稿。只需使用合成输入做节点预览。若只在手机阅读，可以把三个节点依次看成请求 DTO、纯函数和响应 DTO。

| 节点 | 要填的内容 | 一次预览应看到什么 |
|---|---|---|
| User Input | 新建必填短文本 `payment`，测试值 paid | 变量为字符串 paid |
| Code | 输入 payment 绑定上游同名变量，语言选 Python，输出 route 选字符串 | 得到 check_delivery |
| Output | 新建输出变量 route，指向 Code 的 route | 返回 `{"route":"check_delivery"}` |

给 Code 节点的函数必须返回字典，字典的键要与节点输出变量一致。

```python [Code 节点 · 同样可以在 PyCharm 调用 main]
def main(payment: str) -> dict:
    rules = {"paid": "check_delivery", "unpaid": "finish_unpaid"}
    return {"route": rules.get(payment, "review")}
```

再输入 unpaid 和 timeout，核对上表。也可以把判断改为 IF/ELSE，逐条连接到相应处理分支。使用旧资料时可能遇到 End 节点的叫法。当前官方说明使用 Output。若流程执行成功但 API 拿到空字段，先检查当前分支是否经过输出节点，以及变量名和类型是否匹配。

## 什么时候才需要 Agent 节点

用户又问“预售的这笔上周买了，还要等几天”。上一段规则只能决定是否核对发放。需要理解用户关注到账还是发货日时，才有下一层选择。

1. 业务服务确认身份、订单类型和可见资料。付款、发放等硬事实在程序里保留，向平台只发送获准的必要信息。
2. 在允许进一步查询的路径上，选用当前版本支持的 Agent 节点。把任务限制为选择“到账规则”或“预售例外”，只提供对应的只读能力。若平台只需要按已知词搜索，可改用 Knowledge Retrieval 节点。
3. 把选择结果传给下游校验，检查工具名称、原始证据编号和本轮预算。查询失败、结论冲突或缺少依据时转人工。实际写工单仍经过原业务系统的审批与幂等流程。

当前 Cloud 文档区分新版 Agent 节点与经典工具配置界面。新版节点可以引用已有的已发布 Agent，也可采用节点内独立配置。复用时要记录当前 Agent 配置和工作流版本，避免上游更新后整个回归基线发生变化。若看不到相同选项，先确认所在版本支持的能力。

::: details 自测 · 在画布里加一个 LLM 节点润色“已付款”，就具备动态选工具能力了吗？
润色步骤只改变输出文本。观察下一步动作由固定边、条件值还是模型选择决定。若模型只能更改措辞，系统仍是一条确定的业务路径。
:::

## 从 Java 服务看一次 HTTP 调用

已发布 Workflow 的运行接口是 `POST {api_base_url}/workflows/run`。示例把 `/v1` 计入基地址。认证使用后端保管的应用密钥。请求里的 `user` 由应用生成，稳定区分不同用户。它是平台端的用户隔离标识，不能替代订单服务自己的授权。

```json [调用方从可信数据填入的字段]
{
  "inputs": {"payment": "paid"},
  "response_mode": "blocking",
  "user": "reader-7"
}
```

```json [只保留本题关注的响应字段]
{
  "task_id": "task-paid",
  "workflow_run_id": "run-paid",
  "data": {
    "status": "succeeded",
    "outputs": {"route": "check_delivery"}
  }
}
```

**第一层检查 HTTP，第二层检查运行状态，第三层检查业务内容。** 在 Spring 服务里可分别对应客户端异常、运行状态枚举、结果 DTO 校验。三层均通过才能继续。

<<< @/../examples/try_dify.py#consume [try_dify.py · Workflow 响应处理]

本例保留本地规则，专门用来测试两套实现是否一致。若请求遇到超时、HTTP 失败或响应结构损坏，函数抛出异常，调用层应保留状态未知，不自动启动第二个有写操作的流程。若状态为 paused，保留运行编号并等待后续事件。

| 标识 | 用途 | 不要混用的值 |
|---|---|---|
| `task_id` | 控制正在运行的任务，例如请求停止 | 业务订单号 |
| `workflow_run_id` | 查持久化运行记录，按版本支持的协议继续观察事件 | 已发布的流程版本 ID |
| `user` | 界定同一应用内的最终用户 | 平台应用密钥 |

官方工作流 API 为 streaming 模式提供事件流。长任务可以用运行编号继续观察，不要仅因客户端断开就新建一次执行。重连时保持同一个用户。具体事件、暂停类型与版本差异请核对文末文档。

## 在本机跑五次契约回放

在 PyCharm 右键运行 `try_dify.py`。它用 HTTPX 的内存传输层检查请求路径、认证头和用户字段，然后返回五份合成的 HTTP 200 回包。前两份模拟正确输出，后三份故意模拟需要等待、后端失败和返回值不符。后面三份是注入故障，不是上述三节点草稿自然生成的结果。

```text [运行编号、本地函数建议、调用方最终处理]
run-paid check_delivery check_delivery
run-unpaid finish_unpaid finish_unpaid
run-unknown review waiting
run-timeout review review
run-mismatch review review
```

最后一次虽然平台返回成功和 check_delivery，本地没有核实付款，校验后只能转人工。`unknown` 的回包则显示流程暂停，等待结果期间不得继续执行下游动作。

::: details PyCharm 练习 · 删除成功响应中的 route
在 `replay` 的预置回包中只把 paid 对应的 outputs 改为 `{}`。再运行脚本，第一行应是 `run-paid check_delivery review`。恢复后运行 `tests/test_agent_decision.py` 中的 test_workflow_api。五条路径都应通过。只验证 HTTP 200 的测试无法发现这次变更。
:::

## 留在代码里，还是交给平台

请按同一组问题比较两种实现，至少留下失败的输入、节点或函数、状态以及预期动作。

- 规则稳定、业务强约束、需要事务保护的付款与工单写入，优先复用已有 Java 服务。
- 流程经常调整且维护者习惯看节点，可以用画布组织可见步骤。把工作流版本、依赖、提示词和回归输入一起记录，明确如何验证和回退。
- 要精细控制预算、上下文压缩、持久化、断流取消或异常恢复时，分别检查平台能力与[代码实现](./workshop)能否通过相同测试。不要用节点数量替代维护成本。

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [Workflow API](https://docs.dify.ai/en/api-reference/guides/workflow) · [运行 Workflow](https://docs.dify.ai/en/api-reference/workflow-runs/run-workflow) · [Code](https://docs.dify.ai/en/cloud/use-dify/nodes/code) · [Output](https://docs.dify.ai/en/cloud/use-dify/nodes/output) · [Agent](https://docs.dify.ai/en/cloud/use-dify/nodes/agent) · [知识检索](https://docs.dify.ai/en/cloud/use-dify/nodes/knowledge-retrieval)
