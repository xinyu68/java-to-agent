# 实战 · 企业业务异常排查助手

现在交付一个可以解释每次读取、遇到证据不足会停下、重启后能继续复核的排查服务。所有订单都是合成数据，工单只写入本机临时库或课堂库。先在纸上验收，再运行服务。

## 一道题，三种结论

| 输入 | 工具观察 | 正确结果 |
|---|---|---|
| A17，10:05 | 普通订单已扣款，发放为空，A1 生效 | wait，10:15 后复查 |
| T30，10:20 | 已扣款，发放查询超时 | unknown，不建单 |
| A17，10:20 | 发放仍为空，超过宽限期 | review，等待人决定 |

规则来自第五篇的 A1。课堂使用固定观察日，10:00 扣款，`minute` 代表 10 点后经过的分钟。规则写的是“超过”，所以恰好 10:15 仍等待。预售 P40 采用 A2，不能套用上表。

## 第一次只运行一个文件

在 PyCharm 打开[配套工程](/workshop.zip)中的 document-workshop，按[依赖说明](../reference#agent)选好解释器。右键运行 `verify_agent.py`。它用真实 FastAPI 路由和 LangGraph 节点，在临时库里保存任务、关闭应用、重开应用，再验证审批和越权读取。

<<< @/../examples/verify_agent.py [verify_agent.py]

```text
A17 5 wait 仍在宽限期内，建议 10:15 后复查。
T30 20 unknown 发放查询超时，状态未知，保留请求编号稍后重查。
A17 20 review 已超过宽限期，未查到发放记录，等待人工确认。
200 ticketed
409 conflict
工单数 1
```

前两个任务都已结束。第三个请求创建任务后先返回 review，重新打开应用仍查得到同一条等待记录。批准后变为 ticketed，重复提交收到 409。最后一行来自对工单表的实际查询。

## 在浏览器中手动走一遍

1. 在 PyCharm 运行 `main_agent.py`，保持窗口开启。若 8000 端口被前几篇示例占用，先停掉对应的实验服务。打开 [本机交互文档](http://127.0.0.1:8000/docs)。
2. 展开 POST `/agent/tasks`，选择 Try it out，填入下方请求体，保留默认课堂身份 demo-a。点击 Execute，复制返回 JSON 里的 id。
3. 在 GET `/agent/tasks/{task}/trace` 填入 id，查看四组选择和读取及最后的判定。把 X-Demo-Key 换成 demo-b 再读，预期为 404。
4. 停止程序再运行同一个文件。用 demo-a 查看原任务，应该仍是 review。将第二份请求体交给 POST `/agent/tasks/{task}/resume`。首次同意返回 200，重复提交返回 409。

```json
{"order":"A17","minute":20}
```

```json
{"decision":"approve"}
```

`main_agent.py` 在工程 data 目录保存 agent.sqlite3。`verify_agent.py` 的临时库与它互相独立，网页实验也不会连到这两个库。

## 按一条任务读源码

**第一站，工具与策略。** `query_order` 先查归属，`execute` 绑定服务端身份和订单。`choices` 只提供仍然需要的动作。`search_rules` 复用第五篇的可见性过滤和 BM25。只有事先核准的条款能参与判定。`verdict` 把规则与观察组合成业务状态。

::: details 展开工具、合成数据和固定流程
<<< @/../examples/agent/domain.py [agent/domain.py]
:::

**第二站，业务图。** plan 选择工具，observe 记录事实并返回 plan。没有可选动作时交给 assess。只有 review 进入人工复核，只有 approved 才会调用 ticket。每个读取动作消耗一个未查项，最大四次。写操作由同一任务号去重。

::: details 展开 LangGraph 完整实现
<<< @/../examples/agent/flow.py [agent/flow.py]
:::

**第三站，HTTP 和状态。** 创建时由服务分配线程号，读取时核对归属，重复恢复时检查当前状态。GET events 回放已提交的事件，实时推送对照见[流式输出](./stream)。

::: details 展开路由与启动入口
<<< @/../examples/agent/api.py [agent/api.py]

<<< @/../examples/main_agent.py [main_agent.py]
:::

## 让模型实际参与哪一步

默认 HTTP 服务使用脚本选路，`mode` 返回 scripted。要单独比较模型选择，右键运行 `try_agent.py`，默认仍离线。固定问题是“普通订单 A17，核实扣款与到账情况”。第一次只有查订单，后面支付和发放均可读时才有选择空间。两者都查完，是否检索和是否允许建单仍由程序判定。

<<< @/../examples/try_agent.py [try_agent.py]

```text
离线策略
['query_order', 'query_payment', 'query_delivery', 'search_rules']
wait A1
```

如需真实对照，**只在 try_agent.py 的 PyCharm 运行配置里**设置 `TUTORIAL_LIVE=1`、`OPENAI_API_KEY`、`OPENAI_MODEL`，选择支持 Responses 工具调用的模型。会向配置的模型端发送固定教学任务、工具说明和合成事实，可能计费。不要把密钥写入代码或截图。实验仅请求一次工具选择，允许支付和发放换序。未选合法动作则停止，网络或鉴权错误让实验报错。这里没有调用付费模型验证效果，测试使用了接口替身。

## 离生产还有哪些距离

课堂身份可以随意切换，单进程锁会阻塞其他任务，模拟时钟不跟现实时间推进，演示数据也不会在等待审批时发生变化。真实部署要接可信身份、重新核实审批时的业务状态、限制并发并管理任务版本。这个项目能证明本地恢复和防重行为，不能证明分布式环境下的可靠性。

::: details 自测 · 为什么不用模型直接输出“是否创建工单”？
可让模型提供建议。但授权、是否超期、证据是否完整、是否重复写入都有可执行的业务约束，程序可以逐项验证。
:::

::: details 面试追问 · 五分钟怎样演示这个项目？
先对照 A17 和 T30，再让 A17 在 10:20 暂停。重启后审批两次，展示记录条数。最后给出八题轨迹对比，并说明脚本模拟、真实运行和未验证边界。
:::

## 用五种故障验收这条业务链

先运行 `verify_agent.py`，确认可以重启后审批。然后在 PyCharm 搜索下面的文件名，分别运行对应入口或测试。每次只改一个条件，遇到错误先看最早的异常事件。

| 想验证的风险 | 从哪里开始 | 验收信号 |
|---|---|---|
| 模型给出未完成调用 | [try_agent_failures.py](./debug) | 只有正常样本会执行选择 |
| 发放一直没有响应 | [try_agent_runtime.py](./trace) | 查询两次后终止，不能据此查超期条款 |
| 等待支付时用户取消 | 同一脚本的 cancel_in_flight | 工具已清理，没有启动发放查询 |
| 提交工单以后进程退出 | [test_crash_after_commit](./recovery) | 同线程续跑，数据库仍只有一行 |
| 两个审批同时到达 | [test_concurrent_resume](./idempotency) | 一次 200，一次 409，只有一次有效审批 |

**做一个独立改造。** 把课堂时钟从 10:20 改为 10:15，重复同一个问题，再改到 10:16。保存这两次轨迹，圈出第一个不同的事件。预期工具顺序和 A1 依据不变，分歧发生在 decision。前者是 wait，后者是 review。不要为了改变结果而修改查询工具。

试过[代码与 Dify 的对照](./dify)后，还可以比较两个实现在哪一层绑定订单、记录授权与幂等。下一篇会把查询从进程内函数换成 [MCP 服务](../mcp/intro)。

## 自己动手

在 PyCharm 中运行 `verify_agent.py`。把第三个任务改成 P40 和 20 分钟。先预测会在哪条断言停下，再把它独立写成预售回归测试。

::: details 展开参考解法与验收结果
预售应返回 presale，证据为 A2，因此原来的 review 断言会失败。保留原审批用例，另建请求断言 `task["evidence"]["search_rules"]["id"] == "A2"`。再试恢复，预期 409。
:::

**测试、评测与综合实战** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [工作流与 Agent](https://docs.langchain.com/oss/python/langgraph/workflows-agents) · [中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts) · [OpenAI 工具调用](https://developers.openai.com/api/docs/guides/function-calling/) · [Agent 测试](https://docs.langchain.com/oss/python/langchain/test)
